import json
import socket
import threading
from types import SimpleNamespace

import pytest
import requests

from sportrun import bootstrap, cli, config as config_mod, proxy_bridge, proxy_cli


HASH_A = 'aaaaaaaaaaaaaaaa'
HASH_B = 'bbbbbbbbbbbbbbbb'


def _network(direct=HASH_A, proxied=HASH_B):
    return {'direct_egress_hash': direct, 'proxy_egress_hash': proxied}


def _verified():
    return {'available': True, 'kind': 'verified', 'retcode': '000000'}


def _write_active(monkeypatch, tmp_path, *, port=7897, now=1000):
    path = tmp_path / 'proxy_binding.json'
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', path)
    monkeypatch.setattr(proxy_bridge, '_now', lambda: float(now))
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    proxy_bridge._write_record({
        'version': proxy_bridge.SCHEMA_VERSION,
        'state': 'active',
        'port': port,
        'verified_at': now,
        'expires_at': now + proxy_bridge.LEASE_SECONDS,
        'direct_egress_hash': HASH_A,
        'proxy_egress_hash': HASH_B,
        'service_retcode': '000000',
    })
    return path


@pytest.mark.parametrize('value', [None, True, '', '0', '65536', 'http://127.0.0.1:7897', '127.0.0.1', '-1', 'abc', '７８９７'])
def test_validate_port_accepts_only_decimal_tcp_ports(value):
    with pytest.raises(ValueError):
        proxy_bridge.validate_port(value)


def test_port_mapping_is_always_loopback_http():
    assert proxy_bridge.validate_port('7897') == 7897
    assert proxy_bridge.request_proxies(7897) == {
        'http': 'http://127.0.0.1:7897',
        'https': 'http://127.0.0.1:7897',
    }


def test_network_probe_rejects_closed_port_and_same_exit(monkeypatch):
    monkeypatch.setattr(proxy_bridge, '_port_open', lambda _port: False)
    with pytest.raises(RuntimeError, match='未监听'):
        proxy_bridge.probe_network(7897)
    monkeypatch.setattr(proxy_bridge, '_port_open', lambda _port: True)
    monkeypatch.setattr(proxy_bridge, '_ip_hash', lambda port, provider=None: HASH_A)
    with pytest.raises(RuntimeError, match='相同'):
        proxy_bridge.probe_network(7897)


@pytest.mark.parametrize('exc,text', [
    (requests.exceptions.SSLError('tls'), 'TLS'),
    (requests.exceptions.ProxyError('proxy'), '代理协议'),
    (requests.exceptions.ConnectTimeout('timeout'), '连接超时'),
    (requests.exceptions.ReadTimeout('timeout'), '读取超时'),
])
def test_transport_failures_have_stable_fail_closed_reasons(exc, text):
    assert text in proxy_bridge._safe_exception(exc)


