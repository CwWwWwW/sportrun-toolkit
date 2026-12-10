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
    return tmp_path


def test_db_transfer_preserves_active_and_fields(menv):
    db.ensure_account('openid-c', 'user-c', 'SH001005', 'acct-c', active=True)
    db.create_subdb('target2')
    db.set_account('openid-c', {'status.note_test': 'x', 'note': 'keep'})
    info = db.transfer_account('openid-c', db._owner_of('openid-c'), 'target2', ['alias', 'note'])
    assert info['to'] == 'target2'
    row = db.show_account('openid-c')['account']
    assert row['active'] == 1
    assert row['note'] == 'keep'
