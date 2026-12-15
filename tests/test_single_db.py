import json
import sqlite3

import pytest

from sportrun import db, multirun


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    monkeypatch.setattr(multirun, 'CFG_PATH', tmp_path / 'config' / 'sportrun.json')
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    db.ensure_master()
    return tmp_path


def test_single_db_schema_layout(env):
    assert db.MASTER_PATH.exists()
    assert not (env / 'db' / 'accounts').exists()
    conn = db._master()
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'accounts' in tables and 'account_groups' in tables and 'group_members' in tables
        assert 'subdbs' not in tables
        cols = {r[1] for r in conn.execute('PRAGMA table_info(accounts)')}
        assert 'openid' in cols and 'status' in cols and 'subdb' not in cols
        version = conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        assert int(version) >= 3
    finally:
        conn.close()


def test_register_identity_rules(env):
    base = {'openid': 'oriSINGLE00000000000000001', 'userid': '20250101000000000001'}
    assert db.register_account(base)['created'] is True
    assert db.register_account(base)['created'] is False
    assert len(db.list_accounts()) == 1
    with pytest.raises(ValueError):
        db.register_account({'openid': 'ori0****', 'userid': 'x'})
    conflict = db.register_account({'openid': base['openid'], 'userid': 'DIFFERENT'})
    assert conflict['conflict'] == 'userid_mismatch'
    assert db.get_account(base['openid'])['userid'] == base['userid']
    db.register_account({'openid': 'oriSINGLE00000000000000002', 'userid': 'SAME'})
    db.register_account({'openid': 'oriSINGLE00000000000000003', 'userid': 'SAME'})
    assert len(db.list_accounts()) == 3
    db.register_account({'openid': 'oriSINGLE00000000000000004', 'userid': 'U4', 'alias': 'dup'})
    with pytest.raises(ValueError):
        db.register_account({'openid': 'oriSINGLE00000000000000005', 'userid': 'U5', 'alias': 'dup'})


def test_group_crud_and_membership(env):
    a, b = 'oriSINGLE00000000000000010', 'oriSINGLE00000000000000011'
    db.register_account({'openid': a, 'userid': 'U10'})
    db.register_account({'openid': b, 'userid': 'U11'})
    db.create_group('morning')
    db.create_group('evening')
    assert db.add_account_to_group(a, 'morning')['added'] is True
    assert db.add_account_to_group(a, 'morning')['added'] is False
    assert db.add_account_to_group(a, 'evening')['added'] is True
    assert {m['group_name'] for m in db.group_memberships(a)} >= {'morning', 'evening'}
    db.move_account(a, 'evening', 'default')
    assert 'evening' not in {m['group_name'] for m in db.group_memberships(a)}
    db.remove_account_from_group(a, 'morning')
    assert {m['group_name'] for m in db.group_memberships(a)} == {'default'}
    db.delete_group('morning')
    assert db.get_account(a) is not None
    db.delete_account(b)
    assert db.register_account({'openid': b, 'userid': 'U11'})['conflict'] == 'tombstoned'
    assert db.get_account(b) is None


def test_canonical_enumeration_groups_and_archive(env):
    for idx, name in enumerate(('A', 'B', 'C', 'D')):
        db.register_account({'openid': 'oriSINGLE0000000000000002%d' % idx, 'userid': 'U2%d' % idx})
    a, b, c, d = ('oriSINGLE0000000000000002%d' % i for i in range(4))
    db.create_group('morning')
    db.create_group('evening')
    for openid in (a, c):
        db.add_account_to_group(openid, 'morning')
    for openid in (b, c):
        db.add_account_to_group(openid, 'evening')
    all_ids = [r['openid'] for r in db.enumerate_accounts()]
    assert all_ids == sorted([a, b, c, d])
    assert {r['openid'] for r in db.enumerate_accounts('morning')} == {a, c}
    assert {r['openid'] for r in db.enumerate_accounts('evening')} == {b, c}
    with pytest.raises(ValueError):
        db.enumerate_accounts('missing-group')
    db.set_daily(a, '2026-01-01', 'health', 'old', 1.52, 1)
    db.set_status(a, 'today_health', 'done')
    assert a in {r['openid'] for r in db.enumerate_accounts('morning')}
    db.archive_account(a)
    assert a not in {r['openid'] for r in db.enumerate_accounts('morning')}
    assert a in {r['openid'] for r in db.enumerate_accounts('morning', include_archived=True)}
    with pytest.raises(ValueError):
        db.switch_account(a)
    db.archive_account(a, archived=False)
    assert a in {r['openid'] for r in db.enumerate_accounts('morning')}


