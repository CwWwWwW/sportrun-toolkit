#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""canonical 单库账号/分组/反馈存储（SQLite）。

- 唯一活动数据库：data/db/master.sqlite3；没有物理分库。
- openid 是 accounts 主键，userid 是普通字段。
- 逻辑分组/成员、tombstones、server_feedback、历史诊断均在同一库。
- 账号枚举唯一入口 enumerate_accounts(group=None, include_archived=False)。
- schema v3；旧库首次打开前备份并迁移，旧物理分库文件忽略。
"""
import argparse
import json
import os
import time
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from .paths import ROOT
from . import storage

DB_DIR = Path(os.environ.get('SPORTRUN_DB_DIR') or (ROOT / 'data' / 'db'))
MASTER_PATH = DB_DIR / 'master.sqlite3'
BACKUP_DIR = DB_DIR.parent / 'db-backups'
SCHEMA_VERSION = '3'
DEFAULT_GROUP = 'default'
ACCOUNT_FIELDS = ('openid', 'userid', 'school_id', 'alias', 'created_date', 'created_at',
                  'updated_at', 'active', 'status', 'note', 'extra')


def _now():
    return datetime.now().isoformat(timespec='seconds')


def _today():
    return date.today().isoformat()


def _mkdirs():
    DB_DIR.mkdir(parents=True, exist_ok=True)


def _connect(path=None, is_master=True):
    path = Path(path or MASTER_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    state, _version = _schema_status(path)
    if state == 'needs_migration':
        raise RuntimeError('数据库需要迁移，请先显式运行 sportrun db init/check')

    def initialize(conn):
        _init_schema(conn, transactional=False)
        _migrate_schema(conn, transactional=False)

    return storage.connect_database(path, state=state, initializer=initialize)


def _connect_raw(path):
    return storage.connect_raw(path)


def _schema_status(path=None):
    """Read-only preflight: return (new|needs_migration|ready, version)."""
    p = Path(path or MASTER_PATH)
    return storage.schema_status(
        p, SCHEMA_VERSION,
        readiness=lambda tables, meta: 'subdbs' not in tables and str(meta.get('groups_migrated') or '') == '1',
        readonly_connect=_ro_connect,
    )


def _schema_ready(conn):
    """Cheap readiness check: avoid CREATE/ALTER on every normal connection."""
    return storage.schema_ready(
        conn, SCHEMA_VERSION, ('meta', 'accounts', 'account_groups', 'group_members')
    )


def _ro_connect(path=None):
    return storage.connect_readonly(Path(path or MASTER_PATH))


def _init_schema(conn, *, transactional=True):
    # Reject a newer schema before any CREATE/ALTER can touch the file.
    try:
        existing = conn.execute(
            "SELECT value FROM meta WHERE key='schema_version'"
        ).fetchone()
    except sqlite3.OperationalError as exc:
        if 'no such table' not in str(exc).lower():
            raise
        existing = None
    if existing is not None:
        try:
            found = int(existing['value'])
        except Exception as exc:
            raise RuntimeError('数据库 schema_version 非法') from exc
        if found > int(SCHEMA_VERSION):
            raise RuntimeError('数据库版本 %s 高于当前程序 %s，拒绝打开' % (found, SCHEMA_VERSION))
    script = """
    CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS accounts (
        openid TEXT PRIMARY KEY NOT NULL,
        userid TEXT NOT NULL DEFAULT '',
        school_id TEXT NOT NULL DEFAULT '',
        alias TEXT NOT NULL DEFAULT '',
        created_date TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','archived')),
        note TEXT NOT NULL DEFAULT '',
        extra TEXT NOT NULL DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS status (
        openid TEXT NOT NULL,
        key TEXT NOT NULL,
        value TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (openid, key)
    );
    CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        openid TEXT NOT NULL,
        kind TEXT NOT NULL,
        date TEXT NOT NULL,
        detail_id TEXT NOT NULL DEFAULT '',
        mileage REAL NOT NULL DEFAULT 0,
        ts REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ok',
        attribution TEXT NOT NULL DEFAULT 'direct',
        artifact_path TEXT NOT NULL DEFAULT '',
        extra TEXT NOT NULL DEFAULT '{}',
        UNIQUE (openid, kind, date, detail_id)
    );
    CREATE TABLE IF NOT EXISTS account_daily (
        openid TEXT NOT NULL,
        date TEXT NOT NULL,
        kind TEXT NOT NULL,
        detail_id TEXT NOT NULL DEFAULT '',
        mileage REAL NOT NULL DEFAULT 0,
        ts REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ok',
        verified_via TEXT NOT NULL DEFAULT 'local',
        error_code TEXT NOT NULL DEFAULT '',
        error_msg TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (openid, date, kind)
    );
    CREATE TABLE IF NOT EXISTS artifacts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path TEXT NOT NULL UNIQUE,
        sha256 TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL DEFAULT 'run',
        detail_id TEXT NOT NULL DEFAULT '',
        openid TEXT NOT NULL DEFAULT '',
        attribution TEXT NOT NULL DEFAULT 'unknown',
        created_at TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS legacy_orphans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_path TEXT NOT NULL,
        detail_id TEXT NOT NULL DEFAULT '',
        run_date TEXT NOT NULL DEFAULT '',
        reason TEXT NOT NULL DEFAULT '',
        payload TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS server_feedback (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        openid TEXT NOT NULL,
        task TEXT NOT NULL,
        retcode TEXT NOT NULL DEFAULT '',
        retmsg TEXT NOT NULL DEFAULT '',
        detail_id TEXT NOT NULL DEFAULT '',
        attempt_ts REAL NOT NULL DEFAULT 0,
        raw TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS account_groups (
        name TEXT PRIMARY KEY,
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        is_default INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS group_members (
        group_name TEXT NOT NULL,
        openid TEXT NOT NULL,
        added_at TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (group_name, openid)
    );
    CREATE TABLE IF NOT EXISTS tombstones (
        openid TEXT PRIMARY KEY,
        deleted_at TEXT NOT NULL DEFAULT '',
        reason TEXT NOT NULL DEFAULT ''
    );
    CREATE INDEX IF NOT EXISTS idx_group_members_openid ON group_members(openid);
    CREATE INDEX IF NOT EXISTS idx_server_feedback_openid ON server_feedback(openid);
    """
    def apply():
        for statement in script.split(';'):
            if statement.strip():
                conn.execute(statement)
        columns = {r[1] for r in conn.execute('PRAGMA table_info(accounts)')}
        if 'status' not in columns:
            conn.execute("ALTER TABLE accounts ADD COLUMN status TEXT NOT NULL DEFAULT 'active'")

    if transactional:
        with storage.transaction(conn, immediate=True):
            apply()
    else:
        apply()


def _needs_migration():
    if not MASTER_PATH.exists():
        return False
    state, _version = _schema_status(MASTER_PATH)
    return state == 'needs_migration'


def _backup_before_migration():
    from datetime import datetime as _dt
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = _dt.now().strftime('%Y%m%d-%H%M%S-%f')
    backup_path = BACKUP_DIR / ('pre-single-db-v3-%s.sqlite3' % stamp)
    try:
        storage.backup_snapshot(
            MASTER_PATH, backup_path, readonly_connect=_ro_connect, integrity_check=True,
        )
    except Exception as e:
        raise RuntimeError('单库迁移前备份失败，拒绝修改数据库: %s' % type(e).__name__) from e
    return backup_path


def ensure_master():
    _mkdirs()
    existed = MASTER_PATH.exists()
    state, _version = _schema_status(MASTER_PATH) if existed else ('new', None)
    needs_migration = state == 'needs_migration'
    if needs_migration:
        _backup_before_migration()
    conn = _connect_raw(MASTER_PATH)
    try:
        if state != 'ready':
            with storage.transaction(conn, immediate=True):
                _init_schema(conn, transactional=False)
                _migrate_schema(conn, transactional=False)
        try:
            conn.execute('PRAGMA journal_mode=WAL')
        except sqlite3.Error:
            pass
    finally:
        conn.close()
    return MASTER_PATH


def _migrate_schema(conn, *, transactional=True):
    now = _now()
    if transactional:
        with storage.transaction(conn, immediate=True):
            _migrate_schema_inner(conn, now)
    else:
        _migrate_schema_inner(conn, now)


def _migrate_schema_inner(conn, now):
    conn.execute("INSERT OR IGNORE INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,1)",
                 (DEFAULT_GROUP, '默认分组', now, now))
    migrated = conn.execute("SELECT value FROM meta WHERE key='groups_migrated'").fetchone()
    if not (migrated and str(migrated['value']) == '1'):
        accounts = conn.execute('SELECT openid FROM accounts').fetchall()
        for a in accounts:
            conn.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                         (DEFAULT_GROUP, a['openid'], now, 'migration'))
    try:
        conn.execute('DROP TABLE IF EXISTS subdbs')
    except sqlite3.Error as exc:
        raise RuntimeError('迁移失败：无法删除旧 subdbs 表') from exc
    cols = {r[1] for r in conn.execute('PRAGMA table_info(accounts)')}
    if 'enabled' in cols:
        conn.execute("UPDATE accounts SET status='archived' WHERE enabled=0 AND (status IS NULL OR status='active')")
        conn.execute('ALTER TABLE accounts DROP COLUMN enabled')
    if 'subdb' in cols:
        conn.execute('ALTER TABLE accounts DROP COLUMN subdb')
    if 'status' in cols:
        conn.execute("UPDATE accounts SET status='active' WHERE status IS NULL OR status=''")
    actives = conn.execute('SELECT openid FROM accounts WHERE active=1 ORDER BY updated_at DESC, openid').fetchall()
    if actives:
        conn.execute('UPDATE accounts SET active=0')
        conn.execute('UPDATE accounts SET active=1 WHERE openid=?', (actives[0]['openid'],))
    conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS ux_accounts_active ON accounts(active) WHERE active=1')
    conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('groups_migrated','1')")
    conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)", (SCHEMA_VERSION,))


def _master():
    ensure_master()
    return _connect(MASTER_PATH)


def _read_master():
    """Open canonical DB read-only; never migrate or create tables."""
    if not MASTER_PATH.exists():
        raise RuntimeError('数据库尚未创建')
    conn = _ro_connect(MASTER_PATH)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        if not row or str(row['value']) != SCHEMA_VERSION:
            raise RuntimeError('数据库需要迁移，请先显式运行 db init/check 或迁移命令')
        return conn
    except Exception:
        conn.close()
        raise


def _account_row(conn, openid):
    row = conn.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
    return dict(row) if row else None


def _upsert_account(conn, data, commit=True):
    now = _now()
    openid = data['openid']
    if int(data.get('active') or 0) == 1:
        conn.execute('UPDATE accounts SET active=0 WHERE openid<>?', (openid,))
    existing = conn.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
    if existing:
        fields, vals = [], []
        for key in ('userid', 'school_id', 'alias', 'note', 'active', 'status', 'extra', 'created_date'):
            if key in data and data[key] is not None:
                fields.append('%s=?' % key)
                vals.append(data[key])
        fields.append('updated_at=?'); vals.append(now); vals.append(openid)
        conn.execute('UPDATE accounts SET %s WHERE openid=?' % ','.join(fields), vals)
    else:
        conn.execute("INSERT INTO accounts(openid,userid,school_id,alias,created_date,created_at,updated_at,active,status,note,extra) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (openid, data.get('userid', ''), data.get('school_id', ''), data.get('alias', ''),
                      data.get('created_date') or _today(), data.get('created_at') or now, now,
                      int(data.get('active') or 0), data.get('status') or 'active',
                      data.get('note', ''),
                      data.get('extra') if isinstance(data.get('extra'), str)
                      else json.dumps(data.get('extra') or {}, ensure_ascii=False)))
    if commit:
        conn.commit()
    return _account_row(conn, openid)

def _tombstoned(openid):
    m = _master()
    try:
        return bool(m.execute('SELECT 1 FROM tombstones WHERE openid=?', (openid,)).fetchone())
    finally:
        m.close()


def _clear_tombstone(openid):
    m = _master()
    try:
        m.execute('DELETE FROM tombstones WHERE openid=?', (openid,))
        m.commit()
    finally:
        m.close()


def _ensure_account_physical(openid, userid='', school_id='', alias='', note='', active=None,
                            source='auto', resurrect=False):
    """单库物理落库：openid 为唯一主键，不再创建任何分库文件。"""
    if not openid:
        raise ValueError('openid 不能为空')
    if not _valid_openid(openid):
        raise ValueError('openid 无效（需 8-128 位字母/数字/下划线/连字符）: %s' % openid)
    if userid and '*' in str(userid):
        raise ValueError('userid 是打码值，拒绝写入数据库: %s' % userid)
    if _tombstoned(openid):
        if not resurrect:
            return {'created': False, 'skipped': True, 'tombstoned': True, 'openid': openid}
        _clear_tombstone(openid)
    m = _master()
    try:
        existing = m.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
        if existing:
            fill = {}
            for value, column in ((userid, 'userid'), (school_id, 'school_id'),
                                  (alias, 'alias'), (note, 'note')):
                if value and not str(existing[column] or ''):
                    fill[column] = value
            if active is not None and not active:
                fill['active'] = 0
            if fill:
                _apply_account_fields(m, openid, fill)
            if active:
                set_active(openid)
            return {'created': False, 'openid': openid}
        data = {'openid': openid, 'userid': userid, 'school_id': school_id, 'alias': alias,
                'created_date': _today(), 'active': int(active or 0),
                'status': 'active', 'note': note,
                'created_at': _now(), 'extra': {'source': source}}
        _upsert_account(m, data)
        if active:
            m.execute('UPDATE accounts SET active=0')
            m.execute('UPDATE accounts SET active=1 WHERE openid=?', (openid,))
            m.commit()
    finally:
        m.close()
    if active:
        try:
            set_active(openid)
        except Exception:
            pass
    return {'created': True, 'openid': openid}

def ensure_account(openid, userid='', school_id='', alias='', note='', active=None, source='auto',
                   resurrect=False):
    """兼容入口：单库落库后新账号自动加入 default 分组。"""
    info = _ensure_account_physical(openid, userid, school_id, alias, note, active,
                                    source=source, resurrect=resurrect)
    if info.get('created'):
        _ensure_default_membership(openid, source='ensure-account')
    return info

def _apply_account_fields(m, openid, fields):
    allowed = {'userid', 'school_id', 'alias', 'note', 'active', 'status', 'created_date', 'extra'}
    cols, vals = [], []
    for key, value in fields.items():
        if key not in allowed:
            raise ValueError('不支持的字段: %s' % key)
        if key == 'extra' and not isinstance(value, str):
            value = json.dumps(value, ensure_ascii=False)
        cols.append('%s=?' % key); vals.append(value)
    if not cols:
        return _account_row(m, openid)
    cols.append('updated_at=?'); vals.append(_now()); vals.append(openid)
    m.execute('UPDATE accounts SET %s WHERE openid=?' % ','.join(cols), vals)
    m.commit()
    return _account_row(m, openid)


def set_account(openid, fields):
    """修改 canonical 账号字段/状态；fields 支持 status.xxx。"""
    resolved = resolve_account(openid)
    openid = resolved['openid']
    for key in ('alias', 'userid'):
        if key in fields:
            _check_identity_field_unique(openid, key, fields[key])
    m = _master()
    try:
        changed = []
        account_fields = {}
        for key, value in fields.items():
            if key.startswith('status.'):
                sk = key[len('status.'):]
                m.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                          (openid, sk, str(value), _now()))
                changed.append(key)
            else:
                if key not in ('userid', 'school_id', 'alias', 'note', 'active', 'status',
                               'created_date', 'extra'):
                    raise ValueError('不支持的字段: %s' % key)
                account_fields[key] = value
        if account_fields.get('active'):
            m.execute('UPDATE accounts SET active=0')
        updated = _apply_account_fields(m, openid, account_fields) if account_fields else _account_row(m, openid)
        if not account_fields:
            m.commit()
        return {'openid': openid, 'account': updated, 'changed': changed + list(account_fields)}
    finally:
        m.close()


def update_account_extra(openid, mutate):
    """Atomically read-modify-write accounts.extra under BEGIN IMMEDIATE.

    ``mutate(extra_dict)`` runs inside the write transaction and must return a
    JSON-object mapping. It must not call other db helpers that open connections.
    """
    resolved = resolve_account(openid)
    openid = resolved['openid']
    m = _master()
    try:
        m.execute('BEGIN IMMEDIATE')
        row = m.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
        if row is None:
            raise ValueError('账号不存在: %s' % openid)
        raw = row['extra']
        if isinstance(raw, dict):
            extra = dict(raw)
        elif not raw:
            extra = {}
        else:
            try:
                extra = json.loads(raw)
            except Exception as exc:
                raise ValueError('accounts.extra 不是合法 JSON，拒绝覆盖设备状态') from exc
            if not isinstance(extra, dict):
                raise ValueError('accounts.extra 必须是 JSON 对象，拒绝覆盖设备状态')
            extra = dict(extra)
        updated = mutate(dict(extra))
        if not isinstance(updated, dict):
            raise ValueError('accounts.extra 更新器必须返回对象')
        m.execute(
            'UPDATE accounts SET extra=?, updated_at=? WHERE openid=?',
            (json.dumps(updated, ensure_ascii=False), _now(), openid),
        )
        m.commit()
        return _account_row(m, openid)
    except Exception:
        m.rollback()
        raise
    finally:
        m.close()


def set_status(openid, key, value):
    openid = resolve_account(openid)['openid']
    m = _master()
    try:
        m.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                  (openid, key, str(value), _now()))
        m.commit()
        return {'openid': openid, 'key': key, 'value': value}
    finally:
        m.close()

def add_run(openid, kind, run_date=None, detail_id='', mileage=0.0, ts=0.0, extra=None):
    info = ensure_account(openid, resurrect=False)
    if info.get('skipped'):
        return {}
    openid = info['openid']
    m = _master()
    try:
        extra_json = extra if isinstance(extra, str) else json.dumps(extra or {}, ensure_ascii=False)
        m.execute('INSERT OR REPLACE INTO runs(openid,kind,date,detail_id,mileage,ts,status,attribution,'
                  'artifact_path,extra) VALUES(?,?,?,?,?,?,?,?,?,?)',
                  (openid, kind, run_date or _today(), detail_id, float(mileage or 0), float(ts or 0),
                   'ok', 'direct', '', extra_json))
        m.commit()
        return {'openid': openid, 'kind': kind, 'date': run_date or _today(), 'detail_id': detail_id}
    finally:
        m.close()

def set_daily(openid, date_str, kind, detail_id='', mileage=0.0, ts=0.0, status='ok',
              verified_via='local', error_code='', error_msg=''):
    info = ensure_account(openid, resurrect=False)
    if info.get('skipped'):
        return {}
    openid = info['openid']
    m = _master()
    try:
        m.execute('INSERT OR REPLACE INTO account_daily(openid,date,kind,detail_id,mileage,ts,status,'
                  'verified_via,error_code,error_msg,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (openid, date_str, kind, detail_id, float(mileage or 0), float(ts or 0),
                   status, verified_via, error_code, error_msg, _now()))
        m.commit()
        return {'openid': openid, 'date': date_str, 'kind': kind, 'detail_id': detail_id, 'status': status}
    finally:
        m.close()

def today_done(openid, date_str=None):
    """仅诊断/展示历史，不得作为执行判定依据。"""
    date_str = date_str or _today()
    try:
        openid = resolve_account(openid)['openid']
    except ValueError:
        return {}
    m = _read_master()
    try:
        rows = m.execute('SELECT kind,detail_id,status FROM account_daily WHERE openid=? AND date=?',
                         (openid, date_str)).fetchall()
        return {r['kind']: {'detailId': r['detail_id'], 'status': r['status']} for r in rows}
    finally:
        m.close()

def add_artifact(path, detail_id='', openid='', attribution='unknown', kind='run'):
    openid = resolve_account(openid)['openid'] if openid else ''
    m = _master()
    try:
        m.execute('INSERT OR REPLACE INTO artifacts(path,sha256,kind,detail_id,openid,attribution,created_at) '
                  'VALUES(?,?,?,?,?,?,?)',
                  (str(path), '', kind, detail_id, openid, attribution, _now()))
        m.commit()
        return {'path': str(path), 'openid': openid}
    finally:
        m.close()

def clear_active():
    m = _master()
    try:
        m.execute('UPDATE accounts SET active=0')
        m.commit()
        return {'active': ''}
    finally:
        m.close()


def set_active(openid):
    row = resolve_account(openid)
    if str(row.get('status') or 'active') != 'active':
        raise ValueError('账号已归档/非 active，不能设为当前账号: %s' % row['openid'])
    openid = row['openid']
    m = _master()
    try:
        m.execute('UPDATE accounts SET active=0')
        m.execute('UPDATE accounts SET active=1, updated_at=? WHERE openid=?', (_now(), openid))
        m.commit()
    finally:
        m.close()
    return {'active': openid}

def switch_account(account, cfg_path=None, accounts_path=None):
    """切换当前账号：严格读取/校验 -> 原子写 config + mirror -> DB active。

    设备配置属于全局配置，切换账号不修改 brand/model/ua；账号身份字段
    (openid/userid/schoolId) 整体替换，目标没有 school_id 时显式清空，绝不保留
    上一个账号的值。任何一步失败都回滚已写文件与 DB active。
    """
    from . import config as config_mod
    from . import device as device_mod
    row = show_account(account)['account']
    openid = row['openid']
    if str(row.get('status') or 'active') != 'active':
        raise ValueError('账号已归档/非 active，拒绝切换: %s' % openid)
    userid = str(row.get('userid') or '')
    if not userid or '*' in userid or '...' in userid:
        raise ValueError('目标账号缺少有效 userid，拒绝切换: %s' % openid)
    cfg_path = Path(cfg_path) if cfg_path else (ROOT / 'config/sportrun.json')
    apt = Path(accounts_path) if accounts_path else (ROOT / 'config/accounts.json')
    raw_cfg = None
    raw_mirror = None
    try:
        if cfg_path.exists():
            raw_cfg = cfg_path.read_text(encoding='utf-8')
            current_cfg = config_mod.read_json_file(cfg_path)
        else:
            current_cfg = {}
        # 设备配置校验必须在任何写入之前；新录入但未解析的账号允许先切换，
        # 由业务命令守卫强制进入 device resolve。
        effective = config_mod.load_strict(cfg_path)
        setup_required = device_mod.is_device_setup_required(row)
        if not setup_required:
            device_mod.resolve_profile(effective, row)
        new_cfg = dict(current_cfg)
        new_cfg['openid'] = openid
        new_cfg['userid'] = userid
        new_cfg['schoolId'] = str(row.get('school_id') or '')
        if apt.exists():
            raw_mirror = apt.read_text(encoding='utf-8')
            mirror = json.loads(raw_mirror)
            if not isinstance(mirror, dict):
                raise ValueError('accounts.json 结构非法，拒绝切换')
            mirror_active = ''
            for name, acc in (mirror.get('accounts') or {}).items():
                if not isinstance(acc, dict):
                    continue
                if acc.get('openid') == openid:
                    acc['userid'] = userid
                    acc['schoolId'] = new_cfg['schoolId']
                    if not mirror_active:
                        mirror_active = name
            if mirror_active:
                mirror['active'] = mirror_active
            else:
                mirror['active'] = ''
        else:
            mirror = None
        previous = None
        m = _master()
        try:
            prev = m.execute('SELECT openid FROM accounts WHERE active=1 LIMIT 1').fetchone()
            previous = prev['openid'] if prev else ''
        finally:
            m.close()
        try:
            config_mod.save_atomic(new_cfg, cfg_path)
            if mirror is not None:
                config_mod.save_atomic(mirror, apt)
            set_active(openid)
            import sys as _sys
            runner_mod = _sys.modules.get('sportrun.runner')
            # For setup_required accounts the next business command must be
            # blocked before a runtime snapshot exists. The old account's
            # snapshot must not be published as if it belonged to this one.
            if runner_mod is not None and not setup_required:
                runner_mod.reload_config(path=cfg_path, require_identity=False)
        except Exception:
            # 回滚文件与 DB active
            try:
                if raw_cfg is not None:
                    config_mod.save_atomic(json.loads(raw_cfg), cfg_path)
                elif cfg_path.exists():
                    cfg_path.unlink()
            except Exception:
                pass
            try:
                if raw_mirror is not None:
                    config_mod.save_atomic(json.loads(raw_mirror), apt)
            except Exception:
                pass
            try:
                mm = _master()
                try:
                    mm.execute('UPDATE accounts SET active=0')
                    if previous:
                        mm.execute('UPDATE accounts SET active=1 WHERE openid=?', (previous,))
                    mm.commit()
                finally:
                    mm.close()
            except Exception:
                pass
            raise
    except Exception:
        raise
    try:
        from . import privacy
        privacy.harden_config(cfg_path)
    except Exception:
        pass
    return row


def _validate_group_name(name):
    text = str(name or '').strip()
    if not text or len(text) > 64:
        raise ValueError('分组名不能为空且不能超过 64 字符')
    if text in ('.', '..') or any(ch in text for ch in '/\\\\:*?"<>|'):
        raise ValueError('分组名包含非法字符: %s' % text)
    if any(ord(ch) < 32 for ch in text):
        raise ValueError('分组名包含控制字符')
    return text


def _group_row(name):
    m = _read_master()
    try:
        row = m.execute('SELECT name,note,created_at,updated_at,is_default FROM account_groups WHERE name=?',
                        (name,)).fetchone()
        return dict(row) if row else None
    finally:
        m.close()


def list_groups():
    m = _read_master()
    try:
        rows = [dict(r) for r in m.execute(
            'SELECT g.name,g.note,g.created_at,g.updated_at,g.is_default,'
            '(SELECT COUNT(*) FROM group_members m WHERE m.group_name=g.name) AS members '
            'FROM account_groups g ORDER BY g.is_default DESC,g.name')]
        return rows
    finally:
        m.close()


def get_group(name):
    row = _group_row(_validate_group_name(name))
    if not row:
        raise ValueError('分组不存在: %s' % name)
    return row


def create_group(name, note=''):
    name = _validate_group_name(name)
    now = _now()
    m = _master()
    try:
        if m.execute('SELECT 1 FROM account_groups WHERE name=?', (name,)).fetchone():
            raise ValueError('分组已存在: %s' % name)
        m.execute('INSERT INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,0)',
                  (name, note or '', now, now))
        m.commit()
        return {'name': name, 'note': note or '', 'created_at': now, 'members': 0}
    finally:
        m.close()


def delete_group(name):
    name = _validate_group_name(name)
    if name == DEFAULT_GROUP:
        raise ValueError('不能删除默认分组: %s' % name)
    m = _master()
    try:
        row = m.execute('SELECT name FROM account_groups WHERE name=?', (name,)).fetchone()
        if not row:
            raise ValueError('分组不存在: %s' % name)
        members = m.execute('SELECT COUNT(*) c FROM group_members WHERE group_name=?', (name,)).fetchone()['c']
        m.execute('DELETE FROM group_members WHERE group_name=?', (name,))
        m.execute('DELETE FROM account_groups WHERE name=?', (name,))
        m.commit()
        return {'deleted_group': name, 'members_removed': members}
    finally:
        m.close()


def add_account_to_group(account, group, source='cli'):
    group = _validate_group_name(group)
    m = _master()
    try:
        if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (group,)).fetchone():
            raise ValueError('分组不存在: %s' % group)
        openid = _resolve_openid(m, account)
        if not openid:
            raise ValueError('账号不存在: %s' % account)
        exists = m.execute('SELECT 1 FROM group_members WHERE group_name=? AND openid=?',
                           (group, openid)).fetchone()
        if exists:
            return {'openid': openid, 'group': group, 'added': False, 'already_member': True}
        m.execute('INSERT INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                  (group, openid, _now(), source or 'cli'))
        m.commit()
        return {'openid': openid, 'group': group, 'added': True, 'already_member': False}
    finally:
        m.close()


def remove_account_from_group(account, group):
    group = _validate_group_name(group)
    m = _master()
    try:
        openid = _resolve_openid(m, account)
        if not openid:
            raise ValueError('账号不存在: %s' % account)
        cur = m.execute('DELETE FROM group_members WHERE group_name=? AND openid=?', (group, openid))
        m.commit()
        if not cur.rowcount:
            raise ValueError('账号不在该分组: %s / %s' % (account, group))
        return {'openid': openid, 'group': group, 'removed': True}
    finally:
        m.close()


def move_account(account, source_group, dest_group):
    source_group = _validate_group_name(source_group)
    dest_group = _validate_group_name(dest_group)
    if source_group == dest_group:
        raise ValueError('源分组和目标分组相同')
    m = _master()
    try:
        openid = _resolve_openid(m, account)
        if not openid:
            raise ValueError('账号不存在: %s' % account)
        for g in (source_group, dest_group):
            if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (g,)).fetchone():
                raise ValueError('分组不存在: %s' % g)
        if not m.execute('SELECT 1 FROM group_members WHERE group_name=? AND openid=?',
                         (source_group, openid)).fetchone():
            raise ValueError('账号不在源分组: %s' % source_group)
        m.execute('BEGIN IMMEDIATE')
        try:
            m.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                      (dest_group, openid, _now(), 'move'))
            m.execute('DELETE FROM group_members WHERE group_name=? AND openid=?', (source_group, openid))
            m.commit()
        except Exception:
            m.rollback()
            raise
        return {'openid': openid, 'from': source_group, 'to': dest_group, 'moved': True}
    finally:
        m.close()


def archive_account(account, archived=True):
    row = resolve_account(account)
    m = _master()
    try:
        m.execute('UPDATE accounts SET status=?, updated_at=? WHERE openid=?',
                  ('archived' if archived else 'active', _now(), row['openid']))
        if archived:
            m.execute('UPDATE accounts SET active=0 WHERE openid=?', (row['openid'],))
        m.commit()
        return {'openid': row['openid'], 'status': 'archived' if archived else 'active'}
    finally:
        m.close()


def group_memberships(account):
    m = _read_master()
    try:
        openid = _resolve_openid(m, account)
        if not openid:
            return []
        return [dict(r) for r in m.execute(
            'SELECT group_name,added_at,source FROM group_members WHERE openid=? ORDER BY added_at,group_name',
            (openid,))]
    finally:
        m.close()


def import_accounts_to_group(source, dest_group):
    dest_group = _validate_group_name(dest_group)
    source = (source or 'master').strip()
    m = _master()
    try:
        if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (dest_group,)).fetchone():
            raise ValueError('目标分组不存在: %s' % dest_group)
        if source in ('master', 'all', '全部', ''):
            openids = [r['openid'] for r in enumerate_accounts()]
            src_label = 'all'
        else:
            source = _validate_group_name(source)
            if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (source,)).fetchone():
                raise ValueError('源分组不存在: %s' % source)
            openids = [r['openid'] for r in enumerate_accounts(source)]
            src_label = source
        added = 0
        existed = 0
        m.execute('BEGIN IMMEDIATE')
        try:
            for openid in openids:
                cur = m.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) '
                                'VALUES(?,?,?,?)', (dest_group, openid, _now(), 'import:' + src_label))
                if cur.rowcount:
                    added += 1
                else:
                    existed += 1
            m.commit()
        except Exception:
            m.rollback()
            raise
        return {'source': src_label, 'group': dest_group, 'candidates': len(openids),
                'added': added, 'already_member': existed, 'openids': openids}
    finally:
        m.close()


def reconcile_groups():
    """分组一致性对账：只报告/修复确定性缺失，不删除账号，不复活账号。"""
    m = _master()
    try:
        now = _now()
        m.execute('INSERT OR IGNORE INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,1)',
                  (DEFAULT_GROUP, '默认分组', now, now))
        bad_group = [dict(r) for r in m.execute(
            'SELECT DISTINCT gm.group_name FROM group_members gm LEFT JOIN account_groups g '
            'ON g.name=gm.group_name WHERE g.name IS NULL')]
        bad_account = [dict(r) for r in m.execute(
            'SELECT DISTINCT gm.openid FROM group_members gm LEFT JOIN accounts a ON a.openid=gm.openid '
            'WHERE a.openid IS NULL')]
        orphan_accounts = [dict(r) for r in m.execute(
            'SELECT a.openid FROM accounts a WHERE NOT EXISTS '
            '(SELECT 1 FROM group_members gm WHERE gm.openid=a.openid)')]
        # 确定性修复：删除成员关系里指向不存在分组的悬空行（保留账号本身）
        for row in bad_group:
            if row['group_name']:
                m.execute('DELETE FROM group_members WHERE group_name=?', (row['group_name'],))
        m.commit()
        return {'ok': not bad_group and not bad_account, 'default_group': DEFAULT_GROUP,
                'bad_groups': bad_group, 'dangling_members': bad_account,
                'accounts_without_group': orphan_accounts}
    finally:
        m.close()


def record_server_feedback(openid, task, retcode, retmsg='', detail_id='', raw=None, attempt_ts=None):
    if not openid or '*' in str(openid):
        raise ValueError('拒绝为无效 openid 记录服务端反馈')
    m = _master()
    try:
        payload = raw if isinstance(raw, str) else json.dumps(raw or {}, ensure_ascii=False)
        m.execute('INSERT INTO server_feedback(openid,task,retcode,retmsg,detail_id,attempt_ts,raw) '
                  'VALUES(?,?,?,?,?,?,?)',
                  (openid, task, str(retcode or ''), str(retmsg or ''), detail_id or '',
                   float(attempt_ts if attempt_ts is not None else time.time()), payload))
        m.commit()
        return {'ok': True}
    finally:
        m.close()


def list_server_feedback(openid=None, limit=100):
    m = _read_master()
    try:
        if openid:
            rows = m.execute('SELECT * FROM server_feedback WHERE openid=? ORDER BY id DESC LIMIT ?',
                             (openid, int(limit))).fetchall()
        else:
            rows = m.execute('SELECT * FROM server_feedback ORDER BY id DESC LIMIT ?', (int(limit),)).fetchall()
        return [dict(r) for r in rows]
    finally:
        m.close()


def get_account(openid):
    if not MASTER_PATH.exists():
        return None
    m = _read_master()
    try:
        row = m.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
        return dict(row) if row else None
    finally:
        m.close()


def _resolve_openid(m, account):
    account = str(account or '').strip()
    if not account:
        return ''
    if m.execute('SELECT 1 FROM accounts WHERE openid=?', (account,)).fetchone():
        return account
    row = m.execute('SELECT openid FROM accounts WHERE alias=? OR userid=? ORDER BY openid LIMIT 1',
                    (account, account)).fetchone()
    return row['openid'] if row else ''


def enumerate_accounts(group=None, include_archived=False):
    """唯一 canonical 账号枚举入口：只读、单库、openid 排序、排除 archived/tombstone/非法 openid。"""
    if not MASTER_PATH.exists():
        return []
    m = _read_master()
    try:
        status_sql = '' if include_archived else " AND a.status='active'"
        not_tombstone = ' AND NOT EXISTS (SELECT 1 FROM tombstones t WHERE t.openid=a.openid)'
        if group:
            group = _validate_group_name(group)
            if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (group,)).fetchone():
                raise ValueError('分组不存在: %s' % group)
            rows = [dict(r) for r in m.execute(
                'SELECT a.* FROM accounts a JOIN group_members gm ON gm.openid=a.openid '
                'WHERE gm.group_name=?' + status_sql + not_tombstone + ' ORDER BY a.openid', (group,))]
        else:
            rows = [dict(r) for r in m.execute(
                'SELECT a.* FROM accounts a WHERE a.openid IS NOT NULL' + status_sql + not_tombstone + ' ORDER BY a.openid')]
        out = []
        for row in rows:
            openid = str(row.get('openid') or '')
            if _valid_openid(openid):
                out.append(row)
        return out
    finally:
        m.close()


def register_account(account_data, group=None, source='auto', resurrect=False, create_group_if_missing=False):
    """单事务 canonical 注册：账号 upsert + 分组 membership 同提交，避免半注册。"""
    data = dict(account_data or {})
    openid = str(data.get('openid') or '').strip()
    if not openid:
        raise ValueError('openid 不能为空')
    if not _valid_openid(openid):
        raise ValueError('openid 无效: %s' % openid)
    userid = str(data.get('userid') or '').strip()
    if userid and '*' in userid:
        raise ValueError('userid 是打码/占位值')
    alias_in = str(data.get('alias') or '').strip()
    group = _validate_group_name(group) if group else DEFAULT_GROUP
    m = _master()
    try:
        if m.execute('SELECT 1 FROM tombstones WHERE openid=?', (openid,)).fetchone():
            if not resurrect:
                return {'ok': False, 'registered': False, 'tombstoned': True,
                        'openid': openid, 'group': group, 'conflict': 'tombstoned'}
            m.execute('DELETE FROM tombstones WHERE openid=?', (openid,))
        archived = m.execute("SELECT status FROM accounts WHERE openid=?", (openid,)).fetchone()
        if archived and str(archived['status'] or 'active') != 'active':
            return {'ok': False, 'registered': False, 'openid': openid, 'group': group,
                    'conflict': 'archived', 'error': '账号已归档，请先恢复后再注册'}
        if not m.execute('SELECT 1 FROM account_groups WHERE name=?', (group,)).fetchone():
            if create_group_if_missing:
                m.execute('INSERT INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,0)',
                          (group, '账号发现自动创建', _now(), _now()))
            else:
                raise ValueError('分组不存在: %s' % group)
        if alias_in and m.execute('SELECT openid FROM accounts WHERE alias=? AND openid<>?',
                                  (alias_in, openid)).fetchone():
            raise ValueError('alias 已被其他账号使用: %s' % alias_in)
        existing = m.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
        conflict = ''
        created = existing is None
        if existing:
            old_userid = str(existing['userid'] or '')
            if old_userid and userid and old_userid != userid:
                conflict = 'userid_mismatch'
            fill = {}
            for incoming, column in ((userid, 'userid'),
                                     (data.get('schoolId') or data.get('school_id') or '', 'school_id'),
                                     (data.get('alias') or '', 'alias'), (data.get('note') or '', 'note')):
                if incoming and not str(existing[column] or ''):
                    fill[column] = incoming
            if fill:
                cols = []
                vals = []
                for key, value in fill.items():
                    cols.append('%s=?' % key)
                    vals.append(value)
                vals.append(openid)
                m.execute('UPDATE accounts SET %s WHERE openid=?' % ','.join(cols), vals)
        else:
            _upsert_account(m, {'openid': openid, 'userid': userid,
                                'school_id': data.get('schoolId') or data.get('school_id') or '',
                                'alias': data.get('alias') or '', 'created_date': _today(),
                                'active': int(data.get('active') or 0),
                                'status': 'active', 'note': data.get('note') or '',
                                'extra': {'source': source}}, commit=False)
        member = m.execute('SELECT 1 FROM group_members WHERE group_name=? AND openid=?',
                           (group, openid)).fetchone()
        if not member:
            m.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                      (group, openid, _now(), source or 'auto'))
            added = True
        else:
            added = False
        if data.get('active'):
            m.execute('UPDATE accounts SET active=0')
            m.execute('UPDATE accounts SET active=1 WHERE openid=?', (openid,))
        m.commit()
        return {'ok': True, 'registered': True, 'created': created, 'existing': not created,
                'openid': openid, 'group': group, 'membership_added': added,
                'already_member': not added, 'conflict': conflict}
    except Exception:
        m.rollback()
        raise
    finally:
        m.close()


def _ensure_default_membership(openid, source='auto-register'):
    try:
        m = _master()
        try:
            now = _now()
            m.execute('INSERT OR IGNORE INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,1)',
                      (DEFAULT_GROUP, '默认分组', now, now))
            m.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                      (DEFAULT_GROUP, openid, now, source))
            m.commit()
        finally:
            m.close()
    except Exception:
        pass


def list_accounts(db='master'):
    if not MASTER_PATH.exists():
        return []
    m = _read_master()
    try:
        return [dict(r) for r in m.execute('SELECT * FROM accounts ORDER BY openid')]
    finally:
        m.close()

def resolve_account(account):
    """唯一账号解析：openid 精确优先，其次 userid/alias；歧义必须报错。"""
    token = str(account or '').strip()
    if not token:
        raise ValueError('账号不能为空')
    m = _read_master()
    try:
        row = m.execute('SELECT * FROM accounts WHERE openid=?', (token,)).fetchone()
        if row:
            return dict(row)
        for column in ('userid', 'alias'):
            rows = [dict(r) for r in m.execute('SELECT * FROM accounts WHERE %s=?' % column, (token,))]
            if len(rows) == 1:
                return rows[0]
            if len(rows) > 1:
                raise ValueError('账号标识有歧义(%s): %s' % (column, token))
    finally:
        m.close()
    raise ValueError('账号不存在: %s' % token)


def _check_identity_field_unique(openid, key, value):
    if key not in ('alias', 'userid') or not value:
        return
    m = _master()
    try:
        hit = m.execute('SELECT openid FROM accounts WHERE %s=? AND openid<>?' % key,
                        (str(value), openid)).fetchone()
        if hit:
            raise ValueError('%s 已被其他账号使用: %s' % (key, value))
        if key == 'alias':
            hit = m.execute('SELECT openid FROM accounts WHERE openid=? AND openid<>?', (str(value), openid)).fetchone()
            if hit:
                raise ValueError('alias 不能与其他账号 openid 相同: %s' % value)
    finally:
        m.close()


def show_account(account, db='master'):
    canonical = resolve_account(account)
    openid = canonical['openid']
    row = dict(canonical)
    try:
        row['extra'] = json.loads(row.get('extra') or '{}')
    except Exception:
        pass
    m = _read_master()
    try:
        status = {r['key']: r['value'] for r in m.execute('SELECT key,value FROM status WHERE openid=?', (openid,))
                  if not r['key'].startswith('today_') and not (r['key'] == 'last_skip_reason' and r['value'] == 'done_today')}
        runs = [dict(r) for r in m.execute('SELECT * FROM runs WHERE openid=? ORDER BY date DESC, id DESC LIMIT 50', (openid,))]
    finally:
        m.close()
    try:
        feedback = list_server_feedback(openid, limit=20)
    except Exception:
        feedback = []
    return {'account': row, 'status': status, 'runs': runs, 'server_feedback': feedback}

def delete_account(account):
    row = show_account(account)['account']
    openid = row['openid']
    m = _master()
    try:
        m.execute('DELETE FROM accounts WHERE openid=?', (openid,))
        m.execute('DELETE FROM status WHERE openid=?', (openid,))
        m.execute('DELETE FROM group_members WHERE openid=?', (openid,))
        if row.get('active'):
            m.execute('UPDATE accounts SET active=0')
        m.execute('INSERT OR REPLACE INTO tombstones(openid,deleted_at,reason) VALUES(?,?,?)',
                  (openid, _now(), 'delete_account'))
        m.commit()
    finally:
        m.close()
    return {'deleted': openid, 'openid': openid}

def _dump_conn(conn):
    out = {
        'meta': {r['key']: r['value'] for r in conn.execute('SELECT key,value FROM meta')},
        'accounts': [dict(r) for r in conn.execute('SELECT * FROM accounts')],
        'status': [dict(r) for r in conn.execute('SELECT * FROM status')],
        'runs': [dict(r) for r in conn.execute('SELECT * FROM runs')],
        'account_daily': [dict(r) for r in conn.execute('SELECT * FROM account_daily')],
        'artifacts': [dict(r) for r in conn.execute('SELECT * FROM artifacts')],
        'legacy_orphans': [dict(r) for r in conn.execute('SELECT * FROM legacy_orphans')],
        'server_feedback': [dict(r) for r in conn.execute('SELECT * FROM server_feedback')],
    }
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'account_groups' in tables:
        out['account_groups'] = [dict(r) for r in conn.execute('SELECT * FROM account_groups')]
    if 'group_members' in tables:
        out['group_members'] = [dict(r) for r in conn.execute('SELECT * FROM group_members')]
    return out


def _insert_status_rows(conn, rows):
    for st in rows or []:
        conn.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                     (st['openid'], st['key'], st.get('value', ''), st.get('updated_at', '')))


def _insert_run_rows(conn, rows):
    for run in rows or []:
        conn.execute(
            'INSERT INTO runs(openid,kind,date,detail_id,mileage,ts,status,attribution,artifact_path,extra) '
            'VALUES(?,?,?,?,?,?,?,?,?,?) '
            'ON CONFLICT(openid,kind,date,detail_id) DO UPDATE SET '
            'mileage=excluded.mileage, ts=excluded.ts, status=excluded.status, '
            'attribution=excluded.attribution, artifact_path=excluded.artifact_path, extra=excluded.extra',
            (run['openid'], run['kind'], run['date'], run.get('detail_id', ''),
             run.get('mileage', 0), run.get('ts', 0), run.get('status', 'ok'),
             run.get('attribution', 'direct'), run.get('artifact_path', ''),
             run.get('extra', '{}')),
        )


def _insert_daily_rows(conn, rows):
    for d in rows or []:
        conn.execute('INSERT OR REPLACE INTO account_daily(openid,date,kind,detail_id,mileage,ts,status,'
                     'verified_via,error_code,error_msg,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                     (d['openid'], d['date'], d['kind'], d.get('detail_id', ''), d.get('mileage', 0),
                      d.get('ts', 0), d.get('status', 'ok'), d.get('verified_via', 'local'),
                      d.get('error_code', ''), d.get('error_msg', ''), d.get('updated_at', '')))


def _insert_artifact_rows(conn, rows):
    for art in rows or []:
        conn.execute('INSERT OR REPLACE INTO artifacts(path,sha256,kind,detail_id,openid,attribution,created_at) '
                     'VALUES(?,?,?,?,?,?,?)',
                     (art['path'], art.get('sha256', ''), art.get('kind', 'run'),
                      art.get('detail_id', ''), art.get('openid', ''),
                      art.get('attribution', 'unknown'), art.get('created_at', '')))


def _insert_orphan_rows(conn, rows):
    for o in rows or []:
        exists = conn.execute('SELECT 1 FROM legacy_orphans WHERE source_path=? AND detail_id=? '
                              'AND reason=? LIMIT 1',
                              (o.get('source_path', ''), o.get('detail_id', ''), o.get('reason', ''))).fetchone()
        if exists:
            continue
        conn.execute('INSERT INTO legacy_orphans(source_path,detail_id,run_date,reason,payload,created_at) '
                     'VALUES(?,?,?,?,?,?)',
                     (o.get('source_path', ''), o.get('detail_id', ''), o.get('run_date', ''),
                      o.get('reason', ''), o.get('payload', '{}'), o.get('created_at', '')))


def _insert_group_rows(conn, rows):
    for g in rows or []:
        conn.execute('INSERT OR IGNORE INTO account_groups(name,note,created_at,updated_at,is_default) '
                     'VALUES(?,?,?,?,?)',
                     (g['name'], g.get('note', ''), g.get('created_at', ''), g.get('updated_at', ''),
                      int(g.get('is_default') or 0)))


def _insert_member_rows(conn, rows):
    for m in rows or []:
        conn.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) '
                     'VALUES(?,?,?,?)',
                     (m['group_name'], m['openid'], m.get('added_at', ''), m.get('source', 'import')))


def _insert_feedback_rows(conn, rows):
    for f in rows or []:
        exists = conn.execute('SELECT 1 FROM server_feedback WHERE openid=? AND task=? AND retcode=? '
                              'AND detail_id=? AND attempt_ts=? LIMIT 1',
                              (f.get('openid', ''), f.get('task', ''), str(f.get('retcode', '')),
                               f.get('detail_id', ''), f.get('attempt_ts', 0))).fetchone()
        if exists:
            continue
        conn.execute('INSERT INTO server_feedback(openid,task,retcode,retmsg,detail_id,attempt_ts,raw) '
                     'VALUES(?,?,?,?,?,?,?)',
                     (f.get('openid', ''), f.get('task', ''), str(f.get('retcode', '')),
                      f.get('retmsg', ''), f.get('detail_id', ''), f.get('attempt_ts', 0),
                      f.get('raw', '')))


def _ensure_default_memberships_for_unassigned(m):
    now = _now()
    m.execute('INSERT OR IGNORE INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,1)',
              (DEFAULT_GROUP, '默认分组', now, now))
    rows = m.execute('SELECT a.openid FROM accounts a WHERE NOT EXISTS '
                     '(SELECT 1 FROM group_members gm WHERE gm.openid=a.openid)').fetchall()
    for row in rows:
        m.execute('INSERT OR IGNORE INTO group_members(group_name,openid,added_at,source) VALUES(?,?,?,?)',
                  (DEFAULT_GROUP, row['openid'], now, 'import-default'))


def export_data(db='master', out=None):
    if db not in ('master', None):
        raise ValueError('单库架构只支持导出 master')
    result = {'format': 'sportrun-db', 'schema_version': SCHEMA_VERSION,
              'exported_at': _now(), 'master': None}
    m = _read_master()
    try:
        m.execute('BEGIN')
        result['master'] = _dump_conn(m)
        result['master']['account_groups'] = [dict(r) for r in m.execute('SELECT * FROM account_groups')]
        result['master']['group_members'] = [dict(r) for r in m.execute('SELECT * FROM group_members')]
        result['master']['tombstones'] = [dict(r) for r in m.execute('SELECT openid,deleted_at,reason FROM tombstones')]
        m.rollback()
    finally:
        m.close()
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return result


def _import_existing_context():
    """Read-only lookup of existing groups/accounts for pre-import validation."""
    if not MASTER_PATH.exists():
        return set(), []
    conn = None
    try:
        conn = _ro_connect(MASTER_PATH)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        groups = set()
        accounts = []
        if 'account_groups' in tables:
            groups = {str(r[0]) for r in conn.execute('SELECT name FROM account_groups')}
        if 'accounts' in tables:
            cols = {r[1] for r in conn.execute('PRAGMA table_info(accounts)')}
            fields = ['openid'] + [c for c in ('alias', 'userid') if c in cols]
            accounts = [tuple(str(value or '') for value in row) for row in conn.execute(
                'SELECT %s FROM accounts' % ','.join(fields)
            )]
        return groups, accounts
    finally:
        if conn is not None:
            conn.close()


def import_data(path):
    bundle = json.loads(Path(path).read_text(encoding='utf-8'))
    if bundle.get('format') != 'sportrun-db':
        raise ValueError('不是 sportrun 数据库导出文件')
    try:
        incoming_version = int(bundle.get('schema_version') or 1)
    except Exception:
        incoming_version = 1
    if incoming_version > int(SCHEMA_VERSION):
        raise ValueError('导出文件版本 %s 高于当前程序 %s，拒绝导入' % (incoming_version, SCHEMA_VERSION))
    master = bundle.get('master') or {}
    if not isinstance(master, dict):
        raise ValueError('导出文件的 master 必须是对象')
    list_names = ('accounts', 'status', 'runs', 'account_daily', 'artifacts',
                  'legacy_orphans', 'server_feedback', 'account_groups',
                  'group_members', 'tombstones')
    for name in list_names:
        value = master.get(name)
        if value is not None and not isinstance(value, list):
            raise ValueError('导出字段 %s 必须是数组' % name)
        if value and not all(isinstance(row, dict) for row in value):
            raise ValueError('导出字段 %s 的每行必须是对象' % name)
    accounts = master.get('accounts') or []
    seen_openids = set()
    active_rows = []
    for acc in accounts:
        openid = str(acc.get('openid') or '')
        if not _valid_openid(openid):
            raise ValueError('导出文件包含非法 openid')
        if openid in seen_openids:
            raise ValueError('导出文件包含重复账号')
        seen_openids.add(openid)
        if 'active' in acc and acc['active'] not in (0, 1, False, True):
            raise ValueError('导出文件 active 只能为 0 或 1')
        if acc.get('active'):
            active_rows.append(openid)
    if len(active_rows) > 1:
        raise ValueError('导出文件包含多个 active 账号')
    incoming_tombstones = {
        str(t.get('openid') or '') for t in (master.get('tombstones') or [])
        if t.get('openid')
    }
    if seen_openids & incoming_tombstones:
        raise ValueError('导出文件同时包含同一账号与 tombstone，拒绝导入')
    incoming_groups = {str(row.get('name') or '') for row in (master.get('account_groups') or [])}
    if '' in incoming_groups:
        raise ValueError('导入分组缺少 name')
    existing_groups, existing_accounts = _import_existing_context()
    known_groups = existing_groups | incoming_groups
    for row in master.get('group_members') or []:
        member_openid = str(row.get('openid') or '')
        group_name = str(row.get('group_name') or '')
        if not _valid_openid(member_openid):
            raise ValueError('导入 group_members 的 openid 非法')
        if not group_name or group_name not in known_groups:
            raise ValueError('导入 group_members 引用不存在的分组: %s' % group_name)
    seen_alias = {}
    seen_userid = {}
    existing_ids = set()
    for row in existing_accounts:
        oid = row[0]
        existing_ids.add(oid)
        vals = row[1:] + ('', '')
        seen_alias[vals[0]] = oid if vals[0] else seen_alias.get(vals[0])
        seen_userid[vals[1]] = oid if vals[1] else seen_userid.get(vals[1])
    all_incoming_ids = {str(acc.get('openid')) for acc in accounts}
    all_ids = existing_ids | all_incoming_ids
    for acc in accounts:
        openid = str(acc.get('openid'))
        alias = str(acc.get('alias') or '')
        userid = str(acc.get('userid') or '')
        if alias:
            if alias in all_ids and alias != openid:
                raise ValueError('导入账号 alias 与其他账号 openid 冲突')
            prior = seen_alias.get(alias)
            if prior and prior != openid:
                raise ValueError('导入账号 alias 与其他账号冲突')
            seen_alias[alias] = openid
        if openid in seen_alias and seen_alias[openid] not in ('', openid):
            raise ValueError('导入账号 openid 与其他账号 alias 冲突')
        if userid:
            prior = seen_userid.get(userid)
            if prior and prior != openid:
                raise ValueError('导入账号 userid 与其他账号冲突')
            seen_userid[userid] = openid
    required_columns = {
        'status': ('openid', 'key'),
        'runs': ('openid', 'kind', 'date'),
        'account_daily': ('openid', 'date', 'kind'),
        'artifacts': ('path',),
        'group_members': ('group_name', 'openid'),
        'server_feedback': ('openid', 'task'),
        'tombstones': ('openid',),
        'legacy_orphans': ('source_path',),
    }
    for table, columns in required_columns.items():
        for row in master.get(table) or []:
            if any(not str(row.get(column) or '') for column in columns):
                raise ValueError('导入 %s 行缺少必需字段: %s' % (table, '/'.join(columns)))
    for tomb in master.get('tombstones') or []:
        if not _valid_openid(str(tomb.get('openid') or '')):
            raise ValueError('导入 tombstones 的 openid 非法')
    warnings = []
    if bundle.get('subdbs') or bundle.get('subdb'):
        warnings.append('旧版导出包含物理分库，已忽略；按单库架构仅导入 master canonical 数据')
    imported = []
    skipped_tombstoned = []
    m = _master()
    try:
        m.execute('BEGIN IMMEDIATE')
        tombstones = {r['openid'] for r in m.execute('SELECT openid FROM tombstones')}
        active_openid = active_rows[0] if active_rows else None
        local_active_row = m.execute(
            'SELECT openid FROM accounts WHERE active=1 ORDER BY openid LIMIT 1'
        ).fetchone()
        local_active = str(local_active_row['openid']) if local_active_row else ''
        if local_active and active_openid and local_active != active_openid:
            warnings.append('保留本地 active 账号；未用导入文件的 active 覆盖')
            active_openid = local_active
        elif local_active and not active_openid:
            active_openid = local_active
        for acc in accounts:
            openid = str(acc.get('openid') or '')
            if openid in tombstones or openid in incoming_tombstones:
                skipped_tombstoned.append(openid)
                continue
            payload = {k: v for k, v in acc.items() if k != 'subdb'}
            payload['active'] = 1 if openid == active_openid else 0
            _upsert_account(m, payload, commit=False)
            imported.append(openid)
        if active_openid and active_openid in tombstones:
            raise ValueError('导入文件 active 账号已被 tombstone，拒绝导入')
        if local_active and local_active in incoming_tombstones:
            raise ValueError('导入 tombstone 命中本地 active 账号，拒绝导入')
        existing_openids = {r['openid'] for r in m.execute('SELECT openid FROM accounts')}
        blocked = tombstones | incoming_tombstones
        allowed = existing_openids - blocked
        def _rows_for(rows, allow_empty_owner=False):
            result = []
            for row in rows or []:
                owner = str(row.get('openid') or '')
                if not owner:
                    if allow_empty_owner:
                        result.append(row)
                        continue
                    raise ValueError('导入子表行缺少 openid')
                if owner in allowed:
                    result.append(row)
            return result
        _insert_status_rows(m, _rows_for(master.get('status')))
        _insert_run_rows(m, _rows_for(master.get('runs')))
        _insert_daily_rows(m, _rows_for(master.get('account_daily')))
        _insert_artifact_rows(m, _rows_for(master.get('artifacts'), allow_empty_owner=True))
        _insert_orphan_rows(m, master.get('legacy_orphans'))
        _insert_group_rows(m, master.get('account_groups'))
        valid_members = [x for x in (master.get('group_members') or [])
                         if x.get('openid') and x.get('openid') in allowed]
        _insert_member_rows(m, valid_members)
        _insert_feedback_rows(m, _rows_for(master.get('server_feedback')))
        for t in master.get('tombstones', []):
            m.execute('INSERT OR REPLACE INTO tombstones(openid,deleted_at,reason) VALUES(?,?,?)',
                      (t.get('openid'), t.get('deleted_at', ''), t.get('reason', '')))
        _ensure_default_memberships_for_unassigned(m)
        m.commit()
    except Exception:
        m.rollback()
        raise
    finally:
        m.close()
    report = check_consistency(fix=False, import_legacy=False)
    return {'imported': sorted(set(imported)), 'count': len(set(imported)),
            'skipped_tombstoned': sorted(set(skipped_tombstoned)),
            'warnings': warnings, 'report': report}

def _purge_today_status():
    m = _master()
    try:
        m.execute("DELETE FROM status WHERE key LIKE 'today_%' OR (key='last_skip_reason' AND value='done_today')")
        m.commit()
    finally:
        m.close()

def check_consistency(fix=True, import_legacy=False):
    """单库一致性检查：canonical 账号、分组、tombstone、历史表。"""
    report = {'ok': True, 'fixed': [], 'warnings': [], 'accounts': 0, 'groups': 0}
    if fix or import_legacy:
        ensure_master()
    if fix:
        _purge_today_status()
    m = _master() if (fix or import_legacy) else _read_master()
    try:
        accounts = m.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c']
        report['accounts'] = accounts
        report['groups'] = m.execute('SELECT COUNT(*) c FROM account_groups').fetchone()['c']
        duplicate = m.execute('SELECT openid,COUNT(*) c FROM accounts GROUP BY openid HAVING c>1').fetchall()
        if duplicate:
            report['warnings'].append('canonical 账号重复: %d' % len(duplicate))
        if not m.execute("SELECT 1 FROM account_groups WHERE name=?", (DEFAULT_GROUP,)).fetchone():
            if fix:
                m.execute("INSERT INTO account_groups(name,note,created_at,updated_at,is_default) VALUES(?,?,?,?,1)",
                          (DEFAULT_GROUP, '默认分组', _now(), _now()))
                report['fixed'].append('创建默认分组')
            else:
                report['warnings'].append('缺少默认分组')
        bad_groups = m.execute('SELECT DISTINCT gm.group_name FROM group_members gm LEFT JOIN account_groups g '
                               'ON g.name=gm.group_name WHERE g.name IS NULL').fetchall()
        bad_accounts = m.execute('SELECT DISTINCT gm.openid FROM group_members gm LEFT JOIN accounts a '
                                 'ON a.openid=gm.openid WHERE a.openid IS NULL').fetchall()
        if fix:
            for r in bad_groups:
                m.execute('DELETE FROM group_members WHERE group_name=?', (r['group_name'],))
                report['fixed'].append('清理悬空分组成员: %s' % r['group_name'])
            for r in bad_accounts:
                m.execute('DELETE FROM group_members WHERE openid=?', (r['openid'],))
                report['fixed'].append('清理悬空账号成员: %s' % r['openid'])
        else:
            if bad_groups: report['warnings'].append('悬空分组成员: %d' % len(bad_groups))
            if bad_accounts: report['warnings'].append('悬空账号成员: %d' % len(bad_accounts))
        tombstone_overlap = m.execute(
            'SELECT COUNT(*) c FROM accounts a JOIN tombstones t ON t.openid=a.openid'
        ).fetchone()['c']
        if tombstone_overlap:
            report['warnings'].append('tombstone 与账号并存: %d' % tombstone_overlap)
        active_count = m.execute('SELECT COUNT(*) c FROM accounts WHERE active=1').fetchone()['c']
        if active_count > 1:
            report['warnings'].append('active 账号不唯一: %d' % active_count)
        for table in ('status', 'runs', 'account_daily', 'artifacts', 'server_feedback'):
            extra_where = " AND x.openid<>''" if table == 'artifacts' else ''
            orphan = m.execute(
                'SELECT COUNT(*) c FROM %s x WHERE NOT EXISTS '
                '(SELECT 1 FROM accounts a WHERE a.openid=x.openid)%s' % (table, extra_where)
            ).fetchone()['c']
            if orphan:
                report['warnings'].append('%s 孤儿行: %d' % (table, orphan))
        for column in ('alias', 'userid'):
            dup = m.execute(
                "SELECT COUNT(*) c FROM (SELECT %s FROM accounts WHERE %s<>'' "
                "GROUP BY %s HAVING COUNT(*)>1)" % (column, column, column)
            ).fetchone()['c']
            if dup:
                report['warnings'].append('%s 重复: %d 组' % (column, dup))
        if fix or import_legacy:
            m.commit()
    finally:
        m.close()
    if import_legacy:
        report['legacy'] = _import_legacy()
    report['ok'] = not report['warnings']
    return report

def _legacy_sources_hash():
    import hashlib
    h = hashlib.sha256()
    paths = [ROOT / 'config/sportrun.json', ROOT / 'config/accounts.json',
             ROOT / 'work/sportrun_state.json']
    paths += sorted((ROOT / 'work').glob('sportrun_state.legacy-*.json'))
    paths += sorted((ROOT / 'work').glob('sportrun_run_*.json'))
    for path in paths:
        try:
            if path.exists() and path.is_file():
                h.update(str(path).encode('utf-8'))
                h.update(path.read_bytes())
        except Exception:
            continue
    return h.hexdigest()


def _add_orphan(source, detail_id='', run_date='', reason='unattributed', payload=None):
    m = _master()
    try:
        source = str(source)
        exists = m.execute('SELECT 1 FROM legacy_orphans WHERE source_path=? AND detail_id=? AND reason=? LIMIT 1',
                           (source, detail_id, reason)).fetchone()
        if not exists:
            m.execute('INSERT INTO legacy_orphans(source_path,detail_id,run_date,reason,payload,created_at) '
                      'VALUES(?,?,?,?,?,?)',
                      (source, detail_id, run_date, reason,
                       json.dumps(payload or {}, ensure_ascii=False), _now()))
            m.commit()
    finally:
        m.close()


def _find_account_by_key(key):
    rows = list_accounts('master')
    if key.startswith('user:'):
        uid = key[5:]
        row = next((r for r in rows if r.get('userid') == uid), None)
        return row['openid'] if row else ''
    row = next((r for r in rows if r.get('openid') == key), None)
    return row['openid'] if row else ''


def _previous_candidates():
    path = ROOT / 'config/accounts.json'
    out = []
    try:
        from .config import read_json_file
        data = read_json_file(path)
    except Exception:
        return out
    for name, acc in (data.get('accounts') or {}).items():
        note = str(acc.get('note') or '')
        if acc.get('openid') and (name.startswith('previous-') or '自动同步切换前' in note):
            out.append(dict(acc, name=name))
    return out


def _valid_openid(value):
    import re as _re
    text = str(value or '')
    return bool(text) and len(text) <= 128 and '*' not in text and '...' not in text \
        and bool(_re.fullmatch(r'[A-Za-z0-9_-]{8,128}', text))


def _valid_identity(value):
    text = str(value or '')
    return bool(text) and '*' not in text and '...' not in text and len(text) >= 8


def _infer_owner(detail_id, run_date, artifact, candidates):
    for field in ('openid', 'userid'):
        val = (artifact or {}).get(field) or ''
        if val and _valid_identity(val):
            if field == 'openid':
                return val, 'artifact-openid'
            row = next((r for r in list_accounts('master') if r.get('userid') == val), None)
            if row:
                return row['openid'], 'artifact-userid'
    if len(candidates) == 1 and _valid_identity(candidates[0].get('openid')):
        return candidates[0]['openid'], 'inferred-previous'
    return '', 'unattributed'


def _legacy_config_device(cfg):
    """Return the legacy config device as migration input, or None if invalid."""
    try:
        from . import device as device_mod
        profile = device_mod.from_config(cfg)
    except Exception:
        return None
    return {'brand': profile.brand, 'model': profile.model, 'ua': profile.user_agent}


def _apply_config_legacy_device_state(openid, legacy_device):
    """Align config-imported accounts with the existing device setup gate.

    A config account with no verified profile and no legacy override cannot run
    business commands without device resolution, so mark it explicitly and keep
    the config device as legacy migration input. Existing legacy accounts keep
    their current semantics; verified profiles are never reset.
    """
    def mutate(extra):
        raw_rows = extra.get('device_profiles')
        rows = [] if raw_rows is None else raw_rows
        corrupt = not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows)
        verified = []
        valid_verified = []
        if not corrupt:
            verified = [row for row in rows if str(row.get('status') or '') == 'verified']
            for row in verified:
                ua = row.get('ua') or row.get('user_agent')
                if (str(row.get('brand') or '').strip() and str(row.get('model') or '').strip()
                        and str(ua or '').strip()):
                    valid_verified.append(row)
            if verified and len(valid_verified) != len(verified):
                # A malformed verified row would make from_verified_profiles() fall
                # through to global config; mark setup required to fail closed.
                corrupt = True
        if corrupt:
            # Corrupt state must fail closed, not fall back to global config.
            extra['device_setup_required'] = True
            if not extra.get('device_setup_reason'):
                extra['device_setup_reason'] = 'legacy-config-import-corrupt'
                extra['device_setup_marked_at'] = _now()
            return extra
        if valid_verified:
            return extra

        existing = extra.get('device') if isinstance(extra.get('device'), dict) else None
        if existing and not extra.get('device_setup_required'):
            # Already has a legacy override as an old account: preserve semantics.
            return extra

        if not extra.get('device_setup_required'):
            extra['device_setup_reason'] = 'legacy-config-import'
            extra['device_setup_marked_at'] = _now()
        extra['device_setup_required'] = True
        if legacy_device and extra.get('device') in (None, {}, ''):
            extra['device'] = dict(legacy_device)
        return extra

    update_account_extra(openid, mutate)


LEGACY_DEVICE_STATE_VERSION = '1'


def _apply_config_import_device_state():
    """Apply the config-account setup migration even when legacy sources match."""
    cfg_path = ROOT / 'config/sportrun.json'
    if not cfg_path.exists():
        return False
    from .config import read_json_file
    cfg = read_json_file(cfg_path)
    openid = str(cfg.get('openid') or '')
    if not openid or _tombstoned(openid) or not get_account(openid):
        return False
    _apply_config_legacy_device_state(openid, _legacy_config_device(cfg))
    return True


def _mark_legacy_device_state_version():
    m = _master()
    try:
        m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_device_state_version',?)",
                  (LEGACY_DEVICE_STATE_VERSION,))
        m.commit()
    finally:
        m.close()


def _import_legacy():
    # 一次性/增量迁移：config + accounts.json + 今日 state + legacy state + run artifact
    source_hash = _legacy_sources_hash()
    m = _master()
    try:
        disabled = m.execute("SELECT value FROM meta WHERE key='legacy_import_disabled'").fetchone()
        done = m.execute("SELECT value FROM meta WHERE key='legacy_sources_hash'").fetchone()
        state_marker = m.execute("SELECT value FROM meta WHERE key='legacy_device_state_version'").fetchone()
    finally:
        m.close()
    if disabled and str(disabled['value']) == '1':
        return {'skipped': True, 'reason': 'legacy import disabled after database delete'}
    if done and done['value'] == source_hash:
        if state_marker and str(state_marker['value']) == LEGACY_DEVICE_STATE_VERSION:
            return {'skipped': True, 'reason': 'sources unchanged'}
        try:
            migrated = _apply_config_import_device_state()
        except Exception as e:
            return {'skipped': True, 'reason': 'sources unchanged', 'error_device_state': str(e)}
        _mark_legacy_device_state_version()
        return {'skipped': True, 'reason': 'sources unchanged', 'device_state_migrated': bool(migrated)}
    out = {'accounts_json': 0, 'config_account': False, 'state_runs': 0,
           'artifacts': 0, 'orphans': 0}
    imported_details = set()
    accounts_path = ROOT / 'config/accounts.json'
    accounts_data = {}
    if accounts_path.exists():
        try:
            from .config import read_json_file
            accounts_data = read_json_file(accounts_path)
            accounts = accounts_data.get('accounts') or {}
            for name, acc in accounts.items():
                if acc.get('openid') and not get_account(acc['openid']) and not _tombstoned(acc['openid']):
                    ensure_account(acc['openid'], acc.get('userid', ''), acc.get('schoolId', ''),
                                   name, acc.get('note', ''), source='accounts.json', resurrect=False)
                    out['accounts_json'] += 1
            if accounts_data.get('active'):
                acc = accounts.get(accounts_data['active'])
                if acc and acc.get('openid') and get_account(acc['openid']):
                    set_active(acc['openid'])
        except Exception as e:
            out['error_accounts'] = str(e)
    cfg_path = ROOT / 'config/sportrun.json'
    if cfg_path.exists():
        try:
            from .config import read_json_file
            cfg = read_json_file(cfg_path)
            openid = cfg.get('openid')
            if openid and not _tombstoned(openid):
                created = ensure_account(openid, cfg.get('userid', ''), cfg.get('schoolId', ''),
                                         '', '', active=True, source='config', resurrect=False)
                out['config_account'] = bool(created)
                if not created.get('skipped'):
                    set_active(openid)
                    _apply_config_legacy_device_state(openid, _legacy_config_device(cfg))
        except Exception as e:
            out['error_config'] = str(e)
    # 当前 state
    state_path = ROOT / 'work/sportrun_state.json'
    if state_path.exists():
        try:
            st = json.loads(state_path.read_text(encoding='utf-8'))
            today = st.get('date') or _today()
            accounts_map = st.get('accounts') if isinstance(st.get('accounts'), dict) else {}
            for key, entry in accounts_map.items():
                if not isinstance(entry, dict):
                    continue
                openid = _find_account_by_key(key)
                if not openid:
                    _add_orphan(state_path, '', today, 'unknown identity key: %s' % key, entry)
                    out['orphans'] += 1
                    continue
                for kind in ('health', 'morning'):
                    info = entry.get(kind) or {}
                    if info.get('detailId'):
                        add_run(openid, kind, today, info.get('detailId'), info.get('mileage', 0),
                                info.get('ts', 0), {'imported': 'state'})
                        set_daily(openid, today, kind, info.get('detailId'),
                                  info.get('mileage', 0), info.get('ts', 0))
                        out['state_runs'] += 1
                        imported_details.add(info.get('detailId'))
        except Exception as e:
            out['error_state'] = str(e)
    # legacy state + run artifact 归因
    candidates = _previous_candidates()
    artifacts = {}
    for f in sorted((ROOT / 'work').glob('sportrun_run_*.json')):
        try:
            art = json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        detail = art.get('detailId') or ''
        if detail:
            artifacts[detail] = (f, art)
    for f in sorted((ROOT / 'work').glob('sportrun_state.legacy-*.json')):
        try:
            st = json.loads(f.read_text(encoding='utf-8'))
        except Exception:
            continue
        run_date = st.get('date') or ''
        for kind in ('health', 'morning'):
            info = st.get(kind) or {}
            detail = info.get('detailId') or ''
            if not detail:
                continue
            af, art = artifacts.get(detail, (None, {}))
            owner, attribution = _infer_owner(detail, run_date, art, candidates)
            if owner:
                try:
                    add_run(owner, kind, run_date, detail, info.get('mileage', art.get('mileage', 0)),
                            info.get('ts', art.get('start_ts', 0)),
                            {'imported': 'legacy', 'attribution': attribution, 'artifact': str(af or '')})
                    set_daily(owner, run_date, kind, detail, info.get('mileage', 0), info.get('ts', 0),
                              verified_via='legacy')
                    if af:
                        add_artifact(af, detail, owner, attribution)
                    out['artifacts'] += 1
                    imported_details.add(detail)
                except Exception as e:
                    _add_orphan(f, detail, run_date, 'legacy import failed: %s' % e, st)
                    out['orphans'] += 1
            else:
                _add_orphan(f, detail, run_date, 'legacy state unattributed', st)
                out['orphans'] += 1
    # 未被 legacy state 引用的 artifact 也尽量归因
    for af, art in artifacts.values():
        detail = art.get('detailId') or ''
        if detail in imported_details:
            continue
        owner, attribution = _infer_owner(detail, art.get('date', ''), art, candidates)
        if owner and detail:
            try:
                add_run(owner, 'health', art.get('date', _today()), detail, art.get('mileage', 0),
                        art.get('start_ts', 0), {'imported': 'artifact', 'attribution': attribution})
                add_artifact(af, detail, owner, attribution)
                out['artifacts'] += 1
                imported_details.add(detail)
            except Exception as e:
                _add_orphan(af, detail, art.get('date', ''), 'artifact import failed: %s' % e, art)
                out['orphans'] += 1
        elif detail:
            _add_orphan(af, detail, art.get('date', ''), 'artifact unattributed', art)
            out['orphans'] += 1
    if not any(str(k).startswith('error') for k in out):
        m = _master()
        try:
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_sources_hash',?)", (source_hash,))
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_device_state_version',?)",
                      (LEGACY_DEVICE_STATE_VERSION,))
            m.commit()
        finally:
            m.close()
    return out


def read_owner(openid):
    try:
        return resolve_account(openid)['openid']
    except ValueError:
        return ''

def read_snapshot():
    if not MASTER_PATH.exists():
        return {'exists': False, 'master': str(MASTER_PATH), 'accounts': 0, 'groups': 0,
                'runs': 0, 'daily': 0, 'warnings': ['主库尚未创建']}
    conn = _read_master()
    try:
        accounts = conn.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c']
        groups = conn.execute('SELECT COUNT(*) c FROM account_groups').fetchone()['c']
        runs = conn.execute('SELECT COUNT(*) c FROM runs').fetchone()['c']
        daily = conn.execute('SELECT COUNT(*) c FROM account_daily').fetchone()['c']
        warnings = []
        multi_active = conn.execute('SELECT COUNT(*) c FROM accounts WHERE active=1').fetchone()['c']
        if multi_active > 1:
            warnings.append('存在多个 active 账号: %d' % multi_active)
        archived = conn.execute("SELECT COUNT(*) c FROM accounts WHERE status<>'active'").fetchone()['c']
        return {'exists': True, 'master': str(MASTER_PATH), 'accounts': accounts, 'groups': groups,
                'runs': runs, 'daily': daily, 'archived': archived, 'warnings': warnings,
                'duplicate_openids': [], 'active_count': multi_active}
    finally:
        conn.close()

def startup_check(verbose=False, apply=True):
    try:
        if not apply:
            snap = read_snapshot()
            return {'ok': not snap.get('warnings'), 'readonly': True,
                    'warnings': snap.get('warnings', []), 'accounts': snap.get('accounts', 0),
                    'groups': snap.get('groups', 0), 'legacy': {'skipped': True}}
        report = check_consistency(fix=True, import_legacy=False)
        if verbose:
            print('[db] 单库: %s' % MASTER_PATH)
            print('[db] 账号: %d，分组: %d' % (report.get('accounts', 0), report.get('groups', 0)))
            for item in report.get('warnings', []):
                print('[db][警告] %s' % item)
        return report
    except Exception as e:
        return {'ok': False, 'warnings': [str(e)], 'accounts': 0, 'groups': 0}

# ---------------- CLI ----------------
def _parse_fields(pairs):
    out = {}
    for pair in pairs or []:
        if '=' not in pair:
            raise ValueError('字段格式应为 key=value: %s' % pair)
        k, v = pair.split('=', 1)
        out[k.strip()] = v
    return out


def _csv(value):
    return [x.strip() for x in (value or '').split(',') if x.strip()]


def backup_database(out=None):
    """导出一份一致性数据库备份 JSON；默认在 data/db-backups/ 下。"""
    ensure_master()
    if not out:
        import datetime as _dt
        stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        out = BACKUP_DIR / ('db-%s.json' % stamp)
    else:
        out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    data = export_data('master')
    text = json.dumps(data, ensure_ascii=False, indent=1)
    import tempfile
    fd, tmp_name = tempfile.mkstemp(dir=str(out.parent), prefix='.backup-', suffix='.json')
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_path, out)
        tmp_path = None
    except BaseException:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise
    return {'backup': str(out), 'exists': out.exists(),
            'size': out.stat().st_size if out.exists() else 0}


def _backup_delete_files(paths):
    """删除前复制所有将被删除的 canonical DB 文件，返回备份目录。"""
    import datetime as _dt
    import shutil
    stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dest_dir = BACKUP_DIR / ('delete-%s' % stamp)
    dest_dir.mkdir(parents=True, exist_ok=True)
    for path in dict.fromkeys(str(Path(x)) for x in paths):
        src = Path(path)
        for suffix in ('', '-wal', '-shm'):
            f = Path(str(src) + suffix)
            if not f.exists():
                continue
            dest = dest_dir / (f.name + suffix.replace('-', '_'))
            try:
                if suffix == '' and f.suffix == '.sqlite3':
                    src_conn = sqlite3.connect(str(f))
                    dst_conn = sqlite3.connect(str(dest))
                    try:
                        src_conn.backup(dst_conn)
                    finally:
                        dst_conn.close()
                        src_conn.close()
                else:
                    shutil.copy2(f, dest)
            except Exception as e:
                raise RuntimeError('备份 %s 失败: %s' % (f, e))
    return str(dest_dir)


def delete_all_databases(backup=True):
    """删除 canonical 主库；旧分库文件保持不动并由单库架构忽略。"""
    ensure_master()
    backup_path = ''
    backup_json = ''
    if backup:
        try:
            backup_json = backup_database()['backup']
            backup_path = _backup_delete_files([str(MASTER_PATH)])
        except Exception as e:
            raise ValueError('自动备份失败，取消删除: %s' % e)
    paths = [Path(str(MASTER_PATH) + s) for s in ('', '-wal', '-shm', '-journal')]
    import datetime as _dt
    trash = DB_DIR / ('.deleted-' + _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    trash.mkdir(parents=True, exist_ok=True)
    moved = []
    try:
        for path in paths:
            if path.exists():
                dest = trash / path.name
                os.replace(path, dest)
                moved.append((path, dest))
    except OSError as exc:
        rollback_errors = []
        for original, dest in reversed(moved):
            try:
                os.replace(dest, original)
            except OSError as rollback_exc:
                rollback_errors.append('%s(%s)' % (original.name, type(rollback_exc).__name__))
        if rollback_errors:
            raise RuntimeError('主库移动失败，且原文件恢复失败: %s' % ', '.join(rollback_errors)) from exc
        raise RuntimeError('主库文件被占用，删除已回退: %s' % type(exc).__name__) from exc
    removed = [str(original) for original, _dest in moved]
    # All canonical files are now consistently out of the active location.
    # The trash copies are removed only after the new empty DB is in place.
    try:
        ensure_master()
        m = _master()
        try:
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_import_disabled','1')")
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_sources_hash',?)",
                      (_legacy_sources_hash(),))
            m.commit()
        finally:
            m.close()
    except Exception as exc:
        # Roll back the entire deletion: remove any new active files, then put
        # every original/sidecar back. Never claim "restored" unless verified.
        for path in paths:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        rollback_errors = []
        for original, dest in reversed(moved):
            try:
                os.replace(dest, original)
            except OSError as rollback_exc:
                rollback_errors.append('%s(%s)' % (original.name, type(rollback_exc).__name__))
        if rollback_errors:
            raise RuntimeError('删除失败，且原文件恢复失败: %s' % ', '.join(rollback_errors)) from exc
        raise RuntimeError('删除失败，原库文件已恢复: %s' % type(exc).__name__) from exc
    trash_remaining = []
    for _original, dest in moved:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            trash_remaining.append(str(dest))
    try:
        trash.rmdir()
    except OSError:
        pass
    return {'deleted': sorted(removed), 'master': str(MASTER_PATH), 'backup': backup_path,
            'backup_json': backup_json, 'accounts': 0, 'groups': 0,
            'ignored_legacy_subdbs': True, 'trash_remaining': trash_remaining}

def verify_all():
    out = {'ok': True, 'databases': []}
    one = {'name': 'master', 'path': str(MASTER_PATH), 'exists': MASTER_PATH.exists(), 'ok': False}
    if MASTER_PATH.exists():
        try:
            state, _version = _schema_status(MASTER_PATH)
            if state != 'ready':
                raise RuntimeError('数据库 schema 未就绪: %s' % state)
            conn = _read_master()
            try:
                row = conn.execute('PRAGMA integrity_check').fetchone()
                one['integrity'] = row[0] if row else ''
                one['ok'] = one['integrity'] == 'ok'
            finally:
                conn.close()
        except Exception as e:
            one['error'] = str(e)
    else:
        one['error'] = 'missing'
    out['ok'] = out['ok'] and one['ok']
    out['databases'].append(one)
    return out

def _mask_identity(obj):
    """递归打码 openid/userid 字段（仅用于 --mask 显示）。"""
    from . import privacy
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in ('openid', 'userid') and isinstance(v, str):
                out[k] = privacy.mask_text(v)
            else:
                out[k] = _mask_identity(v)
        return out
    if isinstance(obj, list):
        return [_mask_identity(x) for x in obj]
    return obj


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun db', description='canonical 单库：账号/分组/反馈/备份')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init', help='创建 canonical 数据库并显式导入旧配置')
    sub.add_parser('info', help='查看单库概览')
    p = sub.add_parser('check', help='一致性检查（默认不导入 legacy）')
    p.add_argument('--import-legacy', action='store_true')
    sub.add_parser('verify', help='PRAGMA integrity_check')
    sub.add_parser('reconcile', help='分组/成员一致性对账（幂等）')
    p = sub.add_parser('list', help='列出 active canonical 账号')
    p.add_argument('--mask', action='store_true')
    p = sub.add_parser('show', help='查看账号详情/历史/反馈')
    p.add_argument('--account', required=True)
    p.add_argument('--mask', action='store_true')
    p = sub.add_parser('set', help='修改账号字段/状态')
    p.add_argument('--account', required=True)
    p.add_argument('--field', action='append', default=[])
    p = sub.add_parser('delete', help='删除账号（tombstone）；--all 删除 canonical 数据库')
    p.add_argument('--account', default='')
    p.add_argument('--all', action='store_true')
    p.add_argument('--yes', action='store_true')
    p.add_argument('--no-backup', action='store_true')
    p = sub.add_parser('backup', help='原子导出可恢复的 JSON 数据库备份')
    p.add_argument('--out', default='')
    p = sub.add_parser('export', help='导出 canonical JSON')
    p.add_argument('--out', required=True)
    p = sub.add_parser('import-json', help='导入 canonical JSON（旧分库字段忽略）')
    p.add_argument('--in', dest='inp', required=True)
    p = sub.add_parser('query', help='只读 SQL 查询 canonical 数据库')
    p.add_argument('--sql', required=True)
    p = sub.add_parser('active', help='切换当前 active 账号（同时写 config）')
    p.add_argument('--account', required=True)
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    cmd = args.cmd
    if cmd in ('info', 'list', 'show', 'verify', 'query') and not MASTER_PATH.exists():
        if cmd in ('show', 'query'):
            print('数据库尚未创建: %s' % MASTER_PATH, file=sys.stderr)
            return 2
        if cmd == 'verify':
            print(json.dumps({'ok': False, 'exists': False, 'databases': []}, ensure_ascii=False, indent=1))
            return 1
        print(json.dumps({'exists': False, 'master': str(MASTER_PATH), 'accounts': 0, 'groups': 0},
                         ensure_ascii=False, indent=1))
        return 0
    try:
        if cmd == 'init':
            ensure_master()
            m = _master()
            try:
                m.execute("DELETE FROM meta WHERE key IN ('legacy_import_disabled','legacy_sources_hash','legacy_device_state_version')")
                m.commit()
            finally:
                m.close()
            report = check_consistency(fix=True, import_legacy=True)
            print('canonical 数据库: %s' % MASTER_PATH)
            print('账号: %d 个，分组: %d 个' % (report['accounts'], report['groups']))
            return 0
        if cmd == 'info':
            report = check_consistency(fix=False, import_legacy=False)
            print(json.dumps({'master': str(MASTER_PATH), 'summary': report,
                              'groups': list_groups()}, ensure_ascii=False, indent=1))
            return 0 if report.get('ok') else 1
        if cmd == 'verify':
            try:
                result = verify_all()
            except Exception as e:
                print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False, indent=1))
                return 1
            print(json.dumps(result, ensure_ascii=False, indent=1))
            return 0 if result.get('ok') else 1
        if cmd == 'reconcile':
            report = check_consistency(fix=True, import_legacy=False)
            groups = reconcile_groups()
            print(json.dumps({'report': report, 'groups': groups}, ensure_ascii=False, indent=1))
            return 0 if (report.get('ok') and groups.get('ok')) else 1
        if cmd == 'check':
            report = check_consistency(fix=True, import_legacy=bool(getattr(args, 'import_legacy', False)))
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 0 if report.get('ok') else 1
        if cmd == 'list':
            rows = enumerate_accounts()
            from . import privacy
            use_mask = getattr(args, 'mask', False)
            print('%-6s %-14s %-12s %-30s %s' % ('active', 'status', '别名', 'openid', 'userid'))
            print('-' * 100)
            for r in rows:
                oid = r.get('openid') or ''
                uid = r.get('userid') or ''
                shown_oid = privacy.mask_text(oid) if use_mask else oid
                shown_uid = privacy.mask_text(uid) if use_mask else uid
                print('%-6s %-14s %-12s %-30s %s' % (r.get('active', 0), r.get('status') or 'active',
                                                      r.get('alias') or '(无别名)', shown_oid, shown_uid))
            print('共 %d 个 active 账号' % len(rows))
            return 0
        if cmd == 'show':
            data = show_account(args.account)
            if getattr(args, 'mask', False):
                data = _mask_identity(data)
            print(json.dumps(data, ensure_ascii=False, indent=1))
            return 0
        if cmd == 'set':
            fields = _parse_fields(args.field)
            if not fields:
                print('至少一个 --field key=value', file=sys.stderr)
                return 2
            print(json.dumps(set_account(args.account, fields), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'delete':
            if args.all:
                if not args.yes:
                    if not sys.stdin.isatty():
                        print('删除 canonical 数据库需要显式 --yes（非交互模式）', file=sys.stderr)
                        return 2
                    try:
                        answer = input('确认删除 canonical 数据库（不可恢复）？输入 YES: ')
                    except (EOFError, OSError):
                        answer = ''
                    if answer.strip() != 'YES':
                        print('已取消。')
                        return 0
                print(json.dumps(delete_all_databases(backup=not getattr(args, 'no_backup', False)),
                                 ensure_ascii=False, indent=1))
                return 0
            if not args.account:
                print('用法错误（sportrun db delete）: 缺少必需参数: --account（或使用 --all）', file=sys.stderr)
                print('输入 help db 查看用法，或 help 查看命令列表。', file=sys.stderr)
                return 2
            print(json.dumps(delete_account(args.account), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'backup':
            print(json.dumps(backup_database(args.out or None), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'export':
            export_data('master', args.out)
            print('已导出 canonical 数据库 -> %s' % args.out)
            return 0
        if cmd == 'import-json':
            result = import_data(args.inp)
            print(json.dumps(result, ensure_ascii=False, indent=1))
            report = result.get('report') or {}
            return 0 if report.get('ok') else 1
        if cmd == 'query':
            if not args.sql.strip().lower().startswith(('select', 'pragma', 'with', 'explain')):
                print('query 仅允许只读 SQL（SELECT/PRAGMA/WITH/EXPLAIN）', file=sys.stderr)
                return 2
            conn = _read_master()
            try:
                conn.execute('PRAGMA query_only=ON')
                rows = [dict(r) for r in conn.execute(args.sql).fetchall()]
            finally:
                conn.close()
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        if cmd == 'active':
            row = switch_account(args.account)
            print('已激活: %s (%s)' % (row.get('alias') or row['openid'], row.get('userid') or ''))
            return 0
    except Exception as e:
        print('[db] 失败: %s' % e, file=sys.stderr)
        return 1
    return 2


if __name__ == '__main__':
    sys.exit(main())