def test_setup_verified_service_writes_active_lease_without_raw_ip(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', tmp_path / 'proxy_binding.json')
    monkeypatch.setattr(proxy_bridge, '_now', lambda: 1000.0)
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    monkeypatch.setattr(proxy_bridge, '_service_probe', lambda _port: _verified())

    result = proxy_bridge.setup_port('7897')

    assert result['ok'] is True and result['status'] == 'active'
    assert result['usable_for'] == ['device', 'business']
    payload = json.loads(proxy_bridge.BINDING_PATH.read_text(encoding='utf-8'))
    assert payload['port'] == 7897 and payload['service_retcode'] == '000000'
    assert payload['direct_egress_hash'] == HASH_A
    assert payload['proxy_egress_hash'] == HASH_B
    assert 'ip' not in {key.lower() for key in payload}


def test_setup_without_profile_is_only_temporary_device_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', tmp_path / 'proxy_binding.json')
    monkeypatch.setattr(proxy_bridge, '_now', lambda: 1000.0)
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    monkeypatch.setattr(proxy_bridge, '_service_probe', lambda _port: {'available': False, 'kind': 'no_profile'})

    result = proxy_bridge.setup_port(7897)

    assert result['ok'] is True and result['status'] == 'provisional'
    assert result['usable_for'] == ['device']
    with pytest.raises(proxy_bridge.ProxyGateError) as caught:
        proxy_bridge.require_scope('business')
    assert caught.value.status == 'needs_proxy_binding'
    assert proxy_bridge.require_scope('device')['state'] == 'provisional'


def test_setup_000017_stays_device_only_and_other_codes_do_not_bind(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', tmp_path / 'proxy_binding.json')
    monkeypatch.setattr(proxy_bridge, '_now', lambda: 1000.0)
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    monkeypatch.setattr(proxy_bridge, '_service_probe', lambda _port: {
        'available': True, 'kind': 'device_rejected', 'retcode': '000017',
    })
    result = proxy_bridge.setup_port(7897)
    assert result['status'] == 'provisional' and result['service_retcode'] == '000017'

    proxy_bridge.BINDING_PATH.unlink()
    monkeypatch.setattr(proxy_bridge, '_service_probe', lambda _port: {
        'available': True, 'kind': 'server_rejected', 'retcode': '000016', 'error': 'rejected',
    })
    result = proxy_bridge.setup_port(7897)
    assert result['ok'] is False and not proxy_bridge.BINDING_PATH.exists()


def test_failed_replacement_preserves_existing_active_binding(tmp_path, monkeypatch):
    path = _write_active(monkeypatch, tmp_path)
    old = json.loads(path.read_text(encoding='utf-8'))
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network(proxied=HASH_A if _port == 7898 else HASH_B))
    monkeypatch.setattr(proxy_bridge, '_service_probe', lambda _port: {
        'available': True, 'kind': 'http_error', 'retcode': '', 'error': 'HTTP 403',
    })
    result = proxy_bridge.setup_port(7898)
    assert result['ok'] is False and result['existing_binding_preserved'] is True
    assert json.loads(path.read_text(encoding='utf-8')) == old


def test_preflight_rejects_missing_expired_changed_and_corrupt_bindings(tmp_path, monkeypatch):
    path = tmp_path / 'proxy_binding.json'
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', path)
    monkeypatch.setattr(proxy_bridge, '_now', lambda: 1000.0)
    with pytest.raises(proxy_bridge.ProxyGateError):
        proxy_bridge.require_scope('business')
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    _write_active(monkeypatch, tmp_path, now=1000)
    proxy_bridge._CACHE.clear()
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network(proxied='cccccccccccccccc'))
    with pytest.raises(proxy_bridge.ProxyGateError, match='出口已变化'):
        proxy_bridge.require_scope('business')
    monkeypatch.setattr(proxy_bridge, '_now', lambda: 3000.0)
    proxy_bridge._CACHE.clear()
    with pytest.raises(proxy_bridge.ProxyGateError, match='已过期'):
        proxy_bridge.require_scope('business')
    path.write_text('{bad', encoding='utf-8')
    with pytest.raises(proxy_bridge.ProxyGateError, match='损坏'):
        proxy_bridge.require_scope('business')


def test_preflight_cache_is_short_lived_and_rechecks_before_long_operations(tmp_path, monkeypatch):
    _write_active(monkeypatch, tmp_path)
    moment = [1000.0]
    calls = []
    monkeypatch.setattr(proxy_bridge, '_monotonic', lambda: moment[0])

    def network(port):
        calls.append(port)
        if len(calls) > 1:
            raise RuntimeError('node changed')
        return _network()

    monkeypatch.setattr(proxy_bridge, 'probe_network', network)
    assert proxy_bridge.require_scope('business')['state'] == 'active'
    assert proxy_bridge.require_scope('business')['state'] == 'active'
    assert len(calls) == 1
    moment[0] += proxy_bridge.PREFLIGHT_GRACE_SECONDS + 1
    with pytest.raises(proxy_bridge.ProxyGateError):
        proxy_bridge.require_scope('business')
    assert len(calls) == 2


def test_tampered_binding_cannot_extend_lease(tmp_path, monkeypatch):
    path = _write_active(monkeypatch, tmp_path)
    payload = json.loads(path.read_text(encoding='utf-8'))
    payload['expires_at'] = payload['verified_at'] + proxy_bridge.LEASE_SECONDS + 100
    path.write_text(json.dumps(payload), encoding='utf-8')
    with pytest.raises(proxy_bridge.ProxyGateError, match='超出允许期限'):
        proxy_bridge.require_scope('device')


def test_proxy_test_failure_invalidates_saved_port(tmp_path, monkeypatch):
    path = _write_active(monkeypatch, tmp_path)
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: (_ for _ in ()).throw(RuntimeError('closed')))
    result = proxy_bridge.test_current()
    assert result['ok'] is False
    payload = json.loads(path.read_text(encoding='utf-8'))
    assert payload['state'] == 'invalid'
    with pytest.raises(proxy_bridge.ProxyGateError):
        proxy_bridge.require_scope('device')


