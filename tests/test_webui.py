import re
import urllib.error
import urllib.parse
import urllib.request

import pytest

from sportrun import webui


@pytest.fixture
def web(tmp_path, monkeypatch):
    cfg = tmp_path / 'sportrun.json'
    cfg.write_text('{"api":"https://go.sportoa.com","openid":"ori0t5WURq9DdHgFN84uJ1t4fWwk","userid":"20251117164316930964","pace":"6:00"}', encoding='utf-8')
    monkeypatch.setattr(webui, 'CONFIG', cfg)
    monkeypatch.setattr(webui, 'ACCOUNTS', tmp_path / 'accounts.json')
    srv = webui.create_server(0)
    import threading
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    url = 'http://127.0.0.1:%d/' % srv.server_address[1]
    yield url, srv, cfg
    srv.shutdown()


def _csrf(html_text):
    m = re.search(r'name="csrf" value="([0-9a-f]+)"', html_text)
    return m.group(1)


def test_get_page_contains_fields(web):
    url, srv, cfg = web
    with urllib.request.urlopen(url, timeout=10) as r:
        body = r.read().decode('utf-8')
    assert r.status == 200
    for token in ('个人配置管理', 'datakey', 'User-Agent', '默认校区', '多账号管理'):
        assert token in body
    assert 'ori0t5WURq9DdHgFN84uJ1t4fWwk' not in body


def test_save_requires_csrf(web):
    url, srv, cfg = web
    req = urllib.request.Request(url + 'save', data=urllib.parse.urlencode({'pace': '7:00'}).encode())
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req, timeout=10)
    assert ei.value.code == 403


def test_save_updates_config(web):
    url, srv, cfg = web
    with urllib.request.urlopen(url, timeout=10) as r:
        body = r.read().decode('utf-8')
    token = _csrf(body)
    data = urllib.parse.urlencode({'csrf': token, 'pace': '7:30', 'campus_default': 'wenxiang', 'stealth': '1'}).encode()
    req = urllib.request.Request(url + 'save', data=data)
    with urllib.request.urlopen(req, timeout=10) as r:
        r.read()
    import json
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['pace'] == '7:30'
    assert saved['campus_default'] == 'wenxiang'
    assert saved['stealth'] is True


def test_profile_apply_updates_brand_and_ua(web):
    url, srv, cfg = web
    with urllib.request.urlopen(url, timeout=10) as r:
        token = _csrf(r.read().decode('utf-8'))
    data = urllib.parse.urlencode({'csrf': token, 'preset': 'redmi-note12'}).encode()
    with urllib.request.urlopen(urllib.request.Request(url + 'profile', data=data), timeout=10) as r:
        r.read()
    import json
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['brand'] == 'Redmi'
    assert 'MiniProgramEnv/android' in saved['ua']
