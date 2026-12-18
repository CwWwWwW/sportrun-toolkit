import builtins
import json

from sportrun import api, cli, proxy_bridge, proxy_cli, runner


def _fake_pipe(responses):
    calls = []

    class Pipe:
        def __init__(self):
            self.response = b''
            self.sent = b''

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def write(self, value):
            self.sent += value
            first = value.split(b' ', 2)[1].decode('ascii')
            calls.append(first)
            self.response = responses[first]
            return len(value)

        def read(self, _size):
            value, self.response = self.response, b''
            return value

    return calls, Pipe


def test_named_pipe_reader_builds_only_whitelisted_safe_status(monkeypatch):
    calls, pipe_cls = _fake_pipe({
        '/configs': (
            b'HTTP/1.1 200 OK\r\nContent-Length: 89\r\n\r\n'
            b'{"mode":"rule","mixed-port":7897,"socks-port":7898,"redir-port":7892,'
            b'"allow-lan":false,"secret":"must-not-leak"}'
        ),
        '/version': (
            b'HTTP/1.1 200 OK\r\nContent-Length: 35\r\n\r\n'
            b'{"meta":true,"version":"v1.19.13"}'
        ),
    })
    monkeypatch.setattr(builtins, 'open', lambda *_a, **_kw: pipe_cls())
    configs = proxy_bridge._pipe_get_json(proxy_bridge.DEFAULT_CLASH_PIPE, '/configs')
    version = proxy_bridge._pipe_get_json(proxy_bridge.DEFAULT_CLASH_PIPE, '/version')
    assert calls == ['/configs', '/version']
    assert configs['mixed-port'] == 7897
    assert version['version'] == 'v1.19.13'
    assert configs['secret'] == 'must-not-leak'  # raw parser result; status never serializes it


def test_discovery_uses_mixed_port_and_never_exposes_controller_secret():
    calls = []

    def getter(_pipe, path):
        calls.append(path)
        if path == '/configs':
            return {
                'mode': 'rule', 'mixed-port': 17897, 'port': 7899, 'socks-port': 17898,
                'redir-port': 7892, 'allow-lan': False, 'secret': 'top-secret',
            }
        return {'version': 'v1.19.13'}

    endpoint = proxy_bridge.discover_clash_verge(pipe_getter=getter, port_probe=lambda h, p: True)
    assert calls == ['/configs', '/version']
    assert endpoint.url == 'http://127.0.0.1:17897'
    assert endpoint.mode == 'rule'
    safe = endpoint.safe_dict()
    assert safe['ports'] == {'mixed': 17897, 'http': 7899, 'socks': 17898, 'redir': 7892}
    assert 'secret' not in json.dumps(safe)
    assert 'top-secret' not in json.dumps(safe)


def test_discovery_ignores_redir_port_and_uses_socks_when_only_socks_is_available():
    def getter(_pipe, path):
        if path == '/configs':
            return {'mixed-port': 0, 'port': 0, 'socks-port': 17898, 'redir-port': 7892}
        return {'version': 'v1.19.13'}

    endpoint = proxy_bridge.discover_clash_verge(pipe_getter=getter, port_probe=lambda h, p: p == 17898)
    assert endpoint.url == 'socks5h://127.0.0.1:17898'


def test_proxy_priority_explicit_config_then_env_then_auto_clash_then_direct():
    explicit = {'proxies': {'http': 'http://127.0.0.1:19001', 'https': 'http://127.0.0.1:19001'}}
    assert proxy_bridge.request_proxy_candidates(explicit) == [explicit['proxies']]

    env = {'SPORTRUN_PROXY_URL': 'http://127.0.0.1:19002'}
    assert proxy_bridge.request_proxy_candidates({}, env=env) == [
        {'http': 'http://127.0.0.1:19002', 'https': 'http://127.0.0.1:19002'}
    ]

    def getter(_pipe, path):
        return {'mixed-port': 19003, 'mode': 'rule'} if path == '/configs' else {'version': 'v1'}

    clash = proxy_bridge.request_proxy_candidates(
        {}, env={}, pipe_getter=getter, port_probe=lambda h, p: p == 19003
    )
    assert clash == [
        {'http': 'http://127.0.0.1:19003', 'https': 'http://127.0.0.1:19003'},
        proxy_bridge.DIRECT_PROXY,
    ]
    assert proxy_bridge.request_proxy_candidates(
        {}, env={'SPORTRUN_PROXY_AUTO': '0'}, port_probe=lambda h, p: False
    ) == [proxy_bridge.DIRECT_PROXY]


