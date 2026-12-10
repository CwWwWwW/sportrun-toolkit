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
    monkeypatch.setattr('builtins.input', lambda *a, **k: 'acct-a,acct-b')
    out = multirun._select(_rows())
    assert {r['openid'] for r in out} == {'openid-a', 'openid-b'}


def test_plan_does_not_execute(menv, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: calls.append(1) or True)
    rc = multirun.main(['plan', '--accounts', 'all'])
    assert rc == 0
    assert calls == []
    assert '不执行' in capsys.readouterr().out


def test_loop_executes_two_accounts_with_manual_switch(menv, monkeypatch):
    seen = []
    monkeypatch.setattr(multirun, '_enabled', lambda row: True)
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snap: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: seen.append(a) or True)
    rc = multirun.main(['run', '--task', 'health', '--accounts', 'all', '--yes'])
    assert rc == 0
    assert len(seen) == 2


def test_wait_switch_retries_until_identity_matches(menv, monkeypatch):
    ids = iter([{'openid': 'openid-a'}, {'openid': 'openid-b'}])
    monkeypatch.setattr(multirun, '_identity', lambda: next(ids))
    monkeypatch.setattr('sys.stdin.isatty', lambda: True)
    monkeypatch.setattr('builtins.input', lambda *a, **k: '')
    row = _rows()[1]
    assert multirun._wait_switch(row) == 'ok'


def test_noninteractive_mismatch_skips(menv, monkeypatch):
    monkeypatch.setattr(multirun, '_identity', lambda: {'openid': 'openid-a'})
    monkeypatch.setattr('sys.stdin.isatty', lambda: False)
    called = []
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'reload_config', lambda: {})
    assert multirun.main(['run', '--task', 'health', '--accounts', 'acct-b', '--yes']) == 1
    assert called == []


def test_000005_is_skip(menv, monkeypatch, capsys):
    pass
    monkeypatch.setattr(multirun, '_enabled', lambda row: True)
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snap: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: False)
    monkeypatch.setattr(multirun.R, 'LAST_RUN_RESULT', {'start_retcode': '000005'})
    rc = multirun.main(['run', '--task', 'health', '--accounts', 'acct-a', '--yes'])
    assert rc == 0
    out = capsys.readouterr().out
    assert '000005' in out


def test_duplicate_is_skipped(menv, monkeypatch):
    # 不能用本地“已完成”记录跳过；必须调用内核，由服务端判断是否重复
    called = []
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snap: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    assert multirun.main(['run', '--task', 'health', '--accounts', 'all', '--yes']) == 0
    assert len(called) == 2


def test_unknown_account_returns_2(menv):
    assert multirun.main(['run', '--task', 'health', '--accounts', 'typo', '--yes']) == 2

def test_batch_lock_returns_4(menv, monkeypatch):
    monkeypatch.setattr(multirun, '_batch_lock', lambda: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    assert multirun.main(['run', '--task', 'health', '--accounts', 'all', '--yes']) == 4


def test_disabled_flag_does_not_skip_kernel(menv, monkeypatch):
    rows = _rows()
    db.set_account(rows[0]['openid'], {'enabled': 0})
    called = []
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snap: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    assert multirun.main(['run', '--task', 'health', '--accounts', rows[0]['alias'], '--yes']) == 0
    assert called

def test_restore_with_no_initial_account(menv, monkeypatch):
    multirun.CFG_PATH.write_text('{}', encoding='utf-8')
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: True)
    assert multirun.main(['run', '--task', 'health', '--accounts', 'acct-a', '--yes']) == 0
    assert json.loads(multirun.CFG_PATH.read_text(encoding='utf-8')) == {}
    assert all(row['active'] == 0 for row in db.list_accounts('master'))
