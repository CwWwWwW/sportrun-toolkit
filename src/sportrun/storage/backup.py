"""Atomic, integrity-checked SQLite backup snapshots."""
import os
import sqlite3
import tempfile
from pathlib import Path

from .connection import connect_readonly

_SIDECAR_SUFFIXES = ('-wal', '-shm', '-journal')


def _sidecars(path):
    return [Path(str(path) + suffix) for suffix in _SIDECAR_SUFFIXES]


def _same_file(source, target):
    try:
        if source.exists() and target.exists():
            return os.path.samefile(source, target)
    except OSError:
        pass
    try:
        return source.resolve() == target.resolve()
    except OSError:
        return False


def _remove_temp_files(path):
    for candidate in (path, *_sidecars(path)):
        try:
            candidate.unlink(missing_ok=True)
        except OSError:
            pass


def backup_snapshot(source, target, *, readonly_connect=connect_readonly, integrity_check=True):
    """Copy source to a temp file beside target, verify, then atomically replace.

    Any failure only removes the temp file; an existing target is untouched.
    """
    source = Path(source)
    target = Path(target)
    if _same_file(source, target):
        raise ValueError('备份源与目标必须是不同文件')
    if any(sidecar.exists() for sidecar in _sidecars(target)):
        raise RuntimeError('目标数据库存在 WAL/journal 侧文件，拒绝覆盖')
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix='.backup-', suffix='.sqlite3')
    os.close(fd)
    tmp_path = Path(tmp_name)
    src = None
    dst = None
    try:
        src = readonly_connect(source)
        dst = sqlite3.connect(str(tmp_path))
        src.backup(dst)
        if integrity_check:
            check = dst.execute('PRAGMA integrity_check').fetchone()
            integrity = str(check[0]) if check else ''
            if integrity != 'ok':
                raise RuntimeError('数据库快照完整性检查失败: %s' % integrity)
        dst.close()
        src.close()
        dst = src = None
        if any(sidecar.exists() for sidecar in _sidecars(tmp_path)):
            raise RuntimeError('备份临时快照存在未合并的侧文件，拒绝替换')
        os.replace(tmp_path, target)
        tmp_path = None
    except BaseException:
        if dst is not None:
            try:
                dst.close()
            except Exception:
                pass
        if src is not None:
            try:
                src.close()
            except Exception:
                pass
        if tmp_path is not None:
            _remove_temp_files(tmp_path)
        raise
    return target