def test_device_000000_promotes_temporary_binding(tmp_path, monkeypatch):
    monkeypatch.setattr(proxy_bridge, 'BINDING_PATH', tmp_path / 'proxy_binding.json')
    now = [1000.0]
    monkeypatch.setattr(proxy_bridge, '_now', lambda: now[0])
    monkeypatch.setattr(proxy_bridge, 'probe_network', lambda _port: _network())
    proxy_bridge._write_record({
        'version': 1, 'state': 'provisional', 'port': 7897,
        'verified_at': 1000, 'expires_at': 2800,
        'direct_egress_hash': HASH_A, 'proxy_egress_hash': HASH_B,
        'service_retcode': '000017',
    })
    proxy_bridge.activate_after_device()
    record = proxy_bridge.require_scope('business')
    assert record['state'] == 'active' and record['service_retcode'] == '000000'


def test_request_uses_forced_loopback_proxy_and_rejects_caller_proxy(monkeypatch):
    real_session = proxy_bridge._new_session(7897)
    assert real_session.trust_env is False
    assert real_session.proxies == {
        'http': 'http://127.0.0.1:7897',
        'https': 'http://127.0.0.1:7897',
    }
    real_session.close()
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda scope='business': {'port': 7897})
    calls = {}

    class FakeSession:
        def request(self, method, url, **kwargs):
            calls.update({'method': method, 'url': url, 'kwargs': kwargs})
            return 'response'

        def close(self):
            calls['closed'] = True

    monkeypatch.setattr(proxy_bridge, '_new_session', lambda port: FakeSession())
    assert proxy_bridge.request('GET', 'https://example.test', timeout=3) == 'response'
    assert calls['closed'] is True
    with pytest.raises(TypeError):
        proxy_bridge.request('GET', 'https://example.test', proxies={'https': 'http://evil'})


def test_https_request_uses_connect_on_the_selected_loopback_port():
    listener = socket.create_server(('127.0.0.1', 0))
    port = listener.getsockname()[1]
    received = []

    def serve_once():
        connection, _address = listener.accept()
        try:
            received.append(connection.recv(4096).splitlines()[0])
            connection.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n')
        finally:
            connection.close()

    thread = threading.Thread(target=serve_once, daemon=True)
    thread.start()
    try:
        session = proxy_bridge._new_session(port)
        with pytest.raises(requests.exceptions.ProxyError):
            session.get('https://api.ipify.org?format=json', timeout=3, allow_redirects=False)
        session.close()
    finally:
        thread.join(timeout=5)
        listener.close()
    # CPython before 3.12 uses HTTP/1.0 for CONNECT.
    assert received in (
        [b'CONNECT api.ipify.org:443 HTTP/1.0'],
        [b'CONNECT api.ipify.org:443 HTTP/1.1'],
    )



class _Response:
    def __init__(self, status=200, body=None, invalid_json=False):
        self.status_code = status
        self._body = body
        self._invalid_json = invalid_json

    def json(self):
        if self._invalid_json:
            raise ValueError('not json')
        return self._body


def test_service_probe_classification_is_fail_closed():
    assert proxy_bridge._classify_service_response(_Response(body={'retcode': '000000'}))['kind'] == 'verified'
    assert proxy_bridge._classify_service_response(_Response(body={'retcode': '000017'}))['kind'] == 'device_rejected'
    assert proxy_bridge._classify_service_response(_Response(status=403))['kind'] == 'http_error'
    assert proxy_bridge._classify_service_response(_Response(status=429))['kind'] == 'http_error'
    assert proxy_bridge._classify_service_response(_Response(invalid_json=True))['kind'] == 'bad_json'
    assert proxy_bridge._classify_service_response(_Response(body={'retcode': '000016'}))['kind'] == 'server_rejected'


def test_service_probe_uses_the_port_only_for_fixed_readonly_get_home(tmp_path, monkeypatch):
    from sportrun import config, db, device, device_resolver

    master = tmp_path / 'master.sqlite3'
    master.touch()
    account = {'openid': 'OPENID', 'userid': 'USERID'}
    monkeypatch.setattr(config, 'load_strict', lambda: {
        'api': 'https://go.sportoa.com', 'datakey': 'KEY',
        'openid': 'OPENID', 'userid': 'USERID',
        'proxies': {'https': 'http://127.0.0.1:9999'},
    })
    monkeypatch.setattr(db, 'MASTER_PATH', master)
    monkeypatch.setattr(db, 'get_account', lambda _openid: account)
    monkeypatch.setattr(device, 'is_device_setup_required', lambda _account: False)
    monkeypatch.setattr(device, 'from_verified_profiles', lambda _account: SimpleNamespace(
        brand='Xiaomi', model='25113PN0EC', user_agent='UA'
    ))
    monkeypatch.setattr(device_resolver, 'build_get_home_payload', lambda *_a: {'signed': 'yes'})
    calls = {}

    class FakeSession:
        trust_env = False

        def post(self, url, **kwargs):
            calls.update({'url': url, **kwargs})
            return _Response(body={'retcode': '000000'})

        def close(self):
            calls['closed'] = True

    monkeypatch.setattr(proxy_bridge, '_new_session', lambda port: calls.update(port=port) or FakeSession())
    result = proxy_bridge._service_probe(7897)
    assert result['kind'] == 'verified'
    assert calls['port'] == 7897
    assert calls['url'] == 'https://go.sportoa.com/f/api/getHome'
    assert calls['data'] == {'signed': 'yes'}
    assert calls['allow_redirects'] is False
    assert calls['closed'] is True


