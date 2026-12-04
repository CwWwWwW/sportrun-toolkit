import json

import pytest

from sportrun import accounts, opsec, privacy


@pytest.fixture
def store(tmp_path, monkeypatch):
    cfg = tmp_path / 'sportrun.json'
    cfg.write_text(json.dumps({'api': 'x', 'schoolId': 'SH001005'}), encoding='utf-8')
    monkeypatch.setattr(accounts, 'CONFIG', cfg)
    monkeypatch.setattr(accounts, 'ACCOUNTS', tmp_path / 'accounts.json')
    monkeypatch.setattr(privacy, 'harden_config', lambda *a, **k: 'ok')
    monkeypatch.setattr(opsec, 'audit_event', lambda *a, **k: 'hash')
    return tmp_path


def test_set_switches_config_and_masks_output(store, capsys):
    code = accounts.main(['set', '--openid', 'oriTEST0000000000000000000',
                          '--userid', '20250101000000000000', '--name', 'test-a'])
    out = capsys.readouterr().out
    assert code == 0
    cfg = json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))
    assert cfg['openid'] == 'oriTEST0000000000000000000'
    assert cfg['userid'] == '20250101000000000000'
    assert 'oriTEST0000000000000000000' not in out


def test_list_and_use(store, capsys):
    accounts.main(['set', '--openid', 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA', '--userid', '11111111111111111111', '--name', 'a'])
    accounts.main(['set', '--openid', 'oriBBBBBBBBBBBBBBBBBBBBBBBBBBB', '--userid', '22222222222222222222', '--name', 'b'])
    assert accounts.main(['use', 'a']) == 0
    cfg = json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))
    assert cfg['openid'] == 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA'
    assert accounts.main(['list']) == 0
    out = capsys.readouterr().out
    assert 'a' in out and '*' in out
    assert 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA' not in out


def test_import_file(store, capsys):
    p = store / 'import.json'
    p.write_text(json.dumps({'openid': 'oriCCCCCCCCCCCCCCCCCCCCCCCCCCC', 'userid': '33333333333333333333'}), encoding='utf-8')
    assert accounts.main(['import', str(p)]) == 0
    data = accounts.load_accounts()
    assert data['accounts']


def test_delete(store):
    accounts.main(['set', '--openid', 'oriDDDDDDDDDDDDDDDDDDDDDDDDDDD', '--userid', '44444444444444444444', '--name', 'x'])
    assert accounts.main(['delete', 'x']) == 0
    assert 'x' not in accounts.load_accounts()['accounts']


def test_show(store, capsys):
    assert accounts.main(['show']) == 0
    out = capsys.readouterr().out
    assert 'openid' in out
