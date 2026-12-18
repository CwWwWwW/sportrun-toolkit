import json
import io
from datetime import datetime, timedelta, timezone

from sportrun import cli, tor_bridge, tor_cli


def test_control_reader_consumes_plus_data_blocks_for_circuit_status():
    stream = io.BytesIO(
        b'250+circuit-status=\r\n1 BUILT $FINGERPRINT~relay\r\n.\r\n250 OK\r\n'
    )
    reply = tor_bridge._read_control_reply(stream)
    assert reply == ['250+circuit-status=', '1 BUILT $FINGERPRINT~relay', '250 OK']


def test_torrc_pins_project_listener_and_excludes_forbidden_exits():
    direct = tor_bridge._torrc(socks_port=19050, control_port=19051, transport='direct')
    assert 'SocksPort 127.0.0.1:19050' in direct
    assert 'ControlPort 127.0.0.1:19051' in direct
    assert 'ExcludeExitNodes {cn},{hk},{mo},{tw}' in direct
    assert 'UseBridges' not in direct

    webtunnel = tor_bridge._torrc(socks_port=19050, control_port=19051, transport='webtunnel')
    assert 'ClientTransportPlugin webtunnel exec ./tor/pluggable_transports/lyrebird.exe' in webtunnel
    assert 'UseBridges 1' in webtunnel
    assert 'Bridge webtunnel [2001:db8:' in webtunnel
    assert 'ver=0.0.7' in webtunnel


def test_strict_tor_rejects_missing_or_forbidden_state_without_fallback(monkeypatch):
    def missing(**_kwargs):
        raise tor_bridge.TorBridgeError('tor_not_listening')

    monkeypatch.setattr(tor_bridge, 'require_verified_state', missing)
    try:
        tor_bridge.request_proxy_candidates({'proxies': {'https': 'http://127.0.0.1:19999'}}, strict_tor=True)
        raise AssertionError('strict Tor must fail closed')
    except tor_bridge.TorBridgeError as exc:
        assert 'tor_not_listening' in str(exc)

    monkeypatch.setattr(tor_bridge, 'require_verified_state', lambda **_kw: {
        'proxy_url': 'socks5h://127.0.0.1:19050',
        'country_code': 'AT',
    })
    assert tor_bridge.request_proxy_candidates({'require_tor': True}, strict_tor=True) == [
        {'http': 'socks5h://127.0.0.1:19050', 'https': 'socks5h://127.0.0.1:19050'}
    ]


def test_state_validation_checks_hashes_ttl_bootstrap_and_circuit(monkeypatch, tmp_path):
    tor_exe = tmp_path / 'tor.exe'
    torrc = tmp_path / 'torrc'
    tor_exe.write_bytes(b'core')
    torrc.write_text('config', encoding='utf-8')
    state = {
        'proxy_url': 'socks5h://127.0.0.1:19050',
        'socks_port': 19050,
        'control_port': 19051,
        'country_code': 'AT',
        'verified_until': (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat(),
        'tor_exe_sha256': tor_bridge._sha256_file(tor_exe),
        'torrc_sha256': tor_bridge._sha256_file(torrc),
    }
    monkeypatch.setattr(tor_bridge, '_read_state', lambda: state)
    monkeypatch.setattr(tor_bridge, 'TOR_EXE', tor_exe)
    monkeypatch.setattr(tor_bridge, 'TORRC_PATH', torrc)
    monkeypatch.setattr(tor_bridge, '_port_open', lambda *_a, **_kw: True)
    monkeypatch.setattr(tor_bridge, '_bootstrap_progress', lambda _state: 100)
    monkeypatch.setattr(tor_bridge, '_bootstrap_complete', lambda _state: True)
    assert tor_bridge.validate_state()[0] == state

    state['verified_until'] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    assert tor_bridge.validate_state()[1] == 'verification_expired'
    state['verified_until'] = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    state['country_code'] = 'CN'
    assert tor_bridge.validate_state()[1] == 'forbidden_country'


def test_safe_summary_does_not_expose_cookie_or_raw_ip(monkeypatch):
    state = {
        'proxy_url': 'socks5h://127.0.0.1:19050',
        'socks_port': 19050,
        'control_port': 19051,
        'transport': 'webtunnel',
        'bundle_version': '15.0.26',
        'tor_daemon_version': '0.4.9.14',
        'bundle_sha256': 'bundle-hash',
        'country_code': 'AT',
        'verified_at': '2026-12-18T00:00:00+00:00',
        'verified_until': '2026-12-18T00:30:00+00:00',
        'bootstrap_progress': 100,
        'control_cookie': 'must-not-leak',
        'raw_egress_ip': '203.0.113.9',
    }
    monkeypatch.setattr(tor_bridge, '_read_state', lambda: state)
    monkeypatch.setattr(tor_bridge, 'validate_state', lambda **_kw: (state, ''))
    rendered = json.dumps(tor_bridge.safe_summary(state))
    assert 'must-not-leak' not in rendered
    assert '203.0.113.9' not in rendered
    assert 'AT' in rendered and '15.0.26' in rendered


def test_egress_country_skips_tor_special_t1_and_uses_next_probe(monkeypatch):
    import requests

    class Response:
        def __init__(self, url):
            self.url = url

        def raise_for_status(self):
            return None

        def json(self):
            if 'country.is' in self.url:
                return {'country': 'T1'}
            if 'ifconfig.co' in self.url:
                return {'country_iso': 'AT', 'country_code': 'AT'}
            return {}

    class Session:
        trust_env = True

        def get(self, url, **_kwargs):
            return Response(url)

    monkeypatch.setattr(requests, 'Session', Session)
    result = tor_bridge.egress_country('socks5h://127.0.0.1:19050', timeout=1)
    assert result == {'country': 'AT', 'probe': 'ifconfig.co'}


def test_tor_cli_is_registered_and_status_available(monkeypatch, capsys):
    monkeypatch.setattr(tor_cli.config_mod, 'load_strict', lambda: {'require_tor': True})
    monkeypatch.setattr(tor_bridge, 'safe_summary', lambda: {
        'available': True,
        'proxy_url': 'socks5h://127.0.0.1:19050',
        'transport': 'webtunnel',
        'bootstrap_progress': 100,
        'country_code': 'AT',
    })
    assert tor_cli.main(['status', '--json']) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['effective_source'] == 'project-tor'
    assert cli.MODULES['tor'] == 'tor_cli'
