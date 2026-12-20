import json
import sqlite3
from pathlib import Path

import pytest

from sportrun import db


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    db.ensure_master()
    return tmp_path


def test_set_account_status_only_is_committed(env):
    openid = 'oriSTORAGE00000000000000001'
    db.register_account({'openid': openid, 'userid': 'U100'})
    db.set_account(openid, {'status.today_health': 'done'})
    conn = db._read_master()
    try:
        row = conn.execute(
            'SELECT value FROM status WHERE openid=? AND key=?',
            (openid, 'today_health'),
        ).fetchone()
        assert row['value'] == 'done'
    finally:
        conn.close()


def test_import_data_is_atomic_when_late_row_is_invalid(env, tmp_path):
    openid = 'oriSTORAGE00000000000000002'
    bundle = {
        'format': 'sportrun-db',
        'schema_version': '3',
        'master': {
            'accounts': [{
                'openid': openid, 'userid': 'U200', 'school_id': '',
                'alias': '', 'active': 0, 'status': 'active', 'note': '',
                'extra': '{}',
            }],
            'status': [{'key': 'missing-openid'}],
        },
    }
    path = tmp_path / 'bad-bundle.json'
    path.write_text(json.dumps(bundle), encoding='utf-8')
    with pytest.raises((KeyError, ValueError)):
        db.import_data(path)
    assert db.get_account(openid) is None


def test_enumerate_excludes_tombstoned_and_invalid_openids(env):
    valid = 'oriSTORAGE00000000000000003'
    ghost = 'oriSTORAGE00000000000000004'
    db.register_account({'openid': valid, 'userid': 'U300'})
    db.register_account({'openid': ghost, 'userid': 'U301'})
    conn = db._master()
    try:
        conn.execute(
            "INSERT INTO tombstones(openid,deleted_at,reason) VALUES(?,?,?)",
            (ghost, '2026-01-01', 'test'),
        )
        conn.execute(
            "INSERT INTO accounts(openid,userid,status) VALUES(?,?,?)",
            ('bad', 'U302', 'active'),
        )
        conn.commit()
    finally:
        conn.close()
    ids = {row['openid'] for row in db.enumerate_accounts()}
    assert ids == {valid}


def test_read_only_enumeration_does_not_migrate_v2(env, monkeypatch, tmp_path):
    old = tmp_path / 'old.sqlite3'
    conn = sqlite3.connect(str(old))
    try:
        conn.executescript(
            "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
            "INSERT INTO meta VALUES('schema_version','2');"
            "CREATE TABLE accounts(openid TEXT PRIMARY KEY, status TEXT);"
        )
        conn.commit()
    finally:
        conn.close()
    monkeypatch.setattr(db, 'MASTER_PATH', old)
    monkeypatch.setattr(db, 'DB_DIR', old.parent)
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'backups')
    with pytest.raises(RuntimeError, match='需要迁移'):
        db.enumerate_accounts()
    conn = sqlite3.connect(str(old))
    try:
        version = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()[0]
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    finally:
        conn.close()
    assert version == '2'
    assert tables == {'meta', 'accounts'}


def test_future_schema_is_rejected_before_any_ddl(env, tmp_path):
    newer = tmp_path / 'future.sqlite3'
    conn = sqlite3.connect(str(newer))
    try:
        conn.executescript(
            "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
            "INSERT INTO meta VALUES('schema_version','99');"
        )
        conn.commit()
    finally:
        conn.close()
    with pytest.raises(RuntimeError, match='高于当前程序'):
        db._connect(newer)
    conn = sqlite3.connect(str(newer))
    try:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    finally:
        conn.close()
    assert tables == {'meta'}


