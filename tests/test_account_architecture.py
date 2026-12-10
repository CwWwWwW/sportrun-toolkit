from pathlib import Path

import pytest

from sportrun import accounts, credentials, db, groups, multirun


@pytest.fixture
def arch(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    db.ensure_master()
    return tmp_path


def test_register_new_account_and_row_fields(arch):
    res = db.register_account({'openid': 'oriARCH000000000000000001',
                               'userid': '20250101000000000001',
                               'schoolId': 'SH001005', 'alias': 'arch-a'}, source='test')
    assert res['ok'] and res['created']
    row = db.get_account('oriARCH000000000000000001')
    assert row['userid'] == '20250101000000000001'
    assert row['school_id'] == 'SH001005'
    assert row['alias'] == 'arch-a'
    assert db.list_group_accounts('default')[0]['openid'] == row['openid']


def test_register_same_openid_idempotent_and_sources(arch):
    data = {'openid': 'oriARCH000000000000000002', 'userid': '20250101000000000002'}
    one = db.register_account(data, source='source-a')
    two = db.register_account(data, source='source-b')
    assert one['created'] and not two['created']
    assert len(db.list_accounts()) == 1
    assert len(db.list_group_accounts('default')) == 1


def test_invalid_openid_rejected(arch):
    for bad in ('', 'ori0****', 'short', 'ori ARCH 0001'):
        with pytest.raises(ValueError):
            db.register_account({'openid': bad, 'userid': '20250101000000000003'})


def test_conflicting_userid_not_overwritten(arch):
    openid = 'oriARCH000000000000000003'
    db.register_account({'openid': openid, 'userid': '20250101000000000003'})
    res = db.register_account({'openid': openid, 'userid': 'DIFFERENT-USERID'})
    assert res['conflict'] == 'userid_mismatch'
    assert db.get_account(openid)['userid'] == '20250101000000000003'


def test_userid_is_not_primary_key(arch):
    db.register_account({'openid': 'oriARCH000000000000000004', 'userid': 'SAME-USERID'})
    db.register_account({'openid': 'oriARCH000000000000000005', 'userid': 'SAME-USERID'})
    assert len(db.list_accounts()) == 2


def test_group_create_import_move_remove_delete(arch):
    db.register_account({'openid': 'oriARCH000000000000000006', 'userid': 'U6'})
    db.create_group('g1')
    db.create_group('g2')
    assert db.get_group('g1')['members'] == 0 if 'members' in db.get_group('g1') else True
    assert db.add_account_to_group('oriARCH000000000000000006', 'g1')['added'] is True
    assert db.add_account_to_group('oriARCH000000000000000006', 'g1')['added'] is False
    imp = db.import_accounts_to_group('master', 'g2')
    assert imp['added'] == 1
    assert {m['group_name'] for m in db.group_memberships('oriARCH000000000000000006')} >= {'default', 'g1', 'g2'}
    db.move_account('oriARCH000000000000000006', 'default', 'g2')
    names = {m['group_name'] for m in db.group_memberships('oriARCH000000000000000006')}
    assert 'default' not in names and 'g1' in names and 'g2' in names
    db.remove_account_from_group('oriARCH000000000000000006', 'g1')
    assert db.get_account('oriARCH000000000000000006') is not None
    db.delete_group('g2')
    assert db.get_account('oriARCH000000000000000006') is not None
    assert db.get_group('default')


def test_repeat_import_idempotent(arch):
    db.register_account({'openid': 'oriARCH000000000000000007', 'userid': 'U7'})
    db.create_group('g')
    one = db.import_accounts_to_group('master', 'g')
    two = db.import_accounts_to_group('master', 'g')
    assert one['added'] == 1 and two['added'] == 0
    assert len(db.list_group_accounts('g')) == 1


def test_deleted_account_not_resurrected_by_stale_group(arch):
    openid = 'oriARCH000000000000000008'
    db.register_account({'openid': openid, 'userid': 'U8'})
    db.delete_account(openid)
    assert db.register_account({'openid': openid, 'userid': 'U8'})['conflict'] == 'tombstoned'
    assert db.get_account(openid) is None
    assert all(r['openid'] != openid for r in db.list_group_accounts('default'))


def test_reconcile_idempotent(arch):
    db.register_account({'openid': 'oriARCH000000000000000009', 'userid': 'U9'})
    first = db.reconcile_groups()
    second = db.reconcile_groups()
    assert first == second and first['ok'] is True
    assert len(db.list_group_accounts('default')) == 1


def test_local_completion_history_cannot_gate_multirun(arch, monkeypatch, capsys):
    openid = 'oriARCH000000000000000010'
    db.register_account({'openid': openid, 'userid': 'U10', 'alias': 'stale'})
    db.set_daily(openid, '2026-01-01', 'health', 'old-detail', 1.52, 1)
    db.set_status(openid, 'today_health', 'done')
    called = []
    monkeypatch.setattr(multirun, '_batch_lock', lambda: object())
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snapshot: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    rc = multirun.main(['run', '--task', 'health', '--accounts', 'stale', '--yes'])
    assert rc == 0 and called


def test_server_feedback_preserves_leading_zero_and_is_separate(arch):
    openid = 'oriARCH000000000000000011'
    db.register_account({'openid': openid, 'userid': 'U11'})
    db.record_server_feedback(openid, 'health', '0000005', 'done', 'detail-1')
    rows = db.list_server_feedback(openid)
    assert rows[0]['retcode'] == '0000005'
    assert rows[0]['task'] == 'health'
    assert db.today_done(openid) == {}


def test_group_service_errors_are_non_destructive(arch):
    db.register_account({'openid': 'oriARCH000000000000000012', 'userid': 'U12'})
    with pytest.raises(ValueError):
        db.import_accounts_to_group('master', 'missing-group')
    with pytest.raises(ValueError):
        db.move_account('oriARCH000000000000000012', 'default', 'missing-group')
    assert {m['group_name'] for m in db.group_memberships('oriARCH000000000000000012')} == {'default'}


def test_group_cli_and_account_discover(arch, monkeypatch, capsys):
    monkeypatch.setattr(accounts, 'CONFIG', arch / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', arch / 'config/accounts.json')
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': 'oriARCH000000000000000013', 'userid': 'U13',
        'schoolId': 'SH001005',
    })
    assert accounts.main(['discover', '--group', 'default']) == 0
    assert db.get_account('oriARCH000000000000000013') is not None
    assert accounts.main(['list', '--canonical']) == 0
    out = capsys.readouterr().out
    assert 'oriARCH000000000000000013' in out
    assert groups.main(['create', 'gcli']) == 0
    assert groups.main(['add', 'oriARCH000000000000000013', 'gcli']) == 0
    assert groups.main(['show', 'gcli']) == 0
    assert 'oriARCH000000000000000013' in capsys.readouterr().out


