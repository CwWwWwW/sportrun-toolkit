import pytest

from sportrun import db


@pytest.fixture
def dbenv(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    db.ensure_master()
    return tmp_path


def test_ensure_account_rejects_masked_identity():
    with pytest.raises(ValueError):
        db.ensure_account('ori0****', '')
    with pytest.raises(ValueError):
        db.ensure_account('oriVALID0000000000000000', '2025****64')


def test_delete_all_database_requires_yes_noninteractive(monkeypatch, capsys):
    monkeypatch.setattr('sys.stdin.isatty', lambda: False)
    assert db.main(['delete', '--all']) == 2
    assert '--yes' in capsys.readouterr().err


def test_delete_all_database(dbenv):
    db.ensure_account('oriA000000000000000000000A', '20250101000000000001', alias='a')
    db.create_subdb('manual')
    assert db.read_snapshot()['accounts'] == 1
    assert db.main(['delete', '--all', '--yes']) == 0
    backups = list(db.BACKUP_DIR.glob('*.json'))
    assert backups
    snap = db.read_snapshot()
    assert snap['exists'] is True
    assert snap['accounts'] == 0
    assert snap['subdbs'] == 0
    assert db.list_accounts('master') == []


def test_delete_without_account_or_all_is_usage_error(dbenv):
    assert db.main(['delete']) == 2

def test_db_backup_and_verify(dbenv, tmp_path):
    db.ensure_account('oriB0000000000000000000B', '20250101000000000002', alias='b')
    out = tmp_path / 'backup.json'
    assert db.main(['backup', '--out', str(out)]) == 0
    assert out.exists()
    data = __import__('json').loads(out.read_text(encoding='utf-8'))
    assert data['format'] == 'sportrun-db'
    assert db.main(['verify']) == 0

def test_delete_all_durable_after_startup_import(dbenv):
    import json
    cfg = {'openid': 'oriDURABLE000000000000001', 'userid': '20250101000000000001'}
    (dbenv / 'config/sportrun.json').write_text(json.dumps(cfg), encoding='utf-8')
    (dbenv / 'config/accounts.json').write_text(json.dumps(
        {'active': 'a', 'accounts': {'a': {'openid': cfg['openid'], 'userid': cfg['userid']}}}),
        encoding='utf-8')
    assert db.main(['delete', '--all', '--yes']) == 0
    db.check_consistency(fix=True, import_legacy=True)
    assert db.list_accounts('master') == []


def test_masked_artifact_becomes_orphan_not_crash(dbenv):
    import json
    (dbenv / 'work/sportrun_run_2026-01-01.json').write_text(json.dumps({
        'date': '2026-01-01', 'detailId': 'masked-detail', 'openid': 'ori0****',
        'mileage': 1.5, 'start_ts': 1,
    }), encoding='utf-8')
    report = db.check_consistency(fix=True, import_legacy=True)
    assert report['ok'] is True
    m = db._master()
    try:
        assert m.execute('SELECT COUNT(*) c FROM legacy_orphans').fetchone()['c'] >= 1
        assert m.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c'] == 0
    finally:
        m.close()

def test_delete_all_reports_locked_files(dbenv, monkeypatch):
    from pathlib import Path
    db.ensure_account('oriLOCK0000000000000000001', '20250101000000000003', alias='lock')
    original = Path.replace
    def fake_replace(self, target):
        if self.name == 'master.sqlite3':
            raise PermissionError('locked')
        return original(self, target)
    monkeypatch.setattr(Path, 'replace', fake_replace)
    with pytest.raises(RuntimeError):
        db.delete_all_databases(backup=False)

def test_delete_all_backs_up_unregistered_subdb(dbenv):
    import sqlite3
    db.ensure_account('oriREG00000000000000000001', '20250101000000000004', alias='reg')
    orphan = dbenv / 'db' / 'accounts' / 'sub-orphan-test.sqlite3'
    conn = sqlite3.connect(str(orphan))
    conn.execute('CREATE TABLE accounts(openid TEXT PRIMARY KEY, alias TEXT)')
    conn.execute("INSERT INTO accounts(openid,alias) VALUES('oriORPHAN00000000000001','orphan')")
    conn.commit()
    conn.close()
    result = db.delete_all_databases(backup=True)
    backup_dir = dbenv / result['backup']
    assert backup_dir.exists()
    assert (backup_dir / 'sub-orphan-test.sqlite3').exists()