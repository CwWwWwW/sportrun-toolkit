#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""账号数据库系统：一个主库 + 若干独立分库（SQLite）。

- 主库：data/db/master.sqlite3，首次运行自动创建，不自动删除；
- 分库：data/db/accounts/sub-*.sqlite3，每个账号自动建库，也可由用户手动创建（可重命名）；
- 主库汇总所有分库的账号/状态/跑步记录，主键去重；分库之间账号不重复（账号归属唯一）；
- 支持增删改查、转移、创建/重命名分库、导出/导入、启动一致性检查。

本模块只依赖标准库 sqlite3，数据库文件可直接迁移/备份。
"""
import argparse
import json
import os
import sqlite3
import sys
import uuid
from datetime import date, datetime
from pathlib import Path

from .paths import ROOT

DB_DIR = Path(os.environ.get('SPORTRUN_DB_DIR') or (ROOT / 'data' / 'db'))
MASTER_PATH = DB_DIR / 'master.sqlite3'
SUBS_DIR = DB_DIR / 'accounts'
SCHEMA_VERSION = '1'
ACCOUNT_FIELDS = ('openid', 'userid', 'school_id', 'alias', 'created_date', 'created_at',
                  'updated_at', 'active', 'note', 'subdb', 'extra')


def _now():
    return datetime.now().isoformat(timespec='seconds')


def _today():
    return date.today().isoformat()


def _mkdirs():
    DB_DIR.mkdir(parents=True, exist_ok=True)
    SUBS_DIR.mkdir(parents=True, exist_ok=True)


def _connect(path, is_master=False):
    path = Path(path)
    _mkdirs() if path.parent == DB_DIR else path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute('PRAGMA journal_mode=WAL')
    except Exception:
        pass
    _init_schema(conn, is_master)
    return conn


def _init_schema(conn, is_master=False):
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE IF NOT EXISTS accounts (
        openid TEXT PRIMARY KEY,
        userid TEXT NOT NULL DEFAULT '',
        school_id TEXT NOT NULL DEFAULT '',
        alias TEXT NOT NULL DEFAULT '',
        created_date TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT '',
        active INTEGER NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '',
        subdb TEXT NOT NULL DEFAULT '',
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
    ''')
    for table, col, ddl in (
            ('accounts', 'enabled', 'INTEGER NOT NULL DEFAULT 1'),
            ('runs', 'status', "TEXT NOT NULL DEFAULT 'ok'"),
            ('runs', 'attribution', "TEXT NOT NULL DEFAULT 'direct'"),
            ('runs', 'artifact_path', "TEXT NOT NULL DEFAULT ''"),
    ):
        cols = {r[1] for r in conn.execute('PRAGMA table_info(%s)' % table)}
        if col not in cols:
            conn.execute('ALTER TABLE %s ADD COLUMN %s %s' % (table, col, ddl))
    conn.commit()
    if is_master:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS subdbs (
            name TEXT PRIMARY KEY,
            path TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT ''
        );
        CREATE TABLE IF NOT EXISTS tombstones (
            openid TEXT PRIMARY KEY,
            deleted_at TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT ''
        );
        ''')
    row = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
    if not row:
        conn.execute("INSERT INTO meta(key,value) VALUES('schema_version',?)", (SCHEMA_VERSION,))
    conn.commit()


def ensure_master():
    _mkdirs()
    conn = _connect(MASTER_PATH, is_master=True)
    conn.close()
    return MASTER_PATH


def _master():
    ensure_master()
    return _connect(MASTER_PATH, is_master=True)


def list_subdbs():
    conn = _master()
    try:
        rows = [dict(r) for r in conn.execute('SELECT name,path,created_at,note FROM subdbs ORDER BY name')]
    finally:
        conn.close()
    return rows


def get_subdb(name):
    conn = _master()
    try:
        row = conn.execute('SELECT name,path,created_at,note FROM subdbs WHERE name=?', (name,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _maybe_auto_subdb(alias='', openid=''):
    base = (alias or ('acct-' + (openid or '')[-6:]) or 'account').strip()
    base = ''.join(ch if ch.isalnum() or ch in '-_' else '-' for ch in base) or 'account'
    name = base
    idx = 1
    while get_subdb(name):
        idx += 1
        name = '%s-%d' % (base, idx)
    return create_subdb(name, note='自动创建')


def create_subdb(name, note=''):
    name = (name or '').strip()
    if not name:
        raise ValueError('分库名不能为空')
    if get_subdb(name):
        raise ValueError('分库名已存在: %s' % name)
    _mkdirs()
    path = SUBS_DIR / ('sub-%s.sqlite3' % uuid.uuid4().hex[:12])
    conn = _connect(path, is_master=False)
    try:
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('subdb_name',?)", (name,))
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('created_at',?)", (_now(),))
        conn.commit()
    finally:
        conn.close()
    m = _master()
    try:
        m.execute('INSERT INTO subdbs(name,path,created_at,note) VALUES(?,?,?,?)',
                  (name, str(path), _now(), note))
        m.commit()
    finally:
        m.close()
    return {'name': name, 'path': str(path), 'created_at': _now(), 'note': note}


def rename_subdb(old, new):
    new = (new or '').strip()
    if not new:
        raise ValueError('新分库名不能为空')
    row = get_subdb(old)
    if not row:
        raise ValueError('分库不存在: %s' % old)
    if new != old and get_subdb(new):
        raise ValueError('分库名已存在: %s' % new)
    m = _master()
    try:
        m.execute('UPDATE subdbs SET name=? WHERE name=?', (new, old))
        m.execute('UPDATE accounts SET subdb=? WHERE subdb=?', (new, old))
        m.commit()
    finally:
        m.close()
    conn = _connect(row['path'])
    try:
        conn.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('subdb_name',?)", (new,))
        conn.execute('UPDATE accounts SET subdb=?', (new,))
        conn.commit()
    finally:
        conn.close()
    return {'old': old, 'new': new, 'path': row['path']}


def _owner_of(openid):
    m = _master()
    try:
        row = m.execute('SELECT subdb FROM accounts WHERE openid=?', (openid,)).fetchone()
        return row['subdb'] if row else ''
    finally:
        m.close()


def _sub_conn(name):
    row = get_subdb(name)
    if not row:
        raise ValueError('分库不存在: %s' % name)
    return _connect(row['path'])


def _account_row(conn, openid):
    row = conn.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
    return dict(row) if row else None


def _upsert_account(conn, data, subdb):
    now = _now()
    openid = data['openid']
    existing = conn.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
    if existing:
        fields = []
        vals = []
        for key in ('userid', 'school_id', 'alias', 'note', 'active', 'enabled', 'extra', 'created_date'):
            if key in data:
                fields.append('%s=?' % key)
                vals.append(data[key])
        fields.append('updated_at=?')
        vals.append(now)
        fields.append('subdb=?')
        vals.append(subdb)
        vals.append(openid)
        conn.execute('UPDATE accounts SET %s WHERE openid=?' % ','.join(fields), vals)
    else:
        conn.execute('''INSERT INTO accounts(openid,userid,school_id,alias,created_date,created_at,
                        updated_at,active,enabled,note,subdb,extra) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                     (openid, data.get('userid', ''), data.get('school_id', ''), data.get('alias', ''),
                      data.get('created_date') or _today(), data.get('created_at') or now, now,
                      int(data.get('active') or 0), int(data.get('enabled', 1)), data.get('note', ''), subdb,
                      data.get('extra') if isinstance(data.get('extra'), str)
                      else json.dumps(data.get('extra') or {}, ensure_ascii=False)))
    conn.commit()
    return _account_row(conn, openid)


def _mirror_account(m, row, subdb):
    _upsert_account(m, dict(row, subdb=subdb), subdb)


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


def ensure_account(openid, userid='', school_id='', alias='', note='', active=None,
                   subdb=None, source='auto', resurrect=True):
    """确保账号存在；新账号自动创建独立分库并写入主库。resurrect=False 时跳过已删除账号。"""
    if not openid:
        raise ValueError('openid 不能为空')
    if '*' in str(openid) or '...' in str(openid):
        raise ValueError('openid 是打码/占位值，拒绝写入数据库: %s' % openid)
    if userid and '*' in str(userid):
        raise ValueError('userid 是打码值，拒绝写入数据库: %s' % userid)
    if _tombstoned(openid):
        if not resurrect:
            return {'created': False, 'skipped': True, 'tombstoned': True, 'openid': openid}
        _clear_tombstone(openid)
    m = _master()
    try:
        existing = m.execute('SELECT subdb FROM accounts WHERE openid=?', (openid,)).fetchone()
    finally:
        m.close()
    if existing and existing['subdb']:
        name = existing['subdb']
        row = get_subdb(name)
        if row and Path(row['path']).exists():
            _sync_existing(name, openid, userid, school_id, alias, note, active)
            return {'created': False, 'subdb': name, 'openid': openid}
    if not subdb:
        info = _maybe_auto_subdb(alias, openid)
        subdb = info['name']
    if not get_subdb(subdb):
        create_subdb(subdb, note='系统自动创建')
    conn = _sub_conn(subdb)
    try:
        data = {'openid': openid, 'userid': userid, 'school_id': school_id, 'alias': alias,
                'created_date': _today(), 'active': int(active or 0), 'enabled': 1, 'note': note,
                'subdb': subdb, 'created_at': _now(), 'extra': {'source': source}}
        row = _upsert_account(conn, data, subdb)
        if active is not None:
            conn.execute('UPDATE accounts SET active=0')
            conn.execute('UPDATE accounts SET active=? WHERE openid=?', (1 if active else 0, openid))
            conn.commit()
        status_conn = conn
        status_conn.execute('INSERT OR IGNORE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                            (openid, 'enabled', '1', _now()))
        status_conn.commit()
        m = _master()
        try:
            if active:
                m.execute('UPDATE accounts SET active=0')
            _mirror_account(m, dict(row, subdb=subdb), subdb)
            m.commit()
        finally:
            m.close()
    finally:
        conn.close()
    if active:
        try:
            set_active(openid)
        except Exception:
            pass
    return {'created': True, 'subdb': subdb, 'openid': openid}


def _sync_existing(name, openid, userid='', school_id='', alias='', note='', active=None):
    conn = _sub_conn(name)
    try:
        data = {'openid': openid}
        for k, v in (('userid', userid), ('school_id', school_id), ('alias', alias), ('note', note)):
            if v:
                data[k] = v
        row = _upsert_account(conn, data, name)
        if active is not None:
            conn.execute('UPDATE accounts SET active=? WHERE openid=?', (1 if active else 0, openid))
            conn.commit()
            row = _account_row(conn, openid)
        m = _master()
        try:
            _mirror_account(m, dict(row, subdb=name), name)
            m.commit()
        finally:
            m.close()
    finally:
        conn.close()


def set_account(openid, fields):
    """修改账号字段或状态；fields 支持 status.xxx 与普通账号列。"""
    name = _owner_of(openid)
    if not name:
        for row in list_accounts('master'):
            if openid in (row.get('alias'), row.get('userid')):
                openid = row['openid']
                name = row.get('subdb') or _owner_of(openid)
                break
    if not name:
        raise ValueError('账号不存在: %s' % openid)
    conn = _sub_conn(name)
    try:
        acc_cols = {'userid', 'school_id', 'alias', 'note', 'active', 'enabled', 'created_date', 'extra'}
        changed = []
        for key, value in fields.items():
            if key.startswith('status.'):
                sk = key[len('status.'):]
                conn.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                             (openid, sk, str(value), _now()))
                changed.append(key)
            elif key in acc_cols:
                if key == 'extra' and not isinstance(value, str):
                    value = json.dumps(value, ensure_ascii=False)
                if key == 'active' and int(value):
                    conn.execute('UPDATE accounts SET active=0')
                conn.execute('UPDATE accounts SET %s=?, updated_at=? WHERE openid=?' % key,
                             (value, _now(), openid))
                changed.append(key)
            else:
                raise ValueError('不支持的字段: %s' % key)
        conn.commit()
        row = _account_row(conn, openid)
        m = _master()
        try:
            _mirror_account(m, dict(row, subdb=name), name)
            for key in changed:
                if key.startswith('status.'):
                    sk = key[len('status.'):]
                    srow = conn.execute('SELECT value FROM status WHERE openid=? AND key=?', (openid, sk)).fetchone()
                    m.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                              (openid, sk, srow['value'] if srow else '', _now()))
            m.commit()
        finally:
            m.close()
    finally:
        conn.close()
    if fields.get('active') and int(fields.get('active')) == 1:
        try:
            set_active(openid)
        except Exception:
            pass
    return {'openid': openid, 'subdb': name, 'changed': changed}


def set_status(openid, key, value):
    return set_account(openid, {'status.' + key: value})


def add_run(openid, kind, run_date=None, detail_id='', mileage=0.0, ts=0.0, extra=None):
    name = _owner_of(openid)
    if not name:
        info = ensure_account(openid, resurrect=False)
        if info.get('skipped'):
            return {}
        name = _owner_of(openid)
    run_date = run_date or _today()
    conn = _sub_conn(name)
    try:
        conn.execute('''INSERT OR REPLACE INTO runs(openid,kind,date,detail_id,mileage,ts,extra)
                        VALUES(?,?,?,?,?,?,?)''',
                     (openid, kind, run_date, detail_id, float(mileage or 0), float(ts or 0),
                      json.dumps(extra or {}, ensure_ascii=False)))
        conn.commit()
        row = conn.execute('SELECT * FROM runs WHERE openid=? AND kind=? AND date=? AND detail_id=?',
                           (openid, kind, run_date, detail_id)).fetchone()
        m = _master()
        try:
            m.execute('''INSERT OR REPLACE INTO runs(openid,kind,date,detail_id,mileage,ts,extra)
                         VALUES(?,?,?,?,?,?,?)''',
                      (openid, kind, run_date, detail_id, float(mileage or 0), float(ts or 0),
                       json.dumps(extra or {}, ensure_ascii=False)))
            m.commit()
        finally:
            m.close()
        return dict(row) if row else {}
    finally:
        conn.close()


def set_daily(openid, date_str, kind, detail_id='', mileage=0.0, ts=0.0, status='ok',
              verified_via='local', error_code='', error_msg=''):
    # 写入/更新账号某日某任务状态（主库+分库）
    name = _owner_of(openid)
    if not name:
        info = ensure_account(openid, resurrect=False)
        if info.get('skipped'):
            return {}
        name = _owner_of(openid)
    if not name:
        raise ValueError('账号不存在: %s' % openid)
    values = (openid, date_str, kind, detail_id, float(mileage or 0), float(ts or 0),
              status, verified_via, error_code, error_msg, _now())
    sql = ('INSERT OR REPLACE INTO account_daily(openid,date,kind,detail_id,mileage,ts,status,'
           'verified_via,error_code,error_msg,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)')
    conn = _sub_conn(name)
    try:
        conn.execute(sql, values)
        conn.commit()
    finally:
        conn.close()
    m = _master()
    try:
        m.execute(sql, values)
        for key, value in (('today_%s' % kind, detail_id), ('today_%s_date' % kind, date_str)):
            m.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                      (openid, key, value, _now()))
        m.commit()
    finally:
        m.close()
    return {'openid': openid, 'date': date_str, 'kind': kind, 'detail_id': detail_id, 'status': status}


def today_done(openid, date_str=None):
    date_str = date_str or _today()
    name = _owner_of(openid)
    if not name:
        return {}
    conn = _sub_conn(name)
    try:
        rows = conn.execute('SELECT kind,detail_id,status FROM account_daily WHERE openid=? AND date=?',
                            (openid, date_str)).fetchall()
        return {r['kind']: {'detailId': r['detail_id'], 'status': r['status']} for r in rows}
    finally:
        conn.close()


def add_artifact(path, detail_id='', openid='', attribution='unknown', kind='run'):
    import hashlib
    path = Path(path)
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except Exception:
        digest = ''
    conn = _master()
    try:
        conn.execute('INSERT OR REPLACE INTO artifacts(path,sha256,kind,detail_id,openid,attribution,created_at) '
                     'VALUES(?,?,?,?,?,?,?)',
                     (str(path), digest, kind, detail_id, openid, attribution, _now()))
        conn.commit()
    finally:
        conn.close()
    return {'path': str(path), 'openid': openid, 'attribution': attribution}

def set_active(openid):
    ensure_master()
    m = _master()
    try:
        row = m.execute('SELECT subdb FROM accounts WHERE openid=?', (openid,)).fetchone()
        if not row:
            raise ValueError('账号不存在: %s' % openid)
        subs = [r['name'] for r in m.execute('SELECT name FROM subdbs')]
        m.execute('UPDATE accounts SET active=0')
        m.execute('UPDATE accounts SET active=1, updated_at=? WHERE openid=?', (_now(), openid))
        m.commit()
    finally:
        m.close()
    for sub in subs:
        try:
            conn = _sub_conn(sub)
            try:
                conn.execute('UPDATE accounts SET active=0')
                conn.execute('UPDATE accounts SET active=1, updated_at=? WHERE openid=?', (_now(), openid))
                conn.commit()
            finally:
                conn.close()
        except Exception:
            continue
    return {'active': openid}


def switch_account(account):
    """切换当前账号：原子写 config、accounts.json、DB active，并保持 schoolId 一致。"""
    row = show_account(account, 'master')['account']
    cfg_path = ROOT / 'config/sportrun.json'
    try:
        cfg = json.loads(cfg_path.read_text(encoding='utf-8')) if cfg_path.exists() else {}
    except Exception:
        cfg = {}
    cfg['openid'] = row['openid']
    cfg['userid'] = row.get('userid', '')
    if row.get('school_id'):
        cfg['schoolId'] = row['school_id']
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cfg_path.with_name(cfg_path.name + '.tmp')
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, cfg_path)
    try:
        apt = ROOT / 'config/accounts.json'
        if apt.exists():
            data = json.loads(apt.read_text(encoding='utf-8'))
            for name, acc in (data.get('accounts') or {}).items():
                if acc.get('openid') == row['openid']:
                    data['active'] = name
                    break
            tmp = apt.with_name(apt.name + '.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(tmp, apt)
    except Exception:
        pass
    set_active(row['openid'])
    try:
        from . import privacy
        privacy.harden_config(cfg_path)
    except Exception:
        pass
    return row


def clear_active():
    """清除所有库的 active 标记（恢复“原账号不存在”状态）。"""
    ensure_master()
    m = _master()
    try:
        subs = [r['name'] for r in m.execute('SELECT name FROM subdbs')]
        m.execute('UPDATE accounts SET active=0')
        m.commit()
    finally:
        m.close()
    for name in subs:
        try:
            c = _sub_conn(name)
            try:
                c.execute('UPDATE accounts SET active=0')
                c.commit()
            finally:
                c.close()
        except Exception:
            pass
    return {'active': ''}


def list_accounts(db='master'):
    if db == 'master':
        m = _master()
        try:
            rows = [dict(r) for r in m.execute('SELECT * FROM accounts ORDER BY subdb, alias, openid')]
        finally:
            m.close()
        return rows
    conn = _sub_conn(db)
    try:
        return [dict(r) for r in conn.execute('SELECT * FROM accounts ORDER BY alias, openid')]
    finally:
        conn.close()


def show_account(account, db='master'):
    rows = list_accounts(db)
    row = next((r for r in rows if r['openid'] == account or r.get('alias') == account or r.get('userid') == account), None)
    if not row:
        raise ValueError('账号不存在: %s' % account)
    openid = row['openid']
    try:
        row['extra'] = json.loads(row.get('extra') or '{}')
    except Exception:
        pass
    subdb = row.get('subdb') or db
    conn = _sub_conn(subdb) if subdb != 'master' else _master()
    try:
        status = {r['key']: r['value'] for r in conn.execute('SELECT key,value FROM status WHERE openid=?', (openid,))
              if not r['key'].startswith('today_') and not (r['key'] == 'last_skip_reason' and r['value'] == 'done_today')}
        runs = [dict(r) for r in conn.execute('SELECT * FROM runs WHERE openid=? ORDER BY date DESC, id DESC LIMIT 50', (openid,))]
    finally:
        conn.close()
    return {'account': row, 'status': status, 'runs': runs}


def delete_account(account, db='master', delete_empty_subdb=False):
    row = show_account(account, db)['account']
    openid = row['openid']
    subdb = row.get('subdb')
    if not subdb:
        raise ValueError('无法确定账号所属分库')
    conn = _sub_conn(subdb)
    try:
        conn.execute('DELETE FROM accounts WHERE openid=?', (openid,))
        conn.execute('DELETE FROM status WHERE openid=?', (openid,))
        conn.execute('DELETE FROM runs WHERE openid=?', (openid,))
        conn.execute('DELETE FROM account_daily WHERE openid=?', (openid,))
        conn.execute('DELETE FROM artifacts WHERE openid=?', (openid,))
        conn.commit()
        remaining = conn.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c']
    finally:
        conn.close()
    m = _master()
    try:
        m.execute('DELETE FROM accounts WHERE openid=?', (openid,))
        m.execute('DELETE FROM status WHERE openid=?', (openid,))
        m.execute('DELETE FROM runs WHERE openid=?', (openid,))
        m.execute('DELETE FROM account_daily WHERE openid=?', (openid,))
        m.execute('DELETE FROM artifacts WHERE openid=?', (openid,))
        m.execute('INSERT OR REPLACE INTO tombstones(openid,deleted_at,reason) VALUES(?,?,?)',
                  (openid, _now(), 'delete_account'))
        m.commit()
    finally:
        m.close()
    if delete_empty_subdb and remaining == 0:
        info = get_subdb(subdb)
        if info:
            try:
                Path(info['path']).unlink(missing_ok=True)
            except Exception:
                pass
            m = _master()
            m.execute('DELETE FROM subdbs WHERE name=?', (subdb,))
            m.commit()
            m.close()
    return {'deleted': openid, 'subdb': subdb}


def transfer_account(account, src, dst, fields=None):
    # 把账号从 src 分库转移到 dst；fields 可指定要复制的账号列/状态/runs（默认全部）
    if src == dst:
        raise ValueError('源和目标是同一个分库')
    if not get_subdb(dst):
        raise ValueError('目标分库不存在: %s' % dst)
    field_set = set(fields or [])
    con_s = _sub_conn(src)
    try:
        row = _account_row(con_s, account)
        if not row:
            rows = con_s.execute('SELECT * FROM accounts').fetchall()
            row = next((dict(r) for r in rows if r['alias'] == account or r['userid'] == account), None)
        if not row:
            raise ValueError('源分库中不存在账号: %s' % account)
        openid = row['openid']
        status = [dict(r) for r in con_s.execute('SELECT * FROM status WHERE openid=?', (openid,))]
        runs = [dict(r) for r in con_s.execute('SELECT * FROM runs WHERE openid=?', (openid,))]
        daily = [dict(r) for r in con_s.execute('SELECT * FROM account_daily WHERE openid=?', (openid,))]
    finally:
        con_s.close()
    if _owner_of(openid) != src:
        raise ValueError('账号不属于源分库: %s' % src)
    con_d = _sub_conn(dst)
    try:
        if _account_row(con_d, openid):
            raise ValueError('目标分库已存在同账号: %s' % openid)
        was_active = int(row.get('active') or 0)
        data = dict(row, subdb=dst, active=was_active)
        if field_set:
            for key in list(data):
                if key not in ('openid', 'userid', 'subdb') and key not in field_set:
                    if key in ('alias', 'note', 'extra'):
                        data[key] = ''
                    elif key == 'enabled':
                        data[key] = 1
                    elif key == 'active':
                        data[key] = 0
        _upsert_account(con_d, data, dst)
        for st in status:
            if field_set and st['key'] not in field_set and ('status.' + st['key']) not in field_set:
                continue
            con_d.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                          (openid, st['key'], st['value'], st['updated_at']))
        if not field_set or 'runs' in field_set:
            for run in runs:
                con_d.execute('INSERT OR REPLACE INTO runs(openid,kind,date,detail_id,mileage,ts,extra) '
                              'VALUES(?,?,?,?,?,?,?)',
                              (openid, run['kind'], run['date'], run['detail_id'], run['mileage'],
                               run['ts'], run['extra']))
            for d in daily:
                con_d.execute('INSERT OR REPLACE INTO account_daily(openid,date,kind,detail_id,mileage,ts,status,'
                              'verified_via,error_code,error_msg,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                              (openid, d['date'], d['kind'], d['detail_id'], d['mileage'], d['ts'],
                               d['status'], d['verified_via'], d['error_code'], d['error_msg'], d['updated_at']))
        con_d.commit()
    finally:
        con_d.close()
    con_s = _sub_conn(src)
    try:
        con_s.execute('DELETE FROM accounts WHERE openid=?', (openid,))
        con_s.execute('DELETE FROM status WHERE openid=?', (openid,))
        if not field_set or 'runs' in field_set:
            con_s.execute('DELETE FROM runs WHERE openid=?', (openid,))
            con_s.execute('DELETE FROM account_daily WHERE openid=?', (openid,))
        con_s.commit()
    finally:
        con_s.close()
    m = _master()
    try:
        _upsert_account(m, dict(row, subdb=dst), dst)
        m.commit()
    finally:
        m.close()
    if was_active:
        try:
            set_active(openid)
        except Exception:
            pass
    return {'moved': openid, 'from': src, 'to': dst, 'fields': sorted(field_set) if field_set else 'all'}


def _dump_conn(conn):
    return {
        'meta': {r['key']: r['value'] for r in conn.execute('SELECT key,value FROM meta')},
        'accounts': [dict(r) for r in conn.execute('SELECT * FROM accounts')],
        'status': [dict(r) for r in conn.execute('SELECT * FROM status')],
        'runs': [dict(r) for r in conn.execute('SELECT * FROM runs')],
        'account_daily': [dict(r) for r in conn.execute('SELECT * FROM account_daily')],
        'artifacts': [dict(r) for r in conn.execute('SELECT * FROM artifacts')],
        'legacy_orphans': [dict(r) for r in conn.execute('SELECT * FROM legacy_orphans')],
    }


def _insert_status_rows(conn, rows):
    for st in rows or []:
        conn.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                     (st['openid'], st['key'], st.get('value', ''), st.get('updated_at', '')))


def _insert_run_rows(conn, rows):
    for run in rows or []:
        conn.execute('INSERT OR REPLACE INTO runs(openid,kind,date,detail_id,mileage,ts,extra) '
                     'VALUES(?,?,?,?,?,?,?)',
                     (run['openid'], run['kind'], run['date'], run.get('detail_id', ''),
                      run.get('mileage', 0), run.get('ts', 0), run.get('extra', '{}')))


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
        conn.execute('INSERT INTO legacy_orphans(source_path,detail_id,run_date,reason,payload,created_at) '
                     'VALUES(?,?,?,?,?,?)',
                     (o.get('source_path', ''), o.get('detail_id', ''), o.get('run_date', ''),
                      o.get('reason', ''), o.get('payload', '{}'), o.get('created_at', '')))


def export_data(db='master', out=None):
    result = {'format': 'sportrun-db', 'schema_version': SCHEMA_VERSION,
              'exported_at': _now(), 'master': None, 'subdbs': []}
    if db == 'master':
        m = _master()
        try:
            result['master'] = _dump_conn(m)
            result['master']['subdbs'] = [dict(r) for r in m.execute(
                'SELECT name,path,created_at,note FROM subdbs')]
            result['master']['tombstones'] = [dict(r) for r in m.execute(
                'SELECT openid,deleted_at,reason FROM tombstones')]
            subs = [dict(r) for r in m.execute('SELECT name,path,created_at,note FROM subdbs')]
        finally:
            m.close()
        for sub in subs:
            if not Path(sub['path']).exists():
                result.setdefault('errors', []).append('分库文件缺失: %s' % sub['name'])
                continue
            conn = _connect(sub['path'])
            try:
                result['subdbs'].append({'name': sub['name'], 'created_at': sub['created_at'],
                                         'note': sub['note'], 'data': _dump_conn(conn)})
            finally:
                conn.close()
    else:
        conn = _sub_conn(db)
        try:
            result['subdb'] = {'name': db, 'data': _dump_conn(conn)}
        finally:
            conn.close()
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return result


def import_data(path):
    bundle = json.loads(Path(path).read_text(encoding='utf-8'))
    if bundle.get('format') != 'sportrun-db':
        raise ValueError('不是 sportrun 数据库导出文件')
    sub_entries = bundle.get('subdbs') or []
    if bundle.get('subdb'):
        sub_entries = [bundle['subdb']]
    imported = []
    for sub in sub_entries:
        base = (sub.get('name') or 'imported').strip()
        name = base
        if get_subdb(name):
            # 幂等合并：同名分库已存在时复用，不再创建 name-2/name-3
            pass
        else:
            create_subdb(name, note=sub.get('note', ''))
        data = sub.get('data') or {}
        conn = _sub_conn(name)
        try:
            for acc in data.get('accounts', []):
                if acc.get('openid'):
                    _upsert_account(conn, dict(acc, subdb=name), name)
                    imported.append(acc['openid'])
            _insert_status_rows(conn, data.get('status'))
            _insert_run_rows(conn, data.get('runs'))
            _insert_daily_rows(conn, data.get('account_daily'))
            _insert_artifact_rows(conn, data.get('artifacts'))
            _insert_orphan_rows(conn, data.get('legacy_orphans'))
            conn.commit()
        finally:
            conn.close()
    master = bundle.get('master') or {}
    master_accounts = master.get('accounts') or []
    subs_exported = master.get('subdbs') or []
    if not subs_exported and sub_entries:
        subs_exported = [{'name': s.get('name')} for s in sub_entries]
    m = _master()
    try:
        uniq = []
        seen = set()
        for acc in master_accounts:
            if acc.get('openid') and acc['openid'] not in seen:
                seen.add(acc['openid'])
                uniq.append(acc)
        master_accounts = uniq
        for acc in master_accounts:
            openid = acc['openid']
            subdb = acc.get('subdb') or ''
            if not subdb or not get_subdb(subdb):
                # 找该 openid 实际所在分库；找不到则用现有一个或新建
                subdb = _owner_of(openid) or ''
                if not subdb:
                    target = next((s.get('name') for s in subs_exported
                                   if any(a.get('openid') == openid for a in
                                          (next((x.get('data') or {} for x in sub_entries
                                                 if x.get('name') == s.get('name')), {})).get('accounts', []))), '')
                    if target and get_subdb(target):
                        subdb = target
                    else:
                        subdb = _maybe_auto_subdb(acc.get('alias', ''), openid)['name']
            if get_subdb(subdb):
                conn = _sub_conn(subdb)
                try:
                    if not _account_row(conn, openid):
                        _upsert_account(conn, dict(acc, subdb=subdb), subdb)
                        _insert_status_rows(conn, [s for s in master.get('status', []) if s.get('openid') == openid])
                        _insert_run_rows(conn, [r for r in master.get('runs', []) if r.get('openid') == openid])
                        _insert_daily_rows(conn, [d for d in master.get('account_daily', []) if d.get('openid') == openid])
                    conn.commit()
                finally:
                    conn.close()
            _upsert_account(m, dict(acc, subdb=subdb), subdb)
        _insert_status_rows(m, master.get('status'))
        _insert_run_rows(m, master.get('runs'))
        _insert_daily_rows(m, master.get('account_daily'))
        _insert_artifact_rows(m, master.get('artifacts'))
        _insert_orphan_rows(m, master.get('legacy_orphans'))
        for t in master.get('tombstones', []):
            m.execute('INSERT OR REPLACE INTO tombstones(openid,deleted_at,reason) VALUES(?,?,?)',
                      (t.get('openid'), t.get('deleted_at', ''), t.get('reason', '')))
        m.commit()
    finally:
        m.close()
    report = check_consistency(fix=True, import_legacy=False)
    return {'imported': sorted(set(imported)), 'count': len(set(imported)), 'report': report}


def _purge_today_status():
    # v0.3.1: 不再把“今日已完成”写入 status；历史键只清理，不新增
    m = _master()
    subs = []
    try:
        m.execute("DELETE FROM status WHERE key LIKE 'today_%' OR (key='last_skip_reason' AND value='done_today')")
        m.commit()
        subs = [dict(r) for r in m.execute('SELECT name,path FROM subdbs')]
    finally:
        m.close()
    for sub in subs:
        if not Path(sub['path']).exists():
            continue
        try:
            conn = _connect(sub['path'])
            try:
                conn.execute("DELETE FROM status WHERE key LIKE 'today_%' OR (key='last_skip_reason' AND value='done_today')")
                conn.commit()
            finally:
                conn.close()
        except Exception:
            continue


def check_consistency(fix=True, import_legacy=True):
    """启动/手动一致性检查：主库汇总所有分库账号，且无重复。"""
    report = {'ok': True, 'fixed': [], 'warnings': [], 'subdbs': 0, 'accounts': 0}
    ensure_master()
    if fix:
        _purge_today_status()
    m = _master()
    try:
        subs = [dict(r) for r in m.execute('SELECT name,path FROM subdbs')]
    finally:
        m.close()
    known_paths = {s['path'] for s in subs}
    for path in sorted(SUBS_DIR.glob('sub-*.sqlite3')):
        if str(path) in known_paths:
            continue
        conn = _connect(path)
        try:
            meta = {r['key']: r['value'] for r in conn.execute('SELECT key,value FROM meta')}
            name = meta.get('subdb_name') or ('imported-' + path.stem[-6:])
        finally:
            conn.close()
        if fix:
            try:
                create_subdb(name, note='启动检查发现未登记分库')
            except ValueError:
                report['warnings'].append('分库文件未登记且自动登记失败: %s' % path)
            else:
                report['fixed'].append('登记分库 %s' % name)
        else:
            report['warnings'].append('分库文件未登记: %s' % path)
    subs = list_subdbs()
    report['subdbs'] = len(subs)
    owners = {}
    for sub in subs:
        path = Path(sub['path'])
        if not path.exists():
            report['warnings'].append('分库文件缺失: %s' % sub['name'])
            continue
        try:
            conn = _connect(path)
        except Exception as e:
            report['warnings'].append('分库无法打开: %s (%s)' % (sub['name'], e))
            continue
        try:
            rows = [dict(r) for r in conn.execute('SELECT * FROM accounts')]
            for row in rows:
                openid = row['openid']
                if not row.get('subdb'):
                    conn.execute('UPDATE accounts SET subdb=? WHERE openid=?', (sub['name'], openid))
                    conn.commit()
                if openid in owners and owners[openid] != sub['name']:
                    report['warnings'].append('账号重复出现在多个分库: %s (%s / %s)' % (openid, owners[openid], sub['name']))
                    continue
                owners[openid] = sub['name']
                if fix:
                    m = _master()
                    try:
                        existing = m.execute('SELECT * FROM accounts WHERE openid=?', (openid,)).fetchone()
                        if not existing:
                            m.execute('''INSERT OR REPLACE INTO accounts(openid,userid,school_id,alias,created_date,
                                         created_at,updated_at,active,enabled,note,subdb,extra)
                                         VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                                      (openid, row.get('userid', ''), row.get('school_id', ''),
                                       row.get('alias', ''), row.get('created_date', ''), row.get('created_at', ''),
                                       row.get('updated_at', ''), row.get('active', 0),
                                       row.get('enabled', 1), row.get('note', ''),
                                       sub['name'], row.get('extra', '{}')))
                            report['fixed'].append('主库补录账号 %s' % openid)
                        else:
                            if existing['subdb'] != sub['name']:
                                report['warnings'].append('主库账号归属与分库不一致: %s' % openid)
                            m.execute('''UPDATE accounts SET userid=?,school_id=?,alias=?,note=?,enabled=?,subdb=?,
                                         extra=?,updated_at=? WHERE openid=?''',
                                      (row.get('userid', ''), row.get('school_id', ''), row.get('alias', ''),
                                       row.get('note', ''), row.get('enabled', 1), sub['name'],
                                       row.get('extra', '{}'), row.get('updated_at', ''), openid))
                        for st in conn.execute('SELECT * FROM status'):
                            m.execute('INSERT OR REPLACE INTO status(openid,key,value,updated_at) VALUES(?,?,?,?)',
                                      (st['openid'], st['key'], st['value'], st['updated_at']))
                        for run in conn.execute('SELECT * FROM runs'):
                            ex = m.execute('SELECT id FROM runs WHERE openid=? AND kind=? AND date=? AND detail_id=?',
                                           (run['openid'], run['kind'], run['date'], run['detail_id'])).fetchone()
                            if ex:
                                m.execute('UPDATE runs SET mileage=?,ts=?,extra=? WHERE id=?',
                                          (run['mileage'], run['ts'], run['extra'], ex['id']))
                            else:
                                m.execute('INSERT INTO runs(openid,kind,date,detail_id,mileage,ts,extra) '
                                          'VALUES(?,?,?,?,?,?,?)',
                                          (run['openid'], run['kind'], run['date'], run['detail_id'],
                                           run['mileage'], run['ts'], run['extra']))
                        for daily in conn.execute('SELECT * FROM account_daily'):
                            m.execute('INSERT OR REPLACE INTO account_daily(openid,date,kind,detail_id,mileage,ts,'
                                      'status,verified_via,error_code,error_msg,updated_at) '
                                      'VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                                      (daily['openid'], daily['date'], daily['kind'], daily['detail_id'],
                                       daily['mileage'], daily['ts'], daily['status'], daily['verified_via'],
                                       daily['error_code'], daily['error_msg'], daily['updated_at']))
                        m.commit()
                    finally:
                        m.close()
        finally:
            conn.close()
    try:
        m = _master()
        master_openids = {r['openid'] for r in m.execute('SELECT openid FROM accounts')}
        m.close()
        ghosts = master_openids - set(owners)
        if ghosts:
            report['warnings'].append('主库存在分库中找不到的账号: %d 个' % len(ghosts))
    except Exception as e:
        report['warnings'].append('主库账号校验失败: %s' % e)
    report['accounts'] = len(owners)
    if import_legacy:
        report['legacy'] = _import_legacy()
        subs_after = list_subdbs()
        report['subdbs'] = len(subs_after)
        m = _master()
        try:
            report['accounts'] = m.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c']
        finally:
            m.close()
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
        m.execute('INSERT INTO legacy_orphans(source_path,detail_id,run_date,reason,payload,created_at) '
                  'VALUES(?,?,?,?,?,?)',
                  (str(source), detail_id, run_date, reason,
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
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return out
    for name, acc in (data.get('accounts') or {}).items():
        note = str(acc.get('note') or '')
        if acc.get('openid') and (name.startswith('previous-') or '自动同步切换前' in note):
            out.append(dict(acc, name=name))
    return out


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


def _import_legacy():
    # 一次性/增量迁移：config + accounts.json + 今日 state + legacy state + run artifact
    source_hash = _legacy_sources_hash()
    m = _master()
    try:
        disabled = m.execute("SELECT value FROM meta WHERE key='legacy_import_disabled'").fetchone()
        done = m.execute("SELECT value FROM meta WHERE key='legacy_sources_hash'").fetchone()
    finally:
        m.close()
    if disabled and str(disabled['value']) == '1':
        return {'skipped': True, 'reason': 'legacy import disabled after database delete'}
    if done and done['value'] == source_hash:
        return {'skipped': True, 'reason': 'sources unchanged'}
    out = {'accounts_json': 0, 'config_account': False, 'state_runs': 0,
           'artifacts': 0, 'orphans': 0}
    accounts_path = ROOT / 'config/accounts.json'
    accounts_data = {}
    if accounts_path.exists():
        try:
            accounts_data = json.loads(accounts_path.read_text(encoding='utf-8'))
            accounts = accounts_data.get('accounts') or {}
            for name, acc in accounts.items():
                if acc.get('openid') and not _owner_of(acc['openid']) and not _tombstoned(acc['openid']):
                    ensure_account(acc['openid'], acc.get('userid', ''), acc.get('schoolId', ''),
                                   name, acc.get('note', ''), source='accounts.json', resurrect=False)
                    out['accounts_json'] += 1
            if accounts_data.get('active'):
                acc = accounts.get(accounts_data['active'])
                if acc and acc.get('openid') and _owner_of(acc['openid']):
                    set_active(acc['openid'])
        except Exception as e:
            out['error_accounts'] = str(e)
    cfg_path = ROOT / 'config/sportrun.json'
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
            openid = cfg.get('openid')
            if openid and not _tombstoned(openid):
                created = ensure_account(openid, cfg.get('userid', ''), cfg.get('schoolId', ''),
                                         '', '', active=True, source='config', resurrect=False)
                out['config_account'] = bool(created)
                if not created.get('skipped'):
                    set_active(openid)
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
                except Exception as e:
                    _add_orphan(f, detail, run_date, 'legacy import failed: %s' % e, st)
                    out['orphans'] += 1
            else:
                _add_orphan(f, detail, run_date, 'legacy state unattributed', st)
                out['orphans'] += 1
    # 未被 legacy state 引用的 artifact 也尽量归因
    imported_details = set()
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
            except Exception as e:
                _add_orphan(af, detail, art.get('date', ''), 'artifact import failed: %s' % e, art)
                out['orphans'] += 1
        elif detail:
            _add_orphan(af, detail, art.get('date', ''), 'artifact unattributed', art)
            out['orphans'] += 1
    m = _master()
    try:
        m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_sources_hash',?)", (source_hash,))
        m.commit()
    finally:
        m.close()
    return out


def read_owner(openid):
    if not MASTER_PATH.exists():
        return ''
    conn = sqlite3.connect('file:%s?mode=ro' % MASTER_PATH.as_posix(), uri=True, timeout=5)
    try:
        row = conn.execute('SELECT subdb FROM accounts WHERE openid=?', (openid,)).fetchone()
        return row[0] if row else ''
    except Exception:
        return ''
    finally:
        conn.close()


def read_snapshot():
    # 只读快照：不建库、不写任何东西
    if not MASTER_PATH.exists():
        return {'exists': False, 'master': str(MASTER_PATH), 'subdbs': 0, 'accounts': 0,
                'runs': 0, 'warnings': ['主库尚未创建']}
    conn = sqlite3.connect('file:%s?mode=ro' % MASTER_PATH.as_posix(), uri=True, timeout=5)
    try:
        conn.row_factory = sqlite3.Row
        accounts = conn.execute('SELECT COUNT(*) c FROM accounts').fetchone()['c']
        subdbs = conn.execute('SELECT COUNT(*) c FROM subdbs').fetchone()['c']
        runs = conn.execute('SELECT COUNT(*) c FROM runs').fetchone()['c']
        daily = conn.execute('SELECT COUNT(*) c FROM account_daily').fetchone()['c']
        warnings = []
        multi_active = conn.execute('SELECT COUNT(*) c FROM accounts WHERE active=1').fetchone()['c']
        if multi_active > 1:
            warnings.append('主库存在多个 active 账号: %d' % multi_active)
        sub_rows = [dict(r) for r in conn.execute('SELECT name,path FROM subdbs')]
        for sub in sub_rows:
            if not Path(sub['path']).exists():
                warnings.append('分库文件缺失: %s' % sub['name'])
        missing = [r['openid'] for r in conn.execute(
            'SELECT a.openid FROM accounts a LEFT JOIN subdbs s ON s.name=a.subdb WHERE s.name IS NULL')]
        if missing:
            warnings.append('主库账号归属分库不存在: %d 个' % len(missing))
        return {'exists': True, 'master': str(MASTER_PATH), 'subdbs': subdbs, 'accounts': accounts,
                'runs': runs, 'daily': daily, 'warnings': warnings,
                'duplicate_openids': [], 'active_count': multi_active}
    finally:
        conn.close()


def startup_check(verbose=False, apply=True):
    try:
        if not apply:
            snap = read_snapshot()
            return {'ok': not snap.get('warnings'), 'readonly': True,
                    'warnings': snap.get('warnings', []), 'subdbs': snap.get('subdbs', 0),
                    'accounts': snap.get('accounts', 0), 'legacy': {'skipped': True}}
        report = check_consistency(fix=True, import_legacy=True)
        if verbose:
            print('[db] 主库: %s' % MASTER_PATH)
            print('[db] 分库: %d，账号: %d' % (report['subdbs'], report['accounts']))
            for item in report.get('warnings', []):
                print('[db][警告] %s' % item)
        return report
    except Exception as e:
        if verbose:
            print('[db][警告] 数据库检查失败: %s' % e)
        return {'ok': False, 'error': str(e)}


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
        stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S')
        out = ROOT / 'data/db-backups' / ('db-%s.json' % stamp)
    else:
        out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    export_data('master', out)
    return {'backup': str(out), 'exists': out.exists(),
            'size': out.stat().st_size if out.exists() else 0}


def _backup_delete_files(paths):
    """删除前复制所有将被删除的 DB 文件（含未登记分库），返回备份目录。"""
    import datetime as _dt
    import shutil
    stamp = _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dest_dir = ROOT / 'data/db-backups' / ('delete-%s' % stamp)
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
    """删除主库和全部分库：先备份，再移入 trash，全部移动成功后才提交。"""
    ensure_master()
    m = _master()
    try:
        subs = [dict(r) for r in m.execute('SELECT name,path FROM subdbs')]
    finally:
        m.close()
    paths = [MASTER_PATH] + [Path(x['path']) for x in subs]
    paths += list(SUBS_DIR.glob('sub-*.sqlite3'))
    paths = list(dict.fromkeys(str(Path(x)) for x in paths))
    backup_path = ''
    backup_json = ''
    if backup:
        try:
            backup_json = backup_database()['backup']
            backup_path = _backup_delete_files(paths)
        except Exception as e:
            raise ValueError('自动备份失败，取消删除: %s' % e)
    import datetime as _dt
    trash = ROOT / 'data/db-backups' / ('trash-%s' % _dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    trash.mkdir(parents=True, exist_ok=True)
    moved = []
    targets = []
    try:
        for path in paths:
            for suffix in ('', '-wal', '-shm'):
                src = Path(str(path) + suffix)
                if not src.exists():
                    continue
                dest = trash / (src.name + ('-%d' % len(moved)))
                src.replace(dest)
                moved.append((dest, src))
                targets.append(str(src))
        ensure_master()
        m = _master()
        try:
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_import_disabled','1')")
            m.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('legacy_sources_hash',?)",
                      (_legacy_sources_hash(),))
            m.commit()
        finally:
            m.close()
    except Exception as e:
        for dest, src in reversed(moved):
            try:
                dest.replace(src)
            except Exception:
                pass
        try:
            if trash.exists():
                import shutil
                shutil.rmtree(trash)
        except Exception:
            pass
        raise RuntimeError('数据库删除失败，已回滚: %s' % e)
    try:
        import shutil
        shutil.rmtree(trash)
    except Exception:
        pass
    return {'deleted': sorted(targets), 'master': str(MASTER_PATH), 'backup': backup_path,
            'backup_json': backup_json, 'accounts': 0, 'subdbs': 0}


def verify_all():
    """对主库/分库执行 PRAGMA integrity_check，返回可读结果。"""
    ensure_master()
    m = _master()
    try:
        subs = [dict(r) for r in m.execute('SELECT name,path FROM subdbs')]
    finally:
        m.close()
    dbs = [('master', MASTER_PATH)] + [(x['name'], Path(x['path'])) for x in subs]
    out = {'ok': True, 'databases': []}
    for name, path in dbs:
        one = {'name': name, 'path': str(path), 'exists': path.exists(), 'ok': False}
        if path.exists():
            try:
                conn = sqlite3.connect('file:%s?mode=ro' % path.as_posix(), uri=True, timeout=5)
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
    ap = argparse.ArgumentParser(prog='sportrun db', description='账号数据库管理（主库+分库）')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('init', help='创建主库/目录')
    sub.add_parser('info', help='查看主库与分库概览')
    sub.add_parser('check', help='一致性检查并修复主库汇总')
    sub.add_parser('verify', help='PRAGMA integrity_check 校验主库/全部分库')
    p = sub.add_parser('list', help='列出账号')
    p.add_argument('--db', default='master')
    p.add_argument('--show-secret', action='store_true', help='兼容旧参数：显示完整 openid（默认已完整，--mask 优先）')
    p.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整；与 --show-secret 同给时以本参数为准）')
    p = sub.add_parser('subdbs', help='列出分库')
    p = sub.add_parser('show', help='查看账号详情/状态/记录')
    p.add_argument('--account', required=True)
    p.add_argument('--db', default='master')
    p.add_argument('--mask', action='store_true', help='打码显示 openid/userid（默认完整）')
    p = sub.add_parser('create', help='创建分库')
    p.add_argument('--name', required=True)
    p.add_argument('--note', default='')
    p = sub.add_parser('rename', help='重命名分库（显示名，文件不移动）')
    p.add_argument('--old', required=True)
    p.add_argument('--new', required=True)
    p = sub.add_parser('set', help='修改账号一项或多项数据')
    p.add_argument('--account', required=True)
    p.add_argument('--db', default='master')
    p.add_argument('--field', action='append', default=[], help='key=value，可多次；status.xxx 修改状态')
    p = sub.add_parser('delete', help='删除账号；--all 删除整个数据库')
    p.add_argument('--account', default='', help='要删除的账号；--all 时不需要')
    p.add_argument('--db', default='master')
    p.add_argument('--delete-empty-subdb', action='store_true')
    p.add_argument('--all', action='store_true', help='删除整个数据库（主库+全部分库，需 --yes 或交互确认）')
    p.add_argument('--yes', action='store_true', help='跳过删除整个数据库的确认')
    p.add_argument('--no-backup', action='store_true', help='删除前不做 JSON 自动备份（危险）')
    p = sub.add_parser('transfer', help='把账号从一个分库转移到另一个分库')
    p.add_argument('--account', required=True)
    p.add_argument('--from', dest='src', required=True)
    p.add_argument('--to', dest='dst', required=True)
    p.add_argument('--field', action='append', default=[], help='只转移指定字段/status.xxx/runs，可多次')
    p = sub.add_parser('import', help='从 master/其他分库导入账号（转移）')
    p.add_argument('--from', dest='src', default='master')
    p.add_argument('--to', dest='dst', required=True)
    p.add_argument('--account', required=True, help='账号 openid/别名，多个用逗号分隔')
    p.add_argument('--no-prompt', action='store_true')
    p = sub.add_parser('backup', help='导出一致性数据库备份 JSON')
    p.add_argument('--out', default='')
    p = sub.add_parser('export', help='导出数据库为 JSON（可迁移）')
    p.add_argument('--db', default='master')
    p.add_argument('--out', required=True)
    p = sub.add_parser('import-json', help='从导出 JSON 导入')
    p.add_argument('--in', dest='inp', required=True)
    p = sub.add_parser('query', help='在指定库执行只读 SQL 查询')
    p.add_argument('--db', default='master')
    p.add_argument('--sql', required=True)
    p = sub.add_parser('active', help='设置当前激活账号（同时写 config）')
    p.add_argument('--account', required=True)
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    cmd = args.cmd
    try:
        if cmd == 'init':
            ensure_master()
            m = _master()
            try:
                m.execute("DELETE FROM meta WHERE key IN ('legacy_import_disabled','legacy_sources_hash')")
                m.commit()
            finally:
                m.close()
            report = check_consistency(fix=True)
            print('主库: %s' % MASTER_PATH)
            print('分库: %d 个，账号: %d 个' % (report['subdbs'], report['accounts']))
            return 0
        if cmd == 'info':
            report = check_consistency(fix=True)
            subs = list_subdbs()
            print(json.dumps({'master': str(MASTER_PATH), 'subdbs': subs, 'summary': report},
                             ensure_ascii=False, indent=1))
            return 0 if report.get('ok') else 0
        if cmd == 'verify':
            try:
                result = verify_all()
            except Exception as e:
                print(json.dumps({'ok': False, 'error': str(e)}, ensure_ascii=False, indent=1))
                return 1
            print(json.dumps(result, ensure_ascii=False, indent=1))
            return 0 if result.get('ok') else 1
        if cmd == 'check':
            report = check_consistency(fix=True)
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 0 if report.get('ok') else 1
        if cmd == 'list':
            rows = list_accounts(args.db)
            from . import privacy
            use_mask = getattr(args, 'mask', False)
            print('%-6s %-14s %-12s %-30s %s' % ('active', '别名', '分库', 'openid', 'userid'))
            print('-' * 92)
            for r in rows:
                oid = r.get('openid') or ''
                uid = r.get('userid') or ''
                shown_oid = privacy.mask_text(oid) if use_mask else oid
                shown_uid = privacy.mask_text(uid) if use_mask else uid
                print('%-6s %-14s %-12s %-30s %s' % (r.get('active', 0), r.get('alias') or '(无别名)',
                                                      r.get('subdb'), shown_oid, shown_uid))
            print('共 %d 个账号' % len(rows))
            return 0
        if cmd == 'subdbs':
            for subdb in list_subdbs():
                print('%-24s %s' % (subdb['name'], subdb['path']))
            return 0
        if cmd == 'show':
            data = show_account(args.account, args.db)
            if getattr(args, 'mask', False):
                data = _mask_identity(data)
            print(json.dumps(data, ensure_ascii=False, indent=1))
            return 0
        if cmd == 'create':
            info = create_subdb(args.name, args.note)
            print(json.dumps(info, ensure_ascii=False, indent=1))
            return 0
        if cmd == 'rename':
            print(json.dumps(rename_subdb(args.old, args.new), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'set':
            fields = _parse_fields(args.field)
            if not fields:
                print('至少一个 --field key=value')
                return 2
            print(json.dumps(set_account(args.account, fields), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'delete':
            if getattr(args, 'all', False):
                if not args.yes:
                    if not sys.stdin.isatty():
                        print('删除整个数据库需要显式 --yes（非交互模式）', file=sys.stderr)
                        return 2
                    try:
                        answer = input('确认删除整个数据库（主库+全部分库，不可恢复）？输入 YES: ')
                    except (EOFError, OSError):
                        answer = ''
                    if answer.strip() != 'YES':
                        print('已取消。')
                        return 0
                print(json.dumps(delete_all_databases(backup=not getattr(args, 'no_backup', False)),
                                 ensure_ascii=False, indent=1))
                return 0
            if not args.account:
                print('用法错误（sportrun db delete）: 缺少必需参数: --account（或使用 --all 删除整个数据库）',
                      file=sys.stderr)
                print('输入 help db 查看用法，或 help 查看命令列表。', file=sys.stderr)
                return 2
            print(json.dumps(delete_account(args.account, args.db, args.delete_empty_subdb),
                             ensure_ascii=False, indent=1))
            return 0
        if cmd == 'transfer':
            print(json.dumps(transfer_account(args.account, args.src, args.dst, args.field), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'import':
            names = _csv(args.account)
            moved = []
            for account in names:
                owner = _owner_of(account) or _owner_of(
                    next((r['openid'] for r in list_accounts(args.src)
                          if r.get('openid') == account or r.get('alias') == account), account))
                if not owner:
                    print('未找到账号: %s' % account)
                    continue
                src = owner if args.src == 'master' else args.src
                if src == args.dst:
                    print('账号已在目标库: %s' % account)
                    continue
                info = transfer_account(account, src, args.dst)
                moved.append(info)
                print('已转移 %s: %s -> %s' % (info['moved'], info['from'], info['to']))
            if moved and not args.no_prompt:
                try:
                    import_more = input('检测到 %d 个账号已导入。是否立即遍历执行这些账号的跑步任务？[y/N]: ' % len(moved)).strip().lower()
                except (EOFError, OSError):
                    import_more = ''
                if import_more in ('y', 'yes'):
                    from . import multirun
                    return multirun.main(['--accounts', ','.join(m['moved'] for m in moved)])
            return 0
        if cmd == 'backup':
            print(json.dumps(backup_database(args.out or None), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'export':
            data = export_data(args.db, args.out)
            print('已导出 %s -> %s（分库 %d 个）' % (args.db, args.out, len(data.get('subdbs', []))))
            return 0
        if cmd == 'import-json':
            print(json.dumps(import_data(args.inp), ensure_ascii=False, indent=1))
            return 0
        if cmd == 'query':
            if not args.sql.strip().lower().startswith(('select', 'pragma', 'with', 'explain')):
                print('query 仅允许只读 SQL（SELECT/PRAGMA/WITH/EXPLAIN）；修改请用 set', file=sys.stderr)
                return 2
            conn = _master() if args.db == 'master' else _sub_conn(args.db)
            try:
                conn.execute('PRAGMA query_only=ON')
                cur = conn.execute(args.sql)
                rows = [dict(r) for r in cur.fetchall()]
            finally:
                conn.close()
            print(json.dumps(rows, ensure_ascii=False, indent=1))
            return 0
        if cmd == 'active':
            row = switch_account(args.account)
            print('已激活: %s (%s)' % (row.get('alias') or row['openid'], row.get('subdb')))
            return 0
    except Exception as e:
        print('[db] 失败: %s' % e, file=sys.stderr)
        return 1
    return 2


if __name__ == '__main__':
    sys.exit(main())