def test_help_registry_has_group_and_reconcile():
    from sportrun import cli, cli_help
    assert 'group' in cli.MODULES
    assert 'group' in cli_help.COMMAND_NAMES
    db_spec = next(c for c in cli_help.COMMANDS if c['name'] == 'db')
    assert any(s[0] == 'reconcile' for s in db_spec['subs'])



def test_unregistered_subdb_is_adopted_without_data_loss(arch):
    info = db.ensure_account('oriARCH000000000000000020', 'U20', alias='adopt')
    sub = db.get_subdb(info['subdb'])
    db.add_run('oriARCH000000000000000020', 'health', '2026-01-02', 'd20', 1.52, 1)
    m = db._master()
    m.execute('DELETE FROM subdbs WHERE name=?', (info['subdb'],))
    m.execute('DELETE FROM accounts WHERE openid=?', ('oriARCH000000000000000020',))
    m.commit(); m.close()
    report = db.check_consistency(fix=True, import_legacy=False)
    assert 'ok' in report
    adopted = db.get_subdb(info['subdb'])
    assert adopted and Path(adopted['path']) == Path(sub['path'])
    assert db.get_account('oriARCH000000000000000020') is not None
    assert db.list_group_accounts('default')


def test_tombstoned_account_not_resurrected_by_reconcile(arch):
    openid = 'oriARCH000000000000000021'
    db.register_account({'openid': openid, 'userid': 'U21'})
    db.delete_account(openid)
    # 模拟另一个仍含该 openid 的旧分库
    db.create_subdb('stale-copy')
    conn = db._sub_conn('stale-copy')
    try:
        conn.execute("INSERT INTO accounts(openid,userid,subdb) VALUES(?,?,?)", (openid, 'U21', 'stale-copy'))
        conn.commit()
    finally:
        conn.close()
    report = db.check_consistency(fix=True, import_legacy=False)
    assert db.get_account(openid) is None
    assert any('tombstone' in w for w in report.get('warnings', []))