def test_export_import_roundtrip_and_old_bundle(env):
    openid = 'oriSINGLE00000000000000030'
    db.register_account({'openid': openid, 'userid': 'U30'})
    db.create_group('g')
    db.add_account_to_group(openid, 'g')
    db.record_server_feedback(openid, 'health', '0000005', 'done', 'd30', attempt_ts=1)
    bundle = env / 'bundle.json'
    db.export_data('master', bundle)
    data = json.loads(bundle.read_text(encoding='utf-8'))
    assert int(data['schema_version']) >= 3 and 'subdbs' not in data
    db.delete_all_databases(backup=False)
    result = db.import_data(bundle)
    assert result['count'] == 1
    assert 'g' in {m['group_name'] for m in db.group_memberships(openid)}
    assert db.list_server_feedback(openid)[0]['retcode'] == '0000005'
    old = env / 'old.json'
    old.write_text(json.dumps({'format': 'sportrun-db', 'schema_version': 2,
                               'master': {'accounts': [{'openid': 'oriSINGLE00000000000000031',
                                                        'userid': 'U31', 'subdb': 'x'}]},
                               'subdbs': [{'name': 'x', 'data': {'accounts': []}}]}),
                   encoding='utf-8')
    r = db.import_data(old)
    assert r['count'] == 1
    assert r['warnings']
    assert 'default' in {m['group_name'] for m in db.group_memberships('oriSINGLE00000000000000031')}
    future = env / 'future.json'
    future.write_text(json.dumps({'format': 'sportrun-db', 'schema_version': 999, 'master': {}}),
                      encoding='utf-8')
    with pytest.raises(ValueError):
        db.import_data(future)