def test_backup_database_restores_importable_json_contract(env, tmp_path):
    openid = 'oriSTORAGE00000000000000005'
    db.register_account({'openid': openid, 'userid': 'U500'})
    result = db.backup_database(tmp_path / 'snapshot.json')
    assert set(result) == {'backup', 'exists', 'size'}
    assert result['exists'] is True and result['size'] > 0
    bundle = json.loads(Path(result['backup']).read_text(encoding='utf-8'))
    assert bundle['format'] == 'sportrun-db'
    assert [row['openid'] for row in bundle['master']['accounts']] == [openid]
    db.DB_DIR = tmp_path / 'restored-db'
    db.MASTER_PATH = db.DB_DIR / 'master.sqlite3'
    db.BACKUP_DIR = tmp_path / 'restored-backups'
    report = db.import_data(result['backup'])
    assert report['report']['ok'] is True and report['count'] == 1
    assert db.get_account(openid)['userid'] == 'U500'


def test_import_data_keeps_local_active_on_conflict(env, tmp_path):
    local = 'oriSTORAGE00000000000000006'
    incoming = 'oriSTORAGE00000000000000007'
    db.register_account({'openid': local, 'userid': 'U600'})
    db.set_active(local)
    bundle = {
        'format': 'sportrun-db', 'schema_version': '3',
        'master': {'accounts': [{
            'openid': incoming, 'userid': 'U601', 'school_id': '',
            'alias': '', 'active': 1, 'status': 'active', 'note': '',
            'extra': '{}',
        }]},
    }
    path = tmp_path / 'active-conflict.json'
    path.write_text(json.dumps(bundle), encoding='utf-8')
    result = db.import_data(path)
    assert any('保留本地 active' in item for item in result['warnings'])
    assert db.get_account(local)['active'] == 1
    assert db.get_account(incoming)['active'] == 0


def test_delete_all_rolls_back_when_moving_master_is_denied(env, monkeypatch, tmp_path):
    openid = 'oriSTORAGE00000000000000008'
    db.register_account({'openid': openid, 'userid': 'U800'})
    real_replace = db.os.replace

    def guarded_replace(src, dst):
        if str(src) == str(db.MASTER_PATH) and str(dst).endswith(db.MASTER_PATH.name):
            raise PermissionError('synthetic lock')
        return real_replace(src, dst)

    monkeypatch.setattr(db.os, 'replace', guarded_replace)
    with pytest.raises(RuntimeError, match='删除已回退'):
        db.delete_all_databases(backup=True)
    assert db.MASTER_PATH.exists()
    assert db.get_account(openid) is not None
    json_backups = list((tmp_path / 'db-backups').glob('db-*.json'))
    assert len(json_backups) == 1
    assert json.loads(json_backups[0].read_text(encoding='utf-8'))['format'] == 'sportrun-db'


def _make_v2_database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(
            "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
            "INSERT INTO meta VALUES('schema_version','2');"
            "CREATE TABLE accounts(openid TEXT PRIMARY KEY, userid TEXT, school_id TEXT, "
            "alias TEXT, created_date TEXT, created_at TEXT, updated_at TEXT, active INTEGER, "
            "enabled INTEGER DEFAULT 1, note TEXT, subdb TEXT, extra TEXT);"
            "CREATE TABLE subdbs(name TEXT PRIMARY KEY, path TEXT);"
            "INSERT INTO accounts(openid,userid,alias,extra) VALUES('oriV2MIGRATE00000000000000001','U1','old','{}');"
            "INSERT INTO subdbs VALUES('old','sub-old.sqlite3');"
        )
        conn.commit()
    finally:
        conn.close()


