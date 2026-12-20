"""Generic SQLite storage primitives shared by domain stores.

This package has no knowledge of accounts, devices, network clients, or the
current repository layout. Callers pass explicit paths and schema policy.
"""
from dataclasses import dataclass
from pathlib import Path

from .backup import backup_snapshot
from .connection import connect_database, connect_raw, connect_readonly
from .schema import schema_ready, schema_status
from .transaction import transaction


@dataclass(frozen=True)
class StoragePaths:
    db_dir: Path
    master_path: Path
    backup_dir: Path

    @classmethod
    def from_db_dir(cls, db_dir):
        db_dir = Path(db_dir)
        return cls(db_dir, db_dir / 'master.sqlite3', db_dir.parent / 'db-backups')

    @classmethod
    def from_master(cls, master_path):
        master_path = Path(master_path)
        return cls(master_path.parent, master_path, master_path.parent.parent / 'db-backups')


__all__ = [
    'StoragePaths', 'backup_snapshot', 'connect_database', 'connect_raw',
    'connect_readonly', 'schema_ready', 'schema_status', 'transaction',
]
