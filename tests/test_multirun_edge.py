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


def test_unknown_account_returns_2(menv, capsys):
    assert multirun.main(['--task', 'health', '--accounts', 'typo', '--yes', '--dry-run']) == 2
    assert '未知账号' in capsys.readouterr().out


def test_identity_mismatch_skips_without_start(menv, monkeypatch):
    monkeypatch.setattr(multirun, '_enabled', lambda row: True)
    monkeypatch.setattr(multirun, '_task_done', lambda row, task: False)
    monkeypatch.setattr(multirun.R, 'current_wechat_identity', lambda: {'openid': 'openid-a'})
    called = []
    monkeypatch.setattr(multirun, '_run_one', lambda *a, **k: called.append(a) or {'status': 'ok'})
    rc = multirun.main(['--task', 'health', '--accounts', 'all', '--yes'])
    assert rc == 0
    assert len(called) == 1  # 只有 openid-a 匹配当前微信


def test_000005_classified_as_limit():
    kind, detail = multirun._classify_failure(
        {'status': 'start_failed', 'start_retcode': '000005', 'retmsg': '已完成'}, 1)
    assert kind == 'limit'


def test_residual_and_window_abort_classification():
    assert multirun._classify_failure({'status': 'stop_failed', 'stop_retcode': 'HTTP_500'}, 1)[0] == 'residual'
    assert multirun._classify_failure({'status': 'window_rejected', 'start_retcode': '000010'}, 1)[0] == 'out_of_window'
    assert multirun._classify_failure({'status': 'preflight_failed'}, 1)[0] == 'abort'


def test_batch_lock_exclusive(menv, monkeypatch):
    monkeypatch.setattr(multirun, '_batch_lock', lambda: None)
    assert multirun.main(['--task', 'health', '--accounts', 'all', '--yes']) == 4


def test_db_transfer_preserves_active_and_fields(menv):
    db.ensure_account('openid-c', 'user-c', 'SH001005', 'acct-c', active=True)
    db.create_subdb('target2')
    db.set_account('openid-c', {'status.today_health': 'd-c', 'note': 'keep'})
    info = db.transfer_account('openid-c', db._owner_of('openid-c'), 'target2', ['alias', 'note'])
    assert info['to'] == 'target2'
    row = db.show_account('openid-c')['account']
    assert row['active'] == 1
    assert row['note'] == 'keep'
    assert db.today_done('openid-c').get('health', {}).get('detailId') is None
