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
    assert 'ori0t5WURq9DdHgFN84uJ1t4fWwk' in page
    assert '20251117164316930964' in page
    assert 'f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1' in page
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
