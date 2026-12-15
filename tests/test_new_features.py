import json

import pytest

from sportrun import db
from sportrun import morning
from sportrun import runner as R


def test_cli_usage_has_new_commands():
    from sportrun import cli
    assert 'sportrun db' in cli.USAGE
    assert 'sportrun multi' in cli.USAGE
    assert 'sportrun repair' in cli.USAGE
    assert 'sportrun detect' in cli.USAGE
    assert 'sportrun web' not in cli.USAGE


def test_repair_json_and_unknown(monkeypatch, capsys):
    from sportrun import repair
    monkeypatch.setitem(repair.DETECTORS, 'config', lambda: repair._item('config', 'ok', 'mock'))
    assert repair.main(['detect', '--json', 'config']) == 0
    out = capsys.readouterr().out
    data = json.loads(out[out.index('{'):])
    assert data['targets'][0]['target'] == 'config'
    assert repair.main(['repair', 'no-such']) == 2


def test_morning_now_out_of_window_no_start(monkeypatch):
    monkeypatch.setattr(morning, 'in_morning_window', lambda: False)
    monkeypatch.setattr(morning.A, 'log', lambda *a, **k: None)
    called = []
    monkeypatch.setattr(morning, 'attempt_run', lambda *a, **k: called.append(1) or (0, 'x'))
    assert morning.main(['--now']) == 0
    assert called == []


def test_morning_swipe_precheck_blocks_start(monkeypatch):
    monkeypatch.setattr(morning, 'get_line_info', lambda *a: {'retcode': '000000', 'lineId': '1'})
    monkeypatch.setattr(morning, 'log_line', lambda *a: None)
    monkeypatch.setattr(morning.A, 'log', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'swipeStatus': '2'})
    monkeypatch.setattr(morning.A, 'start_run', lambda *a, **k: pytest.fail('不应 startRun'))
    status, detail = morning._attempt_run_inner()
    assert status == 1 and detail == 'swipe_required'


def test_runner_preflight_identity_mismatch(monkeypatch):
    monkeypatch.setattr(R, 'OPENID', 'openid-config')
    monkeypatch.setattr(R, 'log', lambda *a, **k: None)
    monkeypatch.setattr(R.nodeutil, 'resolve_node', lambda: 'node')
    monkeypatch.setattr(R, '_port_open', lambda port: True)
    monkeypatch.setattr(R, 'current_wechat_identity', lambda: {'openid': 'openid-other'})
    assert R.stop_prereqs_ok() is False


def test_accounts_set_syncs_db(tmp_path, monkeypatch):
    from sportrun import accounts
    cfg = tmp_path / 'sportrun.json'
    acc = tmp_path / 'accounts.json'
    monkeypatch.setattr(accounts, 'CONFIG', cfg)
    monkeypatch.setattr(accounts, 'ACCOUNTS', acc)
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    import argparse
    rc = accounts.cmd_set(argparse.Namespace(openid='openid-acc', userid='userid-acc',
                                             name='acct-test', school='SH001005', note=''))
    assert rc == 0
    assert db.get_account('openid-acc') is not None
    assert db.read_snapshot()['accounts'] == 1