def test_migration_failure_mid_ddl_rolls_back_all_changes(tmp_path, monkeypatch):
    master = tmp_path / 'db' / 'master.sqlite3'
    _make_v2_database(master)
    before = master.read_bytes()
    monkeypatch.setattr(db, 'DB_DIR', master.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', master)
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    monkeypatch.setattr(db, 'ROOT', tmp_path)

    def failing_inner(conn, now):
        conn.execute('CREATE TABLE half_migration_probe (x INTEGER)')
        conn.execute('DROP TABLE IF EXISTS subdbs')
        raise RuntimeError('synthetic migration failure')

    monkeypatch.setattr(db, '_migrate_schema_inner', failing_inner)
    with pytest.raises(RuntimeError, match='synthetic migration failure'):
        db.ensure_master()

    conn = sqlite3.connect(str(master))
    try:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        columns = {row[1] for row in conn.execute('PRAGMA table_info(accounts)')}
        version = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
    finally:
        conn.close()
    assert 'subdbs' in tables and 'half_migration_probe' not in tables
    assert 'status' not in columns and 'enabled' in columns and 'subdb' in columns
    assert version == '2'
    assert master.read_bytes() == before
    backups = list((tmp_path / 'db-backups').glob('pre-single-db-v3-*.sqlite3'))
    assert len(backups) == 1
    conn = sqlite3.connect(str(backups[0]))
    try:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        conn.close()


def test_backup_failure_aborts_migration_before_any_change(tmp_path, monkeypatch):
    master = tmp_path / 'db' / 'master.sqlite3'
    _make_v2_database(master)
    before = master.read_bytes()
    monkeypatch.setattr(db, 'DB_DIR', master.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', master)
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')

    def fail_backup():
        raise RuntimeError('synthetic backup failure')

    monkeypatch.setattr(db, '_backup_before_migration', fail_backup)
    with pytest.raises(RuntimeError, match='synthetic backup failure'):
        db.ensure_master()
    assert master.read_bytes() == before


def test_future_schema_rejection_leaves_file_and_sidecars_unchanged(tmp_path, monkeypatch):
    master = tmp_path / 'db' / 'master.sqlite3'
    master.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(master))
    try:
        conn.executescript(
            "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"
            "INSERT INTO meta VALUES('schema_version','99');"
        )
        conn.commit()
    finally:
        conn.close()
    before = master.read_bytes()
    monkeypatch.setattr(db, 'DB_DIR', master.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', master)
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')

    with pytest.raises(RuntimeError, match='高于当前程序'):
        db.ensure_master()
    assert master.read_bytes() == before
    assert not (tmp_path / 'db' / 'master.sqlite3-wal').exists()
    assert not (tmp_path / 'db' / 'master.sqlite3-shm').exists()


def test_backup_failure_preserves_existing_target(env, monkeypatch, tmp_path):
    target = tmp_path / 'existing-backup.sqlite3'
    target.write_bytes(b'pre-existing-valid-backup-bytes')
    original = target.read_bytes()

    def fail_readonly_connection(*_args, **_kwargs):
        raise RuntimeError('synthetic source open failure')

    monkeypatch.setattr(db, '_ro_connect', fail_readonly_connection)
    with pytest.raises(RuntimeError, match='synthetic source'):
        db.backup_database(target)
    assert target.read_bytes() == original
    assert not list(tmp_path.glob('.backup-*'))


def test_backup_json_replace_failure_preserves_existing_target(env, monkeypatch, tmp_path):
    db.register_account({'openid': 'oriSTORAGE00000000000000012', 'userid': 'U12'})
    target = tmp_path / 'existing-backup.json'
    target.write_text('{"old":"keep"}', encoding='utf-8')
    original = target.read_bytes()
    real_replace = db.os.replace

    def fail_target_replace(src, dst):
        if str(dst) == str(target):
            raise OSError('synthetic replace failure')
        return real_replace(src, dst)

    monkeypatch.setattr(db.os, 'replace', fail_target_replace)
    with pytest.raises(OSError, match='synthetic replace'):
        db.backup_database(target)
    assert target.read_bytes() == original
    assert not list(tmp_path.glob('.backup-*.json'))


def test_import_preserves_today_status_and_all_run_fields(env, tmp_path):
    openid = 'oriSTORAGE00000000000000009'
    bundle = {
        'format': 'sportrun-db', 'schema_version': '3',
        'master': {
            'accounts': [{
                'openid': openid, 'userid': 'U900', 'school_id': '',
                'alias': '', 'active': 0, 'status': 'active', 'note': '',
                'extra': '{}',
            }],
            'status': [{'openid': openid, 'key': 'today_health', 'value': 'done', 'updated_at': 't'}],
            'runs': [{
                'openid': openid, 'kind': 'health', 'date': '2026-01-01',
                'detail_id': 'd900', 'mileage': 1.52, 'ts': 1.0,
                'status': 'verified', 'attribution': 'manual', 'artifact_path': 'x.json',
                'extra': '{"source":"import"}',
            }],
        },
    }
    path = tmp_path / 'roundtrip.json'
    path.write_text(json.dumps(bundle), encoding='utf-8')
    db.import_data(path)
    conn = db._read_master()
    try:
        status = conn.execute(
            'SELECT value FROM status WHERE openid=? AND key=?', (openid, 'today_health')
        ).fetchone()
        run = conn.execute(
            'SELECT status,attribution,artifact_path,extra FROM runs WHERE openid=?', (openid,)
        ).fetchone()
    finally:
        conn.close()
    assert status['value'] == 'done'
    assert dict(run) == {
        'status': 'verified', 'attribution': 'manual',
        'artifact_path': 'x.json', 'extra': '{"source":"import"}',
    }


def test_rejected_import_does_not_create_or_migrate_database(env, monkeypatch, tmp_path):
    fresh = tmp_path / 'never-created' / 'master.sqlite3'
    monkeypatch.setattr(db, 'DB_DIR', fresh.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', fresh)
    bundle = {
        'format': 'sportrun-db', 'schema_version': '3',
        'master': {
            'accounts': [{
                'openid': 'oriSTORAGE00000000000000010', 'userid': 'U10',
                'alias': '', 'active': 0, 'status': 'active', 'extra': '{}',
            }],
            'group_members': [{'group_name': 'missing-group', 'openid': 'oriSTORAGE00000000000000010'}],
        },
    }
    path = tmp_path / 'bad-member.json'
    path.write_text(json.dumps(bundle), encoding='utf-8')
    with pytest.raises(ValueError, match='不存在的分组'):
        db.import_data(path)
    assert not fresh.exists()


def test_import_rejects_dangling_group_members_without_partial_write(env, tmp_path):
    openid = 'oriSTORAGE00000000000000011'
    db.register_account({'openid': openid, 'userid': 'U11'})
    bundle = {
        'format': 'sportrun-db', 'schema_version': '3',
        'master': {
            'accounts': [{
                'openid': openid, 'userid': 'U11', 'alias': '',
                'active': 0, 'status': 'active', 'extra': '{}',
            }],
            'group_members': [{'group_name': 'dangling-group', 'openid': openid}],
        },
    }
    path = tmp_path / 'dangling-member.json'
    path.write_text(json.dumps(bundle), encoding='utf-8')
    with pytest.raises(ValueError, match='不存在的分组'):
        db.import_data(path)
    assert 'dangling-group' not in {g['name'] for g in db.list_groups()}


def test_import_roundtrip_preserves_artifact_without_owner(env, tmp_path):
    db.add_artifact(tmp_path / 'ownerless.txt', detail_id='d-art', openid='')
    exported = db.export_data('master')
    path = tmp_path / 'export-ownerless.json'
    path.write_text(json.dumps(exported), encoding='utf-8')
    result = db.import_data(path)
    assert result['report']['ok'] is True
    conn = db._read_master()
    try:
        row = conn.execute(
            "SELECT openid FROM artifacts WHERE path=?", (str(tmp_path / 'ownerless.txt'),),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None and row['openid'] == ''


@pytest.mark.parametrize('section,row', [
    ('tombstones', {}),
    ('legacy_orphans', {}),
])
def test_import_rejects_incomplete_tombstone_or_orphan_before_creating_db(
    env, monkeypatch, tmp_path, section, row,
):
    fresh = tmp_path / ('fresh-' + section) / 'master.sqlite3'
    monkeypatch.setattr(db, 'DB_DIR', fresh.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', fresh)
    bundle = {'format': 'sportrun-db', 'schema_version': '3', 'master': {section: [row]}}
    path = tmp_path / ('bad-' + section + '.json')
    path.write_text(json.dumps(bundle), encoding='utf-8')
    with pytest.raises(ValueError):
        db.import_data(path)
    assert not fresh.exists()