def test_status_reports_explicit_and_clash_without_credentials():
    def getter(_pipe, path):
        return {'mixed-port': 17897, 'mode': 'rule'} if path == '/configs' else {'version': 'v1.19.13'}

    cfg = {'proxies': {'http': 'http://user:password@127.0.0.1:19001'}}
    status = proxy_bridge.status(cfg, env={}, pipe_getter=getter, port_probe=lambda h, p: True)
    text = json.dumps(status)
    assert status['effective_source'] == 'project-config'
    assert status['proxy_url'] == 'http://127.0.0.1:19001'
    assert status['clash_verge']['available'] is True
    assert 'password' not in text and 'user@' not in text


def test_request_interface_always_passes_effective_proxies(monkeypatch):
    seen = {}

    class Session:
        def request(self, method, url, **kwargs):
            seen.update(method=method, url=url, **kwargs)
            return 'ok'

    cfg = {'proxies': {'https': 'http://127.0.0.1:19001'}}
    assert proxy_bridge.request('GET', 'https://example.test', cfg=cfg, session=Session(), timeout=9) == 'ok'
    assert seen['proxies'] == cfg['proxies']
    assert seen['timeout'] == 9


def test_runner_retry_keeps_timeout_and_uses_bridge_candidates(monkeypatch):
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if len(calls) == 1:
            raise ConnectionError('first route failed')
        return 'ok'

    monkeypatch.setattr(runner.requests, 'request', fake_request)
    monkeypatch.setattr(proxy_bridge, 'request_proxy_candidates', lambda cfg: [
        {'http': 'http://127.0.0.1:19001', 'https': 'http://127.0.0.1:19001'},
        proxy_bridge.DIRECT_PROXY,
    ])
    assert runner._request('GET', 'https://example.test', timeout=7)== 'ok'
    assert [x[2]['timeout'] for x in calls] == [7, 7]
    assert calls[0][2]['proxies']['https'] == 'http://127.0.0.1:19001'
    assert calls[1][2]['proxies'] == proxy_bridge.DIRECT_PROXY


def test_api_request_uses_central_forwarding_interface(monkeypatch):
    seen = {}

    class Response:
        status_code = 200

        def json(self):
            return {'retcode': '000000'}

    def fake_request(method, url, **kwargs):
        seen.update(method=method, url=url, **kwargs)
        return Response()

    client = api.SportRunAPI.__new__(api.SportRunAPI)
    client.cfg = {'api': 'https://example.test', 'proxies': {'https': 'http://127.0.0.1:19001'}}
    client.device_profile = type('Profile', (), {'user_agent': 'TestUA'})()
    client.log = []
    monkeypatch.setattr(api.requests, 'request', fake_request)
    assert client.request('/probe', {'a': 1}) == {'retcode': '000000'}
    assert seen['proxies'] == {'https': 'http://127.0.0.1:19001'}
    assert seen['url'] == 'https://example.test/probe'


def test_proxy_cli_is_registered_and_status_json(monkeypatch, capsys):
    monkeypatch.setattr(proxy_cli, '_load_config', lambda: ({}, ''))
    monkeypatch.setattr(proxy_bridge, 'status', lambda cfg: {
        'available': True,
        'effective_source': 'clash-verge-pipe',
        'proxy_url': 'http://127.0.0.1:17897',
        'clash_verge': {'available': True, 'core_version': 'v1.19.13', 'mode': 'rule', 'ports': {}},
    })
    assert proxy_cli.main(['status', '--json']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['effective_source'] == 'clash-verge-pipe'
    assert cli.MODULES['proxy'] == 'proxy_cli'
