"""Small transaction context manager for explicit SQLite connections."""
from contextlib import contextmanager


@contextmanager
def transaction(conn, *, immediate=True):
    conn.execute('BEGIN IMMEDIATE' if immediate else 'BEGIN')
    try:
        yield conn
    except BaseException:
        try:
            conn.rollback()
        except Exception as rollback_exc:
            raise RuntimeError(
                '事务回滚失败: %s' % type(rollback_exc).__name__
            ) from rollback_exc
        raise
    else:
        try:
            conn.commit()
        except BaseException as commit_exc:
            try:
                conn.rollback()
            except Exception as rollback_exc:
                raise RuntimeError(
                    '事务提交失败且回滚失败: commit=%s rollback=%s'
                    % (type(commit_exc).__name__, type(rollback_exc).__name__)
                ) from commit_exc
            raise
