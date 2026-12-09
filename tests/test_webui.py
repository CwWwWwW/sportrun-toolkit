import json
import re
import urllib.error
import urllib.parse
import urllib.request

import pytest

from sportrun import webui


@pytest.fixture
def web(tmp_path, monkeypatch):
    cfg = tmp_path / 'sportrun.json'
    cfg.write_text(json.dumps({
        'api': 'https://go.sportoa.com',
        'openid': 'oriTEST0000000000000000000',
        'userid': '20250101000000000000',
        'datakey': '0123456789abcdef0123456789abcdef',
        'linekey': '11111111111111111111111111111111',
        'schoolkey': '22222222222222222222222222222222',
        'pace': '6:00', 'campus_default': 'shangchuan', 'stealth': True,
        'campus': {'shangchuan': {'areaNo': 'SH00100502', 'latitude': '31.280848', 'longitude': '121.656922'}},
    }), encoding='utf-8')
    monkeypatch.setattr(webui, 'CONFIG', cfg)
    monkeypatch.setattr(webui, 'ACCOUNTS', tmp_path / 'accounts.json')
    monkeypatch.setattr(webui, 'AUDIT', tmp_path / 'audit.jsonl')
    monkeypatch.setattr(webui, 'LOCAL_STATE', tmp_path / 'sportrun_state.json')
    from sportrun import opsec
    monkeypatch.setattr(opsec, 'WORK', tmp_path)
    monkeypatch.setattr(opsec, 'AUDIT', tmp_path / 'audit.jsonl')
    srv = webui.create_server(0)
    import threading
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        yield 'http://127.0.0.1:%d/' % srv.server_address[1], srv, cfg, tmp_path
    finally:
        srv.shutdown()
        srv.server_close()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read().decode('utf-8')


def _csrf(page):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)


def _post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode())
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read()


def test_page_shows_everything_unhidden(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    assert 'oriTEST0000000000000000000' in page
    assert '20250101000000000000' in page
    assert '0123456789abcdef0123456789abcdef' in page
    assert '完整显示' in page
    assert '账号切换指南' in page
    assert 'xiaomi-13' in page and 'samsung-s23' in page
    assert '其他配置项' in page
    assert '服务端能看到什么' in page
    assert 'Accept-Encoding' in page and 'metersArray' in page
    assert '未发送' in page
    assert '代理（proxies）有什么用' in page
    assert '出口 IP' in page


def test_csrf_still_required(web):
    url, srv, cfg, tmp = web
    req = urllib.request.Request(url + 'save', data=urllib.parse.urlencode({'pace': '7:00'}).encode())
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req, timeout=10)
    assert ei.value.code == 403


