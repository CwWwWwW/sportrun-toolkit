import json

import pytest

from sportrun import credentials as C
from sportrun import opsec


@pytest.fixture
def env(tmp_path, monkeypatch):
    from sportrun import db
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    cfg = tmp_path / 'sportrun.json'
    acc = tmp_path / 'accounts.json'
    cfg.write_text(json.dumps({'openid': 'old-openid', 'userid': 'old-userid',
                               'schoolId': 'SH001005', 'datakey': 'x'}), encoding='utf-8')
    monkeypatch.setattr(C, 'CFG_PATH', cfg)
    monkeypatch.setattr(C, 'ACCOUNTS_PATH', acc)
    monkeypatch.setattr(opsec, 'audit_event', lambda *a, **k: None)
    monkeypatch.setattr(C, 'privacy', C.privacy)
    return cfg, acc


def _det(openid='new-openid', userid='new-userid'):
    return {'ok': True, 'openid': openid, 'userid': userid, 'schoolId': 'SH001005',
            'studentNo': '20250101', 'auth': {}}


def test_sync_detects_and_records(env, monkeypatch):
    cfg, acc = env
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: _det())
    calls = []
    monkeypatch.setattr(opsec, 'audit_event', lambda kind, detail=None: calls.append((kind, detail)))
    result = C.sync_credential()
    assert result['ok'] and result['changed'] is True
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['openid'] == 'new-openid' and saved['userid'] == 'new-userid'
    accounts = json.loads(acc.read_text(encoding='utf-8'))
    names = accounts['accounts']
    assert accounts['active'] in names
    assert any(a.get('openid') == 'new-openid' for a in names.values())
    assert any(a.get('openid') == 'old-openid' for a in names.values())
    assert calls and calls[0][0] == 'credentials_sync'


def test_sync_no_change_records_current(env, monkeypatch):
    cfg, acc = env
    monkeypatch.setattr(C, 'detect_current_credential',
                        lambda timeout=60: _det('old-openid', 'old-userid'))
    result = C.sync_credential()
    assert result['ok'] and result['changed'] is False
    saved = json.loads(cfg.read_text(encoding='utf-8'))
    assert saved['openid'] == 'old-openid'
    accounts = json.loads(acc.read_text(encoding='utf-8'))
    assert accounts['accounts']


def test_sync_dry_run_does_not_write(env, monkeypatch):
    cfg, acc = env
    before = cfg.read_text(encoding='utf-8')
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: _det())
    result = C.sync_credential(dry_run=True)
    assert result['changed'] is True
    assert cfg.read_text(encoding='utf-8') == before
    assert not acc.exists()


def test_sync_failure_does_not_write(env, monkeypatch):
    cfg, acc = env
    before = cfg.read_text(encoding='utf-8')
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: {'ok': False, 'retmsg': 'no code'})
    result = C.sync_credential()
    assert result['ok'] is False
    assert cfg.read_text(encoding='utf-8') == before
    assert not acc.exists()


def test_cli_detect_mode(env, monkeypatch, capsys):
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: _det('old-openid', 'old-userid'))
    assert C.main(['--detect']) == 0
    out = capsys.readouterr().out
    assert '是否一致' in out


def test_sync_tombstoned_account_does_not_write_config(env, monkeypatch):
    cfg, acc = env
    from sportrun import db
    db.register_account({'openid': 'oriDEL000000000000000099', 'userid': 'U99'})
    db.delete_account('oriDEL000000000000000099')
    before = cfg.read_text(encoding='utf-8')
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': 'oriDEL000000000000000099', 'userid': 'U99',
        'schoolId': 'SH001005'})
    result = C.sync_credential()
    assert result['ok'] is False
    assert cfg.read_text(encoding='utf-8') == before
    assert not acc.exists()
