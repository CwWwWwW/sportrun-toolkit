import json

import pytest

from sportrun import db
from sportrun import multirun


@pytest.fixture
def menv(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(multirun, 'CFG_PATH', tmp_path / 'config' / 'sportrun.json')
    db.ensure_master()
    db.ensure_account('openid-a', 'user-a', 'SH001005', 'acct-a', active=True)
    db.ensure_account('openid-b', 'user-b', 'SH001005', 'acct-b')
    (tmp_path / 'config').mkdir(exist_ok=True)
    (tmp_path / 'config' / 'sportrun.json').write_text(json.dumps(
        {'openid': 'openid-a', 'userid': 'user-a', 'campus_default': 'shangchuan',
         'pace': '6:00', 'km': 1.52}), encoding='utf-8')
    monkeypatch.setattr(multirun.R, 'reload_config', lambda: {})
    return tmp_path


def _rows():
    return db.list_accounts('master')


def test_select_accounts_by_alias(menv, monkeypatch):
    rows = _rows()
    answers = iter(['acct-a,acct-b'])
    monkeypatch.setattr('builtins.input', lambda *a, **k: next(answers))
    out = multirun._select(rows)
    assert {r['openid'] for r in out} == {'openid-a', 'openid-b'}


def test_multi_dry_run_switch_and_restore(menv, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(multirun, '_run_one',
                        lambda row, task, campus, pace, km: calls.append(row['openid']) or {'status': 'ok'})
    rc = multirun.main(['--task', 'health', '--accounts', 'all', '--yes', '--dry-run'])
    assert rc == 0
    assert calls == []


def test_multi_executes_selected_and_restores(menv, monkeypatch):
    seen = []
    monkeypatch.setattr(multirun.R, 'today_state', lambda: {})
    monkeypatch.setattr(multirun, '_enabled', lambda row: True)
    monkeypatch.setattr(multirun.R, 'current_wechat_identity',
                        lambda: {'openid': 'openid-a', 'userid': 'user-a'})
    monkeypatch.setattr(multirun, '_task_done', lambda row, task: False)
    monkeypatch.setattr(multirun, '_run_one',
                        lambda row, task, campus, pace, km: seen.append(row['openid']) or {'status': 'ok'})
    rc = multirun.main(['--task', 'health', '--accounts', 'all', '--yes'])
    assert rc == 0
    assert 'openid-a' in seen
    cfg = json.loads(multirun.CFG_PATH.read_text(encoding='utf-8'))
    assert cfg['openid'] == 'openid-a'


def test_multi_skip_done_account(menv, monkeypatch):
    monkeypatch.setattr(multirun.R, 'today_state', lambda: {'health': {'detailId': 'd1'}})
    called = []
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    result = multirun._run_one(_rows()[0], 'health', 'shangchuan', 360, 1.52)
    assert result['status'] == 'skip'
    assert called == []
