"""Read-only SQLite schema/version preflight helpers."""
import sqlite3
from pathlib import Path

from .connection import connect_readonly


def schema_status(path, expected_version, *, readiness=None, readonly_connect=connect_readonly):
    """Return (new|needs_migration|ready, version), never writes the DB.

    ``readiness(tables, meta)`` may return False to mark a same-version DB as
    needing an explicit migration (for example when a domain flag is absent).
    """
    path = Path(path)
    target = int(expected_version)
    if not path.exists() or path.stat().st_size == 0:
        return 'new', None
    conn = None
    try:
        conn = readonly_connect(path)
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        if not tables:
            return 'new', None
        if 'meta' not in tables:
            raise RuntimeError('数据库缺少 meta 表，无法确定版本，拒绝自动迁移')
        meta = {row[0]: row[1] for row in conn.execute('SELECT key,value FROM meta')}
        if not meta or 'schema_version' not in meta or str(meta['schema_version']).strip() == '':
            raise RuntimeError('数据库 schema_version 缺失，拒绝自动迁移')
        try:
            version = int(meta['schema_version'])
        except Exception as exc:
            raise RuntimeError('数据库 schema_version 非法，拒绝自动迁移') from exc
        if version > target:
            raise RuntimeError('数据库版本 %s 高于当前程序 %s，拒绝打开' % (version, target))
        if version < target:
            return 'needs_migration', version
        if readiness is not None and not readiness(tables, meta):
            return 'needs_migration', version
        return 'ready', version
    except RuntimeError:
        raise
    except sqlite3.DatabaseError as exc:
        raise RuntimeError('数据库无法读取，拒绝打开: %s' % type(exc).__name__) from exc
    finally:
        if conn is not None:
            conn.close()


def schema_ready(conn, expected_version, required_tables):
    """Cheap readiness check without issuing CREATE/ALTER statements."""
    try:
        tables = {
            row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        if not set(required_tables) <= tables:
            return False
        row = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()
        return bool(row and str(row[0]) == str(expected_version))
    except sqlite3.Error:
        return False
