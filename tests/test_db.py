import json
from datetime import date

import pytest

from sportrun import db


@pytest.fixture
def dbenv(tmp_path, monkeypatch):
    monkeypatch.setattr(db, 'DB_DIR', tmp_path / 'db')
    monkeypatch.setattr(db, 'MASTER_PATH', tmp_path / 'db' / 'master.sqlite3')
    monkeypatch.setattr(db, 'SUBS_DIR', tmp_path / 'db' / 'accounts')
    monkeypatch.setattr(db, 'ROOT', tmp_path)
    (tmp_path / 'config').mkdir()
    (tmp_path / 'work').mkdir()
    db.ensure_master()
    return tmp_path


def test_init_creates_master_and_never_deletes(dbenv):
    assert db.MASTER_PATH.exists()
    db.ensure_master()
    assert db.MASTER_PATH.exists()


def test_auto_subdb_for_new_account_and_master_archive(dbenv):
    info = db.ensure_account('openid-1', 'user-1', 'SH001005', 'acct-one')
    assert info['created'] is True
    assert db.get_subdb(info['subdb'])
    assert db._owner_of('openid-1') == info['subdb']
    master = db.list_accounts('master')
    assert len([a for a in master if a['openid'] == 'openid-1']) == 1
    # 重复 ensure 不重复建库/建账号
    again = db.ensure_account('openid-1', 'user-1')
    assert again['created'] is False
    assert again['subdb'] == info['subdb']
    report = db.check_consistency()
    assert report['accounts'] == 1


def test_create_rename_and_set_status(dbenv):
    db.create_subdb('manual-a')
    db.rename_subdb('manual-a', 'manual-b')
    assert db.get_subdb('manual-b')
    assert db.get_subdb('manual-a') is None
    db.ensure_account('openid-2', 'user-2', subdb='manual-b')
    db.set_account('openid-2', {'alias': '二号', 'status.enabled': '0'})
    shown = db.show_account('openid-2', 'manual-b')
    assert shown['account']['alias'] == '二号'
    assert shown['status']['enabled'] == '0'
    assert db.list_accounts('master')[0]['alias'] == '二号'


def test_transfer_account_between_subdbs(dbenv):
    sub1 = db.ensure_account('openid-3', 'user-3')['subdb']
    db.create_subdb('target')
    db.set_account('openid-3', {'status.note_test': 'detail-3'})
    db.add_run('openid-3', 'health', date.today().isoformat(), 'detail-3', 1.52, 1.0)
    result = db.transfer_account('openid-3', sub1, 'target')
    assert result['to'] == 'target'
    assert db._owner_of('openid-3') == 'target'
    shown = db.show_account('openid-3', 'target')
    assert shown['status']['note_test'] == 'detail-3'
    assert not any(k.startswith('today_') for k in shown['status'])
    assert shown['runs'][0]['detail_id'] == 'detail-3'
    assert all(a['openid'] != 'openid-3' for a in db.list_accounts(sub1))


def test_master_reconciles_from_subdb(dbenv):
    info = db.ensure_account('openid-4', 'user-4')
    conn = db._sub_conn(info['subdb'])
    try:
        conn.execute('DELETE FROM accounts WHERE openid=?', ('openid-4',))
        conn.commit()
    finally:
        conn.close()
    conn = db._master()
    try:
        conn.execute('DELETE FROM accounts WHERE openid=?', ('openid-4',))
        conn.commit()
    finally:
        conn.close()
    report = db.check_consistency(fix=True, import_legacy=False)
    assert report['accounts'] == 0


def test_legacy_import_and_export_roundtrip(dbenv):
    (dbenv / 'config' / 'sportrun.json').write_text(json.dumps(
        {'openid': 'cfg-openid', 'userid': 'cfg-userid', 'schoolId': 'SH001005'}), encoding='utf-8')
    (dbenv / 'config' / 'accounts.json').write_text(json.dumps(
        {'active': 'a', 'accounts': {'a': {'openid': 'acc-openid', 'userid': 'acc-userid'}}}), encoding='utf-8')
    (dbenv / 'work' / 'sportrun_state.json').write_text(json.dumps(
        {'date': date.today().isoformat(),
         'accounts': {'cfg-openid': {'health': {'detailId': 'state-detail', 'mileage': 1.5, 'ts': 1}}}}),
        encoding='utf-8')
    report = db.check_consistency(fix=True, import_legacy=True)
    assert report['accounts'] >= 2
    assert db._owner_of('cfg-openid')
    assert db._owner_of('acc-openid')
    assert not any(k.startswith('today_') for k in db.show_account('cfg-openid')['status'])
    assert db.today_done('cfg-openid')['health']['detailId'] == 'state-detail'
    out = dbenv / 'export.json'
    db.export_data('master', out)
    assert out.exists()
    # 清空后导入
    import shutil
    shutil.rmtree(db.DB_DIR)
    db.ensure_master()
    imported = db.import_data(out)
    assert imported['count'] >= 2
    assert db._owner_of('cfg-openid')
    report2 = db.check_consistency(fix=True, import_legacy=False)
    assert report2['accounts'] >= 2


