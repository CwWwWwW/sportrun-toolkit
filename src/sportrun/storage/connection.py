"""SQLite connection factories with explicit paths."""
import sqlite3
import urllib.parse
from pathlib import Path

from .transaction import transaction


def _readonly_uri(path):
    """Build a SQLite URI for a path, including UNC paths without an authority."""
    posix = path.as_posix()
    quoted = urllib.parse.quote(posix, safe='/')
    if posix.startswith('//'):
        return 'file://' + quoted + '?mode=ro'
    return 'file:' + quoted + '?mode=ro'


def connect_raw(path, timeout=15):
    conn = sqlite3.connect(str(path), timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn


def connect_readonly(path, timeout=5):
    path = Path(path)
    uri = _readonly_uri(path)
    conn = sqlite3.connect(uri, uri=True, timeout=timeout)
    conn.row_factory = sqlite3.Row
    return conn


def connect_database(path, *, state='ready', initializer=None, timeout=15, enable_wal=True):
    """Open a connection and, for a new DB, initialize it in one write tx.

    Preflight/migration policy stays with the caller. On any failure the
    connection is closed and the transaction is rolled back before the
    exception escapes. The database path and its ``-wal``/``-shm``/``-journal``
    sidecars are never unlinked here: another process may have created or
    replaced them concurrently. A failed ``new`` initialization may therefore
    leave an empty or partial database file behind for the caller to inspect.
    """
    if state not in ('new', 'ready'):
        raise ValueError("state 必须是 'ready' 或 'new'")
    if state == 'new' and initializer is None:
        raise ValueError('new database requires an initializer')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect_raw(path, timeout=timeout)
    try:
        if state == 'new':
            with transaction(conn, immediate=True):
                initializer(conn)
        if enable_wal:
            try:
                conn.execute('PRAGMA journal_mode=WAL')
            except sqlite3.Error:
                pass
    except BaseException:
        conn.close()
        raise
    return conn