def test_delete_all_single_file_and_readonly_no_create(env):
    openid = 'oriSINGLE00000000000000040'
    db.register_account({'openid': openid, 'userid': 'U40'})
    legacy = env / 'db' / 'accounts' / 'sub-legacy.sqlite3'
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_bytes(b'legacy')
    result = db.delete_all_databases(backup=True)
    assert result['deleted']
    assert legacy.exists()
    assert db.MASTER_PATH.exists()
    assert db.list_accounts() == []
    empty = env / 'empty-db'
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(db, 'DB_DIR', empty)
    monkeypatch.setattr(db, 'MASTER_PATH', empty / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', env / 'empty-backups')
    assert db.main(['list']) == 0
    assert not db.MASTER_PATH.exists()
    monkeypatch.undo()


def test_v2_migration_backup_and_master_preserved(env, monkeypatch):
    # 重新构造一个 v2 主库（accounts 有 subdb 列 + subdbs 表）
    tmp = env / 'v2'
    monkeypatch.setattr(db, 'DB_DIR', tmp)
    monkeypatch.setattr(db, 'MASTER_PATH', tmp / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', env / 'v2-backups')
    tmp.mkdir()
    conn = sqlite3.connect(str(db.MASTER_PATH))
    conn.executescript('''
        CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE accounts(openid TEXT PRIMARY KEY, userid TEXT, school_id TEXT, alias TEXT,
          created_date TEXT, created_at TEXT, updated_at TEXT, active INTEGER DEFAULT 0,
          enabled INTEGER DEFAULT 1, note TEXT, subdb TEXT, extra TEXT);
        CREATE TABLE subdbs(name TEXT PRIMARY KEY, path TEXT);
        CREATE TABLE account_groups(name TEXT PRIMARY KEY, note TEXT, created_at TEXT, updated_at TEXT, is_default INTEGER DEFAULT 0);
        CREATE TABLE group_members(group_name TEXT, openid TEXT, added_at TEXT, source TEXT, PRIMARY KEY(group_name,openid));
        CREATE TABLE tombstones(openid TEXT PRIMARY KEY, deleted_at TEXT, reason TEXT);
    ''')
    conn.execute("INSERT INTO meta VALUES('schema_version','2')")
    conn.execute("INSERT INTO meta VALUES('groups_migrated','1')")
    conn.execute("INSERT INTO accounts(openid,userid,alias,subdb,extra) VALUES(?,?,?,?,?)",
                 ('oriSINGLE00000000000000050', 'U50', 'old', 'x', '{}'))
    conn.execute("INSERT INTO account_groups VALUES('default','', '', '',1)")
    conn.execute("INSERT INTO group_members VALUES('default','oriSINGLE00000000000000050','','migration')")
    conn.commit(); conn.close()
    legacy = tmp / 'accounts' / 'sub-old.sqlite3'
    legacy.parent.mkdir()
    legacy.write_bytes(b'old')
    db.ensure_master()
    assert db.get_account('oriSINGLE00000000000000050')['alias'] == 'old'
    conn = db._master()
    try:
        assert 'subdbs' not in {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'subdb' not in {r[1] for r in conn.execute('PRAGMA table_info(accounts)')}
    finally:
        conn.close()
    assert list(db.BACKUP_DIR.glob('pre-single-db-v3-*.sqlite3'))
    assert legacy.exists()


def test_feedback_leading_zero_and_no_fabrication(env):
    openid = 'oriSINGLE00000000000000060'
    db.register_account({'openid': openid, 'userid': 'U60'})
    db.record_server_feedback(openid, 'health', '0000005', 'done', 'd60', attempt_ts=1)
    assert db.list_server_feedback(openid)[0]['retcode'] == '0000005'
    assert db.today_done(openid) == {}


def test_membership_and_archive_survive_reopen(env):
    openid = 'oriSINGLE00000000000000070'
    db.register_account({'openid': openid, 'userid': 'U70'})
    db.remove_account_from_group(openid, 'default')
    db.archive_account(openid)
    db.ensure_master()
    assert db.group_memberships(openid) == []
    assert db.get_account(openid)['status'] == 'archived'
    assert openid not in {r['openid'] for r in db.enumerate_accounts()}
    db.archive_account(openid, archived=False)
    db.ensure_master()
    assert db.get_account(openid)['status'] == 'active'


def test_register_does_not_create_physical_subdb_dir(env):
    db.register_account({'openid': 'oriSINGLE00000000000000071', 'userid': 'U71'})
    assert not (env / 'db' / 'accounts').exists()


def test_default_group_cannot_be_deleted(env):
    with pytest.raises(ValueError):
        db.delete_group('default')


def test_active_pointer_unique_after_switch(env):
    a = 'oriSINGLE00000000000000072'
    b = 'oriSINGLE00000000000000073'
    db.register_account({'openid': a, 'userid': 'U72'})
    db.register_account({'openid': b, 'userid': 'U73'})
    db.set_active(a)
    db.set_active(b)
    rows = {r['openid']: r['active'] for r in db.list_accounts()}
    assert rows[a] == 0 and rows[b] == 1


def test_migration_backup_once(env, monkeypatch):
    # 当前 env 已是 v3；再次 ensure 不应重复备份
    before = list(db.BACKUP_DIR.glob('pre-single-db-v3-*.sqlite3'))
    db.ensure_master()
    db.ensure_master()
    after = list(db.BACKUP_DIR.glob('pre-single-db-v3-*.sqlite3'))
    assert len(after) == len(before)


def test_enumerate_missing_db_is_read_only(env, monkeypatch):
    empty = env / 'missing-db'
    monkeypatch.setattr(db, 'DB_DIR', empty)
    monkeypatch.setattr(db, 'MASTER_PATH', empty / 'master.sqlite3')
    monkeypatch.setattr(db, 'BACKUP_DIR', env / 'missing-backups')
    assert db.enumerate_accounts() == []
    assert not db.MASTER_PATH.exists()


def test_archived_account_not_resurrected_by_register(env):
    openid = 'oriSINGLE00000000000000074'
    db.register_account({'openid': openid, 'userid': 'U74'})
    db.archive_account(openid)
    result = db.register_account({'openid': openid, 'userid': 'U74'})
    assert result['ok'] is False and result['conflict'] == 'archived'
    assert db.get_account(openid)['status'] == 'archived'