def test_readonly_commands_do_not_create_db(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    assert db.main(['list']) == 0
    assert not db.MASTER_PATH.exists()
    assert groups.main(['list']) == 0
    assert not db.MASTER_PATH.exists()


def test_export_import_preserves_groups_and_feedback(arch):
    openid = 'oriARCH000000000000000030'
    db.register_account({'openid': openid, 'userid': 'U30'})
    db.create_group('roundtrip')
    db.add_account_to_group(openid, 'roundtrip')
    db.record_server_feedback(openid, 'health', '0000005', 'done', 'detail')
    bundle = arch / 'bundle.json'
    db.export_data('master', bundle)
    import json as _json
    data = _json.loads(bundle.read_text(encoding='utf-8'))
    assert any(g['name'] == 'roundtrip' for g in data['master']['account_groups'])
    assert data['master']['server_feedback']
    # 清库后导入，组和反馈恢复
    db.delete_all_databases(backup=False)
    result = db.import_data(bundle)
    assert result['count'] == 1
    assert db.get_account(openid) is not None
    names = {m['group_name'] for m in db.group_memberships(openid)}
    assert 'roundtrip' in names and 'default' in names
    assert db.list_server_feedback(openid)[0]['retcode'] == '0000005'


def test_import_does_not_resurrect_tombstoned_account(arch):
    openid = 'oriARCH000000000000000031'
    db.register_account({'openid': openid, 'userid': 'U31'})
    bundle = arch / 'bundle2.json'
    db.export_data('master', bundle)
    db.delete_account(openid)
    result = db.import_data(bundle)
    assert result['skipped_tombstoned'] == [openid]
    assert db.get_account(openid) is None


def test_alias_cannot_shadow_other_openid(arch):
    db.register_account({'openid': 'oriARCH000000000000000032', 'userid': 'U32', 'alias': 'a32'})
    db.register_account({'openid': 'oriARCH000000000000000033', 'userid': 'U33', 'alias': 'a33'})
    with pytest.raises(ValueError):
        db.set_account('oriARCH000000000000000032', {'alias': 'oriARCH000000000000000033'})
    with pytest.raises(ValueError):
        db.set_account('oriARCH000000000000000032', {'userid': 'U33'})


def test_resolve_prefers_openid_and_reports_ambiguity(arch):
    db.register_account({'openid': 'oriARCH000000000000000034', 'userid': 'SHARED', 'alias': 'first'})
    db.register_account({'openid': 'oriARCH000000000000000035', 'userid': 'SHARED', 'alias': 'second'})
    assert db.resolve_account('oriARCH000000000000000034')['openid'] == 'oriARCH000000000000000034'
    assert db.resolve_account('first')['openid'] == 'oriARCH000000000000000034'
    with pytest.raises(ValueError):
        db.resolve_account('SHARED')


def test_startup_does_not_import_legacy_by_default(arch, monkeypatch):
    import json as _json
    (arch / 'config/accounts.json').write_text(_json.dumps(
        {'active': 'legacy', 'accounts': {'legacy': {'openid': 'oriARCH000000000000000040',
                                                     'userid': 'U40'}}}), encoding='utf-8')
    (arch / 'work/sportrun_state.json').write_text(_json.dumps(
        {'date': '2026-01-03', 'health': {'detailId': 'legacy-d'}}), encoding='utf-8')
    db.startup_check(apply=True)
    assert db.get_account('oriARCH000000000000000040') is None
    explicit = db.check_consistency(fix=True, import_legacy=True)
    assert explicit['legacy'].get('config_account') or db.get_account('oriARCH000000000000000040')


def test_no_fabricated_feedback_without_server_response(arch, monkeypatch):
    from sportrun import runner
    openid = 'oriARCH000000000000000041'
    db.register_account({'openid': openid, 'userid': 'U41'})
    monkeypatch.setattr(runner, 'OPENID', openid)
    monkeypatch.setattr(runner, 'LAST_RUN_RESULT', {'status': 'preparing'})
    runner._record_run_feedback()
    assert db.list_server_feedback(openid) == []
    runner.LAST_RUN_RESULT = {'status': 'start_failed', 'start_retcode': '000001', 'retmsg': 'failed'}
    runner._record_run_feedback()
    rows = db.list_server_feedback(openid)
    assert len(rows) == 1 and rows[0]['retcode'] == '000001'
    runner.LAST_RUN_RESULT = {'start_retcode': '000000', 'stop_retcode': '000001', 'detailId': 'd-stop'}
    runner._record_run_feedback()
    rows = db.list_server_feedback(openid)
    assert rows[0]['retcode'] == '000001'


def test_remove_all_groups_is_not_reverted_by_existing_register(arch):
    openid = 'oriARCH000000000000000042'
    db.register_account({'openid': openid, 'userid': 'U42'})
    db.remove_account_from_group(openid, 'default')
    db.ensure_account(openid, 'U42')
    assert db.group_memberships(openid) == []


def test_delete_preserves_history_evidence(arch):
    openid = 'oriARCH000000000000000050'
    db.register_account({'openid': openid, 'userid': 'U50'})
    db.add_run(openid, 'health', '2026-01-05', 'd50', 1.52, 1)
    db.record_server_feedback(openid, 'health', '000000', 'ok', 'd50')
    db.delete_account(openid)
    m = db._master()
    try:
        assert m.execute('SELECT COUNT(*) c FROM runs WHERE openid=?', (openid,)).fetchone()['c'] == 1
        assert m.execute('SELECT COUNT(*) c FROM server_feedback WHERE openid=?', (openid,)).fetchone()['c'] == 1
    finally:
        m.close()
    assert db.get_account(openid) is None


def test_import_rejects_future_schema(arch):
    import json as _json
    bundle = arch / 'future.json'
    bundle.write_text(_json.dumps({'format': 'sportrun-db', 'schema_version': 999, 'master': {}}),
                      encoding='utf-8')
    with pytest.raises(ValueError):
        db.import_data(bundle)


def test_group_delete_requires_yes_noninteractive(arch, monkeypatch):
    db.create_group('del-group')
    monkeypatch.setattr('sys.stdin.isatty', lambda: False)
    assert groups.main(['delete', 'del-group']) == 2
    assert db.get_group('del-group')['name'] == 'del-group'


def test_discover_missing_group_is_non_destructive(arch, monkeypatch):
    monkeypatch.setattr(accounts, 'CONFIG', arch / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', arch / 'config/accounts.json')
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': 'oriARCH000000000000000051', 'userid': 'U51',
    })
    assert accounts.main(['discover', '--group', 'missing']) == 2
    assert db.get_account('oriARCH000000000000000051') is None