def test_cli_blocks_business_and_device_resolve_before_proxy_then_device_gate(monkeypatch, capsys):
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: None)
    monkeypatch.setattr(proxy_bridge, 'summary', lambda: {'available': False, 'status': 'unbound'})
    code = cli.main(['run', 'check'])
    payload = json.loads(capsys.readouterr().out.splitlines()[0])
    assert code == 2 and payload['status'] == 'needs_proxy_binding'

    code = cli.main(['device', 'resolve', '--account', 'acct', '--non-interactive'])
    payload = json.loads(capsys.readouterr().out.splitlines()[0])
    assert code == 2 and payload['status'] == 'needs_proxy_binding'
    assert cli.MODULES['proxy'] == 'proxy_cli' and 'tor' not in cli.MODULES


@pytest.mark.parametrize('cmd,rest,expected', [
    ('run', ['start'], True),
    ('morning', ['now'], True),
    ('multi', ['run'], True),
    ('verify', ['compare'], True),
    ('api', ['smoke'], True),
    ('net', ['test'], True),
    ('auto', [], True),
    ('status', [], True),
    ('trace', ['--egress'], True),
    ('trace', [], True),
    ('multi', ['--dry-run'], True),
    ('api', ['--registry'], False),
    ('net', ['test', '--offline'], False),
    ('status', ['--offline'], False),
    ('device', ['catalog', 'list'], False),
    ('proxy', ['status'], False),
])
def test_business_gate_command_matrix(cmd, rest, expected):
    assert cli._requires_business_gate(cmd, rest) is expected


@pytest.mark.parametrize('raw', [
    ['multi', 'run', '--accounts', 'plan'],
    ['multi', 'run', '--group', 'plan'],
])
def test_multi_values_named_plan_remain_business_commands_after_normalization(raw):
    from sportrun import cli_help
    normalized = cli_help.normalize_argv(raw)
    assert cli._requires_business_gate(normalized[0], normalized[1:]) is True


def test_canonical_multi_plan_requires_business_gate_after_normalization():
    from sportrun import cli_help
    normalized = cli_help.normalize_argv(['multi', 'plan'])
    assert cli._requires_business_gate(normalized[0], normalized[1:]) is True


def test_device_get_home_never_follows_redirect_to_a_000000_page(monkeypatch):
    from sportrun import device_resolver

    calls = {}
    request_count = []

    class RedirectResponse:
        status_code = 302

        @staticmethod
        def json():
            return {'retcode': '000000', 'retmsg': 'redirect page'}

    def fake_request(method, url, **kwargs):
        request_count.append(1)
        calls.update({'method': method, 'url': url, **kwargs})
        return RedirectResponse()

    monkeypatch.setattr(proxy_bridge, 'request', fake_request)
    candidate = SimpleNamespace(
        brand='Xiaomi', model='25113PN0EC', user_agent='UA'
    )
    result = device_resolver.verify_candidates(
        {'api': 'https://go.sportoa.com', 'datakey': 'KEY'},
        {'openid': 'OPENID', 'userid': 'USERID'},
        [candidate], persist=False, sleep_fn=lambda _seconds: None,
    )
    assert calls['allow_redirects'] is False
    assert len(request_count) == 1
    assert result['status'] == 'response_error'
    assert result['tested_candidates'][0]['retcode'] == ''


def test_asset_downloader_is_isolated_to_fixed_https_hosts():
    assert bootstrap._require_resource_url('https://nodejs.org/dist/index.json')
    assert bootstrap._require_resource_url('https://codeload.github.com/example/repo/zip/abc')
    with pytest.raises(ValueError):
        bootstrap._require_resource_url('https://go.sportoa.com/f/api/getHome')
    with pytest.raises(ValueError):
        bootstrap._require_resource_url('http://nodejs.org/dist/index.json')


