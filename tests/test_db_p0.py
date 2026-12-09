import json

from sportrun import db


import pytest


@pytest.fixture
def dbenv(tmp_path, monkeypatch):
    from sportrun import db
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    db.ensure_master()
    return tmp_path


def test_export_import_preserves_all_tables(dbenv, tmp_path):
    db.ensure_account('openid-x', 'user-x', 'SH001005', 'acct-x', active=True)
    db.ensure_account('openid-y', 'user-y', alias='acct-y')
    db.set_daily('openid-x', '2026-01-01', 'health', 'd-x', 1.5, 1.0)
    db.add_run('openid-x', 'health', '2026-01-01', 'd-x', 1.5, 1.0)
    art = dbenv / 'art1.json'
    art.write_text('{}', encoding='utf-8')
    db.add_artifact(art, 'd-x', 'openid-x', 'manual')
    db.delete_account('openid-y')
    out = dbenv / 'bundle.json'
    db.export_data('master', out)
    import shutil
    shutil.rmtree(db.DB_DIR)
    db.ensure_master()
    result = db.import_data(out)
    assert result['count'] == 1
    assert db._owner_of('openid-x')
    assert db.show_account('openid-x')['runs'][0]['detail_id'] == 'd-x'
    assert db.today_done('openid-x', '2026-01-01')['health']['detailId'] == 'd-x'
    m = db._master()
    try:
        assert m.execute("SELECT COUNT(*) c FROM tombstones WHERE openid='openid-y'").fetchone()['c'] == 1
        assert m.execute('SELECT COUNT(*) c FROM artifacts').fetchone()['c'] >= 1
    finally:
        m.close()
    assert result['report']['ok'] is True


def test_tombstone_blocks_run_and_artifact_resurrection(dbenv):
    db.ensure_account('dead-openid', 'dead-user')
    db.delete_account('dead-openid')
    assert db._tombstoned('dead-openid')
    (dbenv / 'work' / 'sportrun_run_2026-01-01.json').write_text(json.dumps(
        {'date': '2026-01-01', 'detailId': 'dead-detail', 'mileage': 1.5}), encoding='utf-8')
    db.check_consistency(fix=True, import_legacy=True)
    assert db._owner_of('dead-openid') == ''
    assert db.add_run('dead-openid', 'health', '2026-01-01', 'dead-detail') == {}


def test_query_with_delete_is_blocked(dbenv, capsys):
    db.ensure_account('openid-q', 'user-q')
    rc = db.main(['query', '--db', 'master', '--sql',
                  'WITH x AS (SELECT 1) DELETE FROM accounts'])
    assert rc != 0
    assert db._owner_of('openid-q') != ''


def test_active_is_unique(dbenv):
    db.ensure_account('openid-1', 'user-1', active=True)
    db.ensure_account('openid-2', 'user-2', active=True)
    rows = {r['openid']: r for r in db.list_accounts('master')}
    assert rows['openid-1']['active'] == 0
    assert rows['openid-2']['active'] == 1
    db.set_account('openid-1', {'active': 1})
    rows = {r['openid']: r for r in db.list_accounts('master')}
    assert rows['openid-1']['active'] == 1
    assert rows['openid-2']['active'] == 0
