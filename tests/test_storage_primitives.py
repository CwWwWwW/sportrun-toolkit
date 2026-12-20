import sqlite3
from pathlib import Path
from urllib.parse import quote

import pytest

from sportrun import db, storage
from sportrun.storage import connection as storage_connection


def _make_db(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.execute('CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)')
        conn.execute("INSERT INTO meta VALUES('schema_version','3')")
        conn.execute('CREATE TABLE t(id INTEGER PRIMARY KEY, value TEXT)')
        conn.execute("INSERT INTO t(value) VALUES('one')")
        conn.commit()
    finally:
        conn.close()
    return path


def test_storage_paths_and_readonly_connection_are_explicit(tmp_path):
    paths = storage.StoragePaths.from_master(tmp_path / 'db dir' / 'master.sqlite3')
    assert paths.db_dir == tmp_path / 'db dir'
    assert paths.backup_dir == tmp_path / 'db-backups'
    path = _make_db(tmp_path / 'space # unicode 库 100%.sqlite3')
    before = path.read_bytes()
    conn = storage.connect_readonly(path)
    try:
        assert conn.execute('SELECT value FROM t').fetchone()[0] == 'one'
        with pytest.raises(sqlite3.OperationalError):
            conn.execute("INSERT INTO t(value) VALUES('two')")
    finally:
        conn.close()
    assert path.read_bytes() == before


def test_schema_status_and_ready_use_declared_policy(tmp_path):
    path = _make_db(tmp_path / 'schema.sqlite3')
    assert storage.schema_status(path, '3') == ('ready', 3)
    assert storage.schema_status(
        path, '3', readiness=lambda tables, meta: False,
    ) == ('needs_migration', 3)
    assert storage.schema_status(tmp_path / 'missing.sqlite3', '3') == ('new', None)
    conn = storage.connect_raw(path)
    try:
        assert storage.schema_ready(conn, '3', ('meta', 't')) is True
        assert storage.schema_ready(conn, '3', ('meta', 'missing')) is False
        conn.execute("UPDATE meta SET value='99' WHERE key='schema_version'")
        conn.commit()
        assert storage.schema_ready(conn, '3', ('meta', 't')) is False
    finally:
        conn.close()
    future_before = path.read_bytes()
    with pytest.raises(RuntimeError, match='高于当前程序'):
        storage.schema_status(path, '3')
    assert path.read_bytes() == future_before


def test_readonly_uri_encodes_special_characters_and_unc_without_authority():
    local = 'C:/data dir/db # 库%.sqlite3'
    assert storage_connection._readonly_uri(Path(local)) == (
        'file:' + quote(local, safe='/') + '?mode=ro'
    )
    unc = '//server/share/space # 库%.sqlite3'
    uri = storage_connection._readonly_uri(Path(unc))
    assert uri == 'file://' + quote(unc, safe='/') + '?mode=ro'
    assert uri.startswith('file:////server/share/')


def test_schema_helpers_accept_plain_sqlite_connections_without_row_factory(tmp_path):
    path = _make_db(tmp_path / 'plain-rows.sqlite3')
    conn = sqlite3.connect(str(path))
    try:
        assert storage.schema_ready(conn, '3', ('meta', 't')) is True
        assert storage.schema_ready(conn, '3', ('meta', 'missing')) is False
    finally:
        conn.close()

    def plain_readonly(target):
        return sqlite3.connect(str(target))

    assert storage.schema_status(path, '3', readonly_connect=plain_readonly) == ('ready', 3)


@pytest.mark.parametrize('state', ['needs_migration', 'bogus', ''])
def test_connect_database_rejects_unknown_state_without_creating_files(tmp_path, state):
    target = tmp_path / 'never-created' / 'master.sqlite3'
    with pytest.raises(ValueError, match='state'):
        storage.connect_database(target, state=state)
    assert not target.parent.exists()
    assert not target.exists()


def test_connect_database_new_requires_initializer_before_side_effects(tmp_path):
    target = tmp_path / 'never-created' / 'master.sqlite3'
    with pytest.raises(ValueError, match='initializer'):
        storage.connect_database(target, state='new')
    assert not target.parent.exists()
    assert not target.exists()


def test_connect_database_failed_initializer_closes_connection_and_keeps_new_file(tmp_path):
    target = tmp_path / 'nested' / 'new.sqlite3'
    opened = []

    def initializer(conn):
        opened.append(conn)
        conn.execute('CREATE TABLE t(value TEXT)')
        raise RuntimeError('synthetic initializer failure')

    with pytest.raises(RuntimeError, match='synthetic initializer failure'):
        storage.connect_database(target, state='new', initializer=initializer)

    assert target.exists()
    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute('SELECT 1')
    verify = sqlite3.connect(str(target))
    try:
        assert verify.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall() == []
    finally:
        verify.close()


def test_connect_database_failure_does_not_delete_concurrently_created_files(tmp_path, monkeypatch):
    target = tmp_path / 'raced.sqlite3'
    sidecars = [Path(str(target) + suffix) for suffix in ('-wal', '-shm', '-journal')]
    state = {'rolled_back': False, 'closed': False}

    class RacingConnection:
        def execute(self, sql, *args):
            assert sql == 'BEGIN IMMEDIATE'
            target.write_bytes(b'foreign-database')
            for sidecar in sidecars:
                sidecar.write_bytes(('foreign' + sidecar.name).encode())
            return self

        def rollback(self):
            state['rolled_back'] = True

        def close(self):
            state['closed'] = True

    monkeypatch.setattr(
        storage_connection, 'connect_raw',
        lambda path, timeout=15: RacingConnection(),
    )

    def failing_initializer(_conn):
        raise RuntimeError('synthetic initializer failure')

    with pytest.raises(RuntimeError, match='synthetic initializer failure'):
        storage.connect_database(target, state='new', initializer=failing_initializer)

    assert state == {'rolled_back': True, 'closed': True}
    assert target.read_bytes() == b'foreign-database'
    for sidecar in sidecars:
        assert sidecar.read_bytes() == ('foreign' + sidecar.name).encode()


def test_connect_database_failure_preserves_existing_database(tmp_path):
    target = _make_db(tmp_path / 'existing.sqlite3')
    before = target.read_bytes()

    def failing_initializer(_conn):
        raise RuntimeError('synthetic initializer failure')

    with pytest.raises(RuntimeError, match='synthetic initializer failure'):
        storage.connect_database(target, state='new', initializer=failing_initializer)

    assert target.read_bytes() == before
    conn = sqlite3.connect(str(target))
    try:
        assert conn.execute('SELECT value FROM t').fetchone()[0] == 'one'
    finally:
        conn.close()


def test_transaction_commits_and_rolls_back(tmp_path):
    conn = storage.connect_raw(tmp_path / 'tx.sqlite3')
    try:
        conn.execute('CREATE TABLE t(value TEXT)')
        conn.commit()
        with storage.transaction(conn):
            conn.execute("INSERT INTO t VALUES('ok')")
        assert conn.execute('SELECT COUNT(*) FROM t').fetchone()[0] == 1
        with pytest.raises(RuntimeError):
            with storage.transaction(conn):
                conn.execute("INSERT INTO t VALUES('rollback')")
                raise RuntimeError('synthetic')
        assert conn.execute('SELECT COUNT(*) FROM t').fetchone()[0] == 1
    finally:
        conn.close()


def test_transaction_commit_failure_rolls_back_and_connection_is_reusable(tmp_path):
    class FailCommitOnce(sqlite3.Connection):
        fail_next_commit = False

        def commit(self):
            if self.fail_next_commit:
                self.fail_next_commit = False
                raise sqlite3.OperationalError('synthetic commit failure')
            return super().commit()

    conn = sqlite3.connect(str(tmp_path / 'commit-fail.sqlite3'), factory=FailCommitOnce)
    try:
        conn.execute('CREATE TABLE t(value TEXT)')
        conn.commit()
        conn.fail_next_commit = True
        with pytest.raises(sqlite3.OperationalError, match='synthetic commit'):
            with storage.transaction(conn):
                conn.execute("INSERT INTO t VALUES('rolled-back')")
        assert conn.in_transaction is False
        with storage.transaction(conn):
            conn.execute("INSERT INTO t VALUES('after-rollback')")
        rows = [row[0] for row in conn.execute('SELECT value FROM t ORDER BY value')]
        assert rows == ['after-rollback']
    finally:
        conn.close()


def test_transaction_commit_and_rollback_failure_is_reported_clearly(tmp_path):
    class FailCommitAndRollback(sqlite3.Connection):
        fail_commit = False

        def commit(self):
            if self.fail_commit:
                raise sqlite3.OperationalError('synthetic commit failure')
            return super().commit()

        def rollback(self):
            if self.fail_commit:
                raise sqlite3.OperationalError('synthetic rollback failure')
            return super().rollback()

    conn = sqlite3.connect(str(tmp_path / 'commit-rollback-fail.sqlite3'), factory=FailCommitAndRollback)
    try:
        conn.execute('CREATE TABLE t(value TEXT)')
        conn.commit()
        conn.fail_commit = True
        with pytest.raises(RuntimeError, match='提交失败且回滚失败') as excinfo:
            with storage.transaction(conn):
                conn.execute("INSERT INTO t VALUES('uncommitted')")
        assert 'OperationalError' in str(excinfo.value)
    finally:
        conn.close()


@pytest.mark.parametrize('exc_type', [KeyboardInterrupt, SystemExit])
def test_transaction_rolls_back_base_exceptions(tmp_path, exc_type):
    conn = storage.connect_raw(tmp_path / 'base-exception.sqlite3')
    try:
        conn.execute('CREATE TABLE t(value TEXT)')
        conn.commit()
        with pytest.raises(exc_type):
            with storage.transaction(conn):
                conn.execute("INSERT INTO t VALUES('not-committed')")
                raise exc_type()
        assert conn.in_transaction is False
        assert conn.execute('SELECT COUNT(*) FROM t').fetchone()[0] == 0
    finally:
        conn.close()


def test_backup_snapshot_rejects_same_source_and_target(tmp_path):
    source = _make_db(tmp_path / 'same.sqlite3')
    before = source.read_bytes()
    with pytest.raises(ValueError, match='不同文件'):
        storage.backup_snapshot(source, source)
    assert source.read_bytes() == before
    assert not list(tmp_path.glob('.backup-*'))


@pytest.mark.parametrize('suffix', ['-wal', '-shm', '-journal'])
def test_backup_snapshot_refuses_target_with_existing_sidecar(tmp_path, suffix):
    source = _make_db(tmp_path / 'source.sqlite3')
    target = tmp_path / 'target.sqlite3'
    target.write_bytes(b'original-target')
    sidecar = Path(str(target) + suffix)
    sidecar.write_bytes(b'original-sidecar')

    with pytest.raises(RuntimeError, match='侧文件'):
        storage.backup_snapshot(source, target)

    assert target.read_bytes() == b'original-target'
    assert sidecar.read_bytes() == b'original-sidecar'
    assert not list(tmp_path.glob('.backup-*'))


def test_backup_snapshot_failure_preserves_existing_target(tmp_path, monkeypatch):
    source = _make_db(tmp_path / 'source.sqlite3')
    target = tmp_path / 'backup.sqlite3'
    target.write_bytes(b'original-target')

    def fail_connect(_source):
        raise RuntimeError('synthetic source failure')

    with pytest.raises(RuntimeError, match='synthetic'):
        storage.backup_snapshot(source, target, readonly_connect=fail_connect)
    assert target.read_bytes() == b'original-target'
    assert not list(tmp_path.glob('.backup-*.sqlite3'))

    storage.backup_snapshot(source, target)
    conn = sqlite3.connect(str(target))
    try:
        assert conn.execute('SELECT value FROM t').fetchone()[0] == 'one'
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        conn.close()


def test_db_connect_and_sqlite_snapshot_explicit_paths_do_not_touch_default_master(tmp_path, monkeypatch):
    explicit = tmp_path / 'explicit.sqlite3'
    absent = tmp_path / 'default' / 'master.sqlite3'
    monkeypatch.setattr(db, 'DB_DIR', absent.parent)
    monkeypatch.setattr(db, 'MASTER_PATH', absent)
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'unused-backups')
    conn = db._connect(explicit)
    conn.close()
    assert explicit.exists() and not absent.exists()
    out = tmp_path / 'snapshot.sqlite3'
    result = storage.backup_snapshot(explicit, out)
    assert result == out and out.exists()
    conn = sqlite3.connect(str(out))
    try:
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    finally:
        conn.close()
    assert out.exists() and not absent.exists()