def test_v1_schema_migration_is_backed_up_and_idempotent(tmp_path, monkeypatch):
    import sqlite3
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'BACKUP_DIR', tmp_path / 'db-backups')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir(); (tmp_path / 'work').mkdir()
    db.MASTER_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db.MASTER_PATH))
    conn.execute('CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)')
    conn.execute('CREATE TABLE accounts(openid TEXT PRIMARY KEY, userid TEXT)')
    conn.execute("INSERT INTO meta VALUES('schema_version','1')")
    conn.execute("INSERT INTO accounts VALUES('oriARCH000000000000000060','U60')")
    conn.commit(); conn.close()
    db.ensure_master()
    assert db.get_account('oriARCH000000000000000060') is not None
    assert 'default' in {g['name'] for g in db.list_groups()}
    assert [m['group_name'] for m in db.group_memberships('oriARCH000000000000000060')] == ['default']
    backups = list(db.BACKUP_DIR.glob('pre-groups-v2-*.sqlite3'))
    assert backups
    import sqlite3 as _sqlite3
    b = _sqlite3.connect(str(backups[0]))
    try:
        v = b.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0]
        assert str(v) in ('1', '2')
    finally:
        b.close()
    db.ensure_master()
    assert len(db.list_group_accounts('default')) == 1


