from pathlib import Path

p = Path('tests/test_webui.py')
s = p.read_text(encoding='utf-8')

# fake config values + isolate opsec audit/work; close server
old = '''    cfg = tmp_path / 'sportrun.json'
    cfg.write_text(json.dumps({
        'api': 'https://go.sportoa.com',
        'openid': 'ori0t5WURq9DdHgFN84uJ1t4fWwk',
        'userid': '20251117164316930964',
        'datakey': 'f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1',
        'pace': '6:00', 'campus_default': 'shangchuan',
        'campus': {'shangchuan': {'areaNo': 'SH00100502', 'latitude': '31.280848', 'longitude': '121.656922'}},
    }), encoding='utf-8')
    monkeypatch.setattr(webui, 'CONFIG', cfg)
    monkeypatch.setattr(webui, 'ACCOUNTS', tmp_path / 'accounts.json')
    monkeypatch.setattr(webui, 'AUDIT', tmp_path / 'audit.jsonl')
    srv = webui.create_server(0)
    import threading
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d/' % srv.server_address[1], srv, cfg, tmp_path
    srv.shutdown()
'''
new = '''    cfg = tmp_path / 'sportrun.json'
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
'''
assert old in s
s = s.replace(old, new)

# fake assertions
s = s.replace("    assert 'ori0t5WURq9DdHgFN84uJ1t4fWwk' in page", "    assert 'oriTEST0000000000000000000' in page")
s = s.replace("    assert '20251117164316930964' in page", "    assert '20250101000000000000' in page")
s = s.replace("    assert 'f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1' in page", "    assert '0123456789abcdef0123456789abcdef' in page")

# append new tests
extra = '''

def _http_response(url, method='GET', data=None, headers=None):
    import http.client
    parsed = urllib.parse.urlparse(url)
    conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=10)
    body = urllib.parse.urlencode(data).encode() if data else None
    conn.request(method, parsed.path or '/', body=body, headers=headers or {})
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
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'km': 'abc'})
    assert cfg.read_text(encoding='utf-8') == before
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'proxies': 'not-json'})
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
        sock.sendall(b'POST /save HTTP/1.1\\r\\nHost: ' + ('127.0.0.1:%d' % parsed.port).encode()
                     + b'\\r\\nContent-Length: abc\\r\\n\\r\\n')
        data = sock.recv(4096)
    assert b'400' in data
'''
s = s.rstrip() + extra
p.write_text(s, encoding='utf-8')
print('test_webui patched')