def test_proxy_cli_setup_rejects_text_and_noninteractive_missing_port(capsys):
    assert proxy_cli.main(['setup', '--port', 'http://127.0.0.1:7897', '--json']) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload['status'] == 'invalid_port'
    assert proxy_cli.main(['setup', '--json']) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload['status'] == 'needs_port'


def _providers(*ids):
    return tuple({'id': i, 'url': 'https://example.test/' + i, 'ip_path': ['ip']} for i in ids)


def test_probe_network_skips_blocked_provider_and_uses_next(monkeypatch):
    monkeypatch.setattr(proxy_bridge, '_port_open', lambda _port: True)
    monkeypatch.setattr(proxy_bridge, '_echo_providers', lambda: _providers('blocked', 'ok'))
    def ip_hash(port, provider=None):
        if provider and provider['id'] == 'blocked':
            raise requests.exceptions.ConnectionError('blocked')
        return HASH_A if port is None else HASH_B
    monkeypatch.setattr(proxy_bridge, '_ip_hash', ip_hash)
    result = proxy_bridge.probe_network(7897)
    assert result == {'direct_egress_hash': HASH_A, 'proxy_egress_hash': HASH_B, 'echo_provider': 'ok'}


def test_probe_network_rejects_all_same_exit_across_providers(monkeypatch):
    monkeypatch.setattr(proxy_bridge, '_port_open', lambda _port: True)
    monkeypatch.setattr(proxy_bridge, '_echo_providers', lambda: _providers('a', 'b'))
    monkeypatch.setattr(proxy_bridge, '_ip_hash', lambda port, provider=None: HASH_A)
    with pytest.raises(RuntimeError, match='相同'):
        proxy_bridge.probe_network(7897)


def test_probe_network_treats_same_exit_as_terminal(monkeypatch):
    monkeypatch.setattr(proxy_bridge, '_port_open', lambda _port: True)
    monkeypatch.setattr(proxy_bridge, '_echo_providers', lambda: _providers('same', 'ok'))
    def ip_hash(port, provider=None):
        if provider and provider['id'] == 'same':
            return HASH_A
        return HASH_A if port is None else HASH_B
    monkeypatch.setattr(proxy_bridge, '_ip_hash', ip_hash)
    with pytest.raises(RuntimeError, match='相同'):
        proxy_bridge.probe_network(7897)


def test_echo_providers_rejects_present_but_empty_or_invalid_config(monkeypatch):
    monkeypatch.setattr(config_mod, 'load_strict', lambda: {'proxy_check': {'providers': []}})
    with pytest.raises(RuntimeError, match='非空'):
        proxy_bridge._echo_providers()
    for empty in ({'proxy_check': {}}, {'proxy_check': {'providers': None}}):
        monkeypatch.setattr(config_mod, 'load_strict', lambda empty=empty: empty)
        with pytest.raises(RuntimeError, match='非空'):
            proxy_bridge._echo_providers()
    monkeypatch.setattr(config_mod, 'load_strict', lambda: {'proxy_check': {'providers': [
        {'id': 'bad', 'url': 'http://example.test/ip', 'ip_path': ['ip']},
    ]}})
    with pytest.raises(RuntimeError, match='没有有效端点'):
        proxy_bridge._echo_providers()
    monkeypatch.setattr(config_mod, 'load_strict', lambda: {'proxy_check': {'providers': [
        {'id': 'bad', 'url': 'https://example.test/ip', 'ip_path': [True]},
    ]}})
    with pytest.raises(RuntimeError, match='没有有效端点'):
        proxy_bridge._echo_providers()


def test_echo_providers_uses_defaults_without_section(monkeypatch):
    monkeypatch.setattr(config_mod, 'load_strict', lambda: {})
    providers = proxy_bridge._echo_providers()
    assert [p['id'] for p in providers[:2]] == ['ipify', 'ipwho']


def test_ip_hash_plain_text_whitespace_is_empty_ip_error(monkeypatch):
    class FakeResponse:
        status_code = 200
        content = b'   '
        text = '   '
    class FakeSession:
        def get(self, *args, **kwargs):
            return FakeResponse()
        def close(self):
            pass
    monkeypatch.setattr(proxy_bridge, '_new_session', lambda port: FakeSession())
    with pytest.raises(RuntimeError, match='空 IP 或非法 IP'):
        proxy_bridge._ip_hash(None, {'id': 'text', 'url': 'https://example.test/ip', 'ip_path': []})