def test_cli_basic(dbenv, capsys):
    assert db.main(['init']) == 0
    assert db.main(['subdbs']) == 0
    db.ensure_account('openid-cli', 'user-cli')
    assert db.main(['list']) == 0
    assert 'openid-cli' in capsys.readouterr().out
    assert db.main(['query', '--sql', 'delete from accounts']) == 2
def test_cli_list_default_full_and_mask(dbenv, capsys):
    db.ensure_account('oriTESTLIST000000000000000000', '20250101000000000000', 'SH001005', 'full-a')
    assert db.main(['list']) == 0
    out = capsys.readouterr().out
    assert 'oriTESTLIST000000000000000000' in out
    assert '20250101000000000000' in out
    assert db.main(['list', '--show-secret']) == 0
    assert 'oriTESTLIST000000000000000000' in capsys.readouterr().out
    assert db.main(['list', '--mask']) == 0
    masked = capsys.readouterr().out
    assert 'oriTESTLIST000000000000000000' not in masked
    assert '20250101000000000000' not in masked
    assert '****' in masked
    # --mask 与兼容参数 --show-secret 同时给出时以 --mask 为准
    assert db.main(['list', '--mask', '--show-secret']) == 0
    combined = capsys.readouterr().out
    assert 'oriTESTLIST000000000000000000' not in combined
    assert '****' in combined


def test_cli_show_default_full_and_mask(dbenv, capsys):
    db.ensure_account('oriTESTSHOW000000000000000000', '20250101000000000000', 'SH001005', 'show-a')
    assert db.main(['show', '--account', 'show-a']) == 0
    out = capsys.readouterr().out
    assert 'oriTESTSHOW000000000000000000' in out
    assert '20250101000000000000' in out
    assert db.main(['show', '--account', 'show-a', '--mask']) == 0
    masked = capsys.readouterr().out
    assert 'oriTESTSHOW000000000000000000' not in masked
    assert '20250101000000000000' not in masked
    assert '****' in masked


def test_legacy_artifacts_backfill_and_tombstone(dbenv):
    import json
    # 先造 previous 账号（模拟自动同步切换前）
    db.ensure_account('openid-old', 'userid-old')
    (dbenv / 'config' / 'accounts.json').write_text(json.dumps(
        {'active': 'new', 'accounts': {
            'previous-old': {'openid': 'openid-old', 'userid': 'userid-old',
                             'note': '自动同步切换前的账号'},
            'new': {'openid': 'openid-new', 'userid': 'userid-new'}}}), encoding='utf-8')
    (dbenv / 'work' / 'sportrun_state.legacy-20260101.json').write_text(json.dumps(
        {'date': '2026-01-01', 'health': {'detailId': 'legacy-detail', 'mileage': 1.5, 'ts': 1}}),
        encoding='utf-8')
    (dbenv / 'work' / 'sportrun_run_2026-01-01.json').write_text(json.dumps(
        {'date': '2026-01-01', 'detailId': 'legacy-detail', 'mileage': 1.5, 'start_ts': 1,
         'duration': 400, 'stop_resp': {'retcode': '000000'}}), encoding='utf-8')
    db.check_consistency(fix=True, import_legacy=True)
    shown = db.show_account('openid-old')
    assert not any(k.startswith('today_') for k in shown['status'])
    assert db.today_done('openid-old', '2026-01-01').get('health', {}).get('detailId') == 'legacy-detail'
    # 删除后不应被 legacy 导入复活
    db.delete_account('openid-old')
    db.check_consistency(fix=True, import_legacy=True)
    assert db._owner_of('openid-old') == ''

def test_set_by_alias_and_active_switch_consistent(dbenv):
    import json
    db.ensure_account('oriSWA0000000000000000001', '20250101000000000011', 'SH001005', 'acct-a')
    db.ensure_account('oriSWB0000000000000000002', '20250101000000000022', 'SH002001', 'acct-b')
    (dbenv / 'config').mkdir(exist_ok=True)
    (dbenv / 'config/accounts.json').write_text(json.dumps(
        {'active': 'acct-a', 'accounts': {
            'acct-a': {'openid': 'oriSWA0000000000000000001'},
            'acct-b': {'openid': 'oriSWB0000000000000000002'}}}), encoding='utf-8')
    assert db.set_account('acct-a', {'note': 'by-alias'})['openid'] == 'oriSWA0000000000000000001'
    assert db.main(['active', '--account', 'acct-b']) == 0
    cfg = json.loads((dbenv / 'config/sportrun.json').read_text(encoding='utf-8'))
    assert cfg['openid'] == 'oriSWB0000000000000000002'
    assert cfg['schoolId'] == 'SH002001'
    active = {r['openid']: r['active'] for r in db.list_accounts('master')}
    assert active['oriSWB0000000000000000002'] == 1
    assert active['oriSWA0000000000000000001'] == 0
    accounts = json.loads((dbenv / 'config/accounts.json').read_text(encoding='utf-8'))
    assert accounts['active'] == 'acct-b'

def test_import_json_is_idempotent(dbenv):
    db.ensure_account('oriIDEM000000000000000001', '20250101000000000033', alias='idem')
    out = dbenv / 'bundle.json'
    db.export_data('master', out)
    first = db.import_data(out)
    second = db.import_data(out)
    assert first['count'] == second['count'] == 1
    assert len(db.list_subdbs()) == 1
    assert len(db.list_accounts('master')) == 1