def test_save_updates_config(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    _post(url + 'save', {'csrf': _csrf(page), 'pace': '7:30', 'campus_default': 'wenxiang', 'stealth': '1'})
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['pace'] == '7:30'
    assert saved['campus_default'] == 'wenxiang'
    assert saved['stealth'] is True


def test_profile_apply_updates_brand_and_ua(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    _post(url + 'profile', {'csrf': _csrf(page), 'preset': 'huawei-mate40'})
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['brand'] == 'HUAWEI'
    assert saved['model'] == 'NOH-AN00'
    assert 'MiniProgramEnv/android' in saved['ua']


def test_account_add_switch_delete(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    token = _csrf(page)
    _post(url + 'account/add', {'csrf': token, 'name': 'test-a',
                                'openid': 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA',
                                'userid': '11111111111111111111'})
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['openid'] == 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA'
    assert saved['userid'] == '11111111111111111111'
    acc = json.loads((tmp / 'accounts.json').read_text(encoding='utf-8'))
    assert 'test-a' in acc['accounts'] and acc['active'] == 'test-a'
    page = _get(url)
    assert 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA' in page
    _post(url + 'account/delete', {'csrf': _csrf(page), 'name': 'test-a'})
    acc = json.loads((tmp / 'accounts.json').read_text(encoding='utf-8'))
    assert 'test-a' not in acc['accounts']

def _http_response(url, method='GET', data=None, headers=None):
    import http.client
    parsed = urllib.parse.urlparse(url)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=10)
    body = urllib.parse.urlencode(data).encode() if data else None
    path = parsed.path or '/'
    if parsed.query:
        path += '?' + parsed.query
    conn.request(method, path, body=body, headers=headers or {})
    resp = conn.getresponse()
    payload = resp.read()
    conn.close()
    return resp.status, payload.decode('utf-8', 'replace')


def test_host_header_rejected(web):
    url, srv, cfg, tmp = web
    parsed = urllib.parse.urlparse(url)
    import http.client
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=10)
    conn.request('GET', '/', headers={'Host': 'evil.example'})
    resp = conn.getresponse()
    assert resp.status == 403
    resp.read()
    conn.close()


def test_api_status_and_unknown_action(web):
    url, srv, cfg, tmp = web
    status, body = _http_response(url + 'api/status')
    assert status == 200
    assert 'debugger' in json.loads(body)
    page = _get(url)
    code, out = _http_response(url + 'api/action', 'POST',
                               {'csrf': _csrf(page), 'action': 'no-such-action'})
    assert code == 400


def test_job_roundtrip(web, monkeypatch):
    url, srv, cfg, tmp = web
    monkeypatch.setitem(webui.ACTION_FUNCS, 'echo_test', lambda: (print('hello-audit'), {'ok': True})[1])
    page = _get(url)
    code, body = _http_response(url + 'api/action', 'POST',
                                {'csrf': _csrf(page), 'action': 'echo_test'})
    assert code == 200
    job_id = json.loads(body)['id']
    import time
    for _ in range(40):
        status, raw = _http_response(url + 'api/job?id=' + urllib.parse.quote(job_id))
        job = json.loads(raw)
        if job.get('status') != 'running':
            break
        time.sleep(0.1)
    assert job['status'] == 'done'
    assert 'hello-audit' in job['output']
    assert job['result'] == {'ok': True}


def test_display_value_escapes_html(web):
    assert '<img' not in webui.display_value('proxies', {'https': '<img src=x>'}, 'text')


def test_account_scope_does_not_reset_stealth(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'account',
                         'openid': 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA'})
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['stealth'] is True
    assert saved['openid'] == 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA'


def test_save_rejects_bad_values(web):
    url, srv, cfg, tmp = web
    page = _get(url)
    before = cfg.read_text(encoding='utf-8')
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'km': 'abc', 'stealth': '1'})
    assert cfg.read_text(encoding='utf-8') == before
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'account', 'proxies': 'not-json'})
    assert cfg.read_text(encoding='utf-8') == before


def test_corrupt_config_reports_error(web):
    url, srv, cfg, tmp = web
    cfg.write_text('{broken', encoding='utf-8')
    status, body = _http_response(url)
    assert status == 500
    assert '损坏' in body


def test_malformed_content_length(web):
    import socket
    url, srv, cfg, tmp = web
    parsed = urllib.parse.urlparse(url)
    with socket.create_connection((parsed.hostname, parsed.port), timeout=5) as sock:
        sock.sendall(b'POST /save HTTP/1.1\r\nHost: ' + ('127.0.0.1:%d' % parsed.port).encode()
                     + b'\r\nContent-Length: abc\r\n\r\n')
        data = sock.recv(4096)
    assert b'400' in data


def test_cancel_job(web, monkeypatch):
    import time
    url, srv, cfg, tmp = web

    def spin():
        for _ in range(5000):
            time.sleep(0.01)

    monkeypatch.setitem(webui.ACTION_FUNCS, 'spin_test', spin)
    page = _get(url)
    token = _csrf(page)
    code, body = _http_response(url + 'api/action', 'POST',
                                {'csrf': token, 'action': 'spin_test'})
    assert code == 200
    job_id = json.loads(body)['id']
    time.sleep(0.5)
    code, res = _http_response(url + 'api/job/cancel', 'POST',
                               {'csrf': token, 'id': job_id})
    assert code == 200
    assert json.loads(res)['cancelled'] is True
    job = {}
    for _ in range(50):
        _, raw = _http_response(url + 'api/job?id=' + urllib.parse.quote(job_id))
        job = json.loads(raw)
        if job.get('status') != 'running':
            break
        time.sleep(0.1)
    assert job.get('status') == 'cancelled'