def test_v1_bundle_import_assigns_default_group(arch):
    import json as _json
    openid = 'oriARCH000000000000000061'
    bundle = arch / 'v1bundle.json'
    bundle.write_text(_json.dumps({'format': 'sportrun-db', 'schema_version': 1,
                                   'master': {'accounts': [{'openid': openid, 'userid': 'U61',
                                                            'subdb': ''}]},
                                   'subdbs': []}), encoding='utf-8')
    result = db.import_data(bundle)
    assert result['count'] == 1
    assert [m['group_name'] for m in db.group_memberships(openid)] == ['default']


def test_cli_readonly_does_not_create_db(tmp_path, monkeypatch, capsys):
    from sportrun import cli
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir(); (tmp_path / 'work').mkdir()
    assert cli.dispatch(['db', 'list'], startup=True) == 0
    assert not db.MASTER_PATH.exists()


def test_discover_create_group_option(arch, monkeypatch):
    monkeypatch.setattr(accounts, 'CONFIG', arch / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', arch / 'config/accounts.json')
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': 'oriARCH000000000000000070', 'userid': 'U70',
    })
    assert accounts.main(['discover', '--group', 'new-group', '--create-group']) == 0
    assert db.get_group('new-group')['name'] == 'new-group'
    assert 'new-group' in {m['group_name'] for m in db.group_memberships('oriARCH000000000000000070')}


def test_register_group_failure_is_reported(arch, monkeypatch):
    orig = db.add_account_to_group
    def boom(account, group, source='cli'):
        raise RuntimeError('disk full')
    monkeypatch.setattr(db, 'add_account_to_group', boom)
    res = db.register_account({'openid': 'oriARCH000000000000000071', 'userid': 'U71'})
    assert res['ok'] is False and '分组写入失败' in res['error']
    monkeypatch.setattr(db, 'add_account_to_group', orig)


def test_repeated_import_does_not_duplicate_feedback_or_orphans(arch):
    openid = 'oriARCH000000000000000080'
    db.register_account({'openid': openid, 'userid': 'U80'})
    db.record_server_feedback(openid, 'health', '0000005', 'done', 'd80', attempt_ts=123.0)
    db._add_orphan('artifact-x', 'd80', '', 'unattributed', {'x': 1})
    bundle = arch / 'repeat.json'
    db.export_data('master', bundle)
    for _ in range(3):
        db.import_data(bundle)
    assert len(db.list_server_feedback(openid)) == 1
    m = db._master()
    try:
        assert m.execute("SELECT COUNT(*) c FROM legacy_orphans WHERE source_path='artifact-x'").fetchone()['c'] == 1
    finally:
        m.close()


def test_duplicate_alias_registration_rejected(arch):
    db.register_account({'openid': 'oriARCH000000000000000090', 'userid': 'U90', 'alias': 'dup'})
    with pytest.raises(ValueError):
        db.register_account({'openid': 'oriARCH000000000000000091', 'userid': 'U91', 'alias': 'dup'})


def test_readonly_existing_db_not_mutated(arch, capsys):
    db.register_account({'openid': 'oriARCH000000000000000100', 'userid': 'U100'})
    db.set_status('oriARCH000000000000000100', 'today_health', 'done')
    before = db.read_snapshot()
    assert db.main(['info']) == 0
    assert db.main(['list']) == 0
    assert groups.main(['list']) == 0
    after = db.read_snapshot()
    assert before['accounts'] == after['accounts']
    assert before['subdbs'] == after['subdbs']
    assert db.list_accounts('master')[0]['openid'] == 'oriARCH000000000000000100'
