import json

import pytest

from sportrun import accounts, credentials, db, groups, multirun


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


def _seed(env):
    ids = []
    for idx, name in enumerate(('A', 'B', 'C', 'D')):
        oid = 'oriENUM0000000000000000%d' % idx
        db.register_account({'openid': oid, 'userid': 'U%d' % idx, 'alias': 'a%d' % idx})
        ids.append(oid)
    a, b, c, d = ids
    db.create_group('morning')
    db.create_group('evening')
    for oid in (a, c):
        db.add_account_to_group(oid, 'morning')
    for oid in (b, c):
        db.add_account_to_group(oid, 'evening')
    return a, b, c, d


def test_account_list_and_multi_share_selection(env, monkeypatch, capsys):
    a, b, c, d = _seed(env)
    monkeypatch.setattr(accounts, 'CONFIG', env / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', env / 'config/accounts.json')
    assert accounts.main(['list', '--group', 'morning']) == 0
    data = json.loads(capsys.readouterr().out)
    listed = {x['openid'] for x in data['accounts']}
    assert listed == {a, c}
    selected = {x['openid'] for x in db.enumerate_accounts('morning')}
    assert listed == selected

    monkeypatch.setattr(multirun, '_batch_lock', lambda: object())
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    called = []
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snapshot: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    assert multirun.main(['run', '--group', 'morning', '--yes']) == 0
    assert len(called) == 2


def test_multi_group_works_without_accounts_and_unknown_group(env, monkeypatch, capsys):
    _seed(env)
    monkeypatch.setattr(multirun, '_batch_lock', lambda: object())
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snapshot: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    called = []
    monkeypatch.setattr(multirun.R, 'do_run', lambda *a, **k: called.append(1) or True)
    assert multirun.main(['run', '--group', 'evening', '--yes']) == 0
    assert len(called) == 2
    assert multirun.main(['run', '--group', 'missing', '--yes']) == 2
    assert '分组不存在' in capsys.readouterr().err


def test_selection_is_frozen_for_batch(env, monkeypatch):
    a, b, c, d = _seed(env)
    monkeypatch.setattr(multirun, '_batch_lock', lambda: object())
    monkeypatch.setattr(multirun, '_wait_switch', lambda row: 'ok')
    monkeypatch.setattr(multirun, '_set_account', lambda row: None)
    monkeypatch.setattr(multirun, '_restore', lambda snapshot: None)
    monkeypatch.setattr(multirun.R, 'in_health_window', lambda: True)
    seen = []

    def fake_run(*args, **kwargs):
        seen.append(len(seen))
        # 中途改变分组，不应影响已冻结的选择集
        if len(seen) == 1:
            db.remove_account_from_group(c, 'morning')
        return True

    monkeypatch.setattr(multirun.R, 'do_run', fake_run)
    assert multirun.main(['run', '--group', 'morning', '--yes']) == 0
    assert len(seen) == 2


def test_archived_not_enumerated_but_group_show_can_include(env, capsys):
    a, b, c, d = _seed(env)
    db.archive_account(a)
    assert a not in {x['openid'] for x in db.enumerate_accounts('morning')}
    assert groups.main(['show', 'morning']) == 0
    out = json.loads(capsys.readouterr().out)
    assert a in {x['openid'] for x in out['accounts']}
    assert db.enumerate_accounts('morning')  # 仍有 C


def test_discover_registers_canonical_and_group(env, monkeypatch, capsys):
    monkeypatch.setattr(accounts, 'CONFIG', env / 'config/sportrun.json')
    monkeypatch.setattr(accounts, 'ACCOUNTS', env / 'config/accounts.json')
    det = {'ok': True, 'openid': 'oriENUM00000000000000099', 'userid': 'U99', 'schoolId': 'SH001005'}
    monkeypatch.setattr(credentials, 'detect_current_credential', lambda timeout=60: det)
    assert accounts.main(['discover', '--group', 'default']) == 0
    assert db.get_account(det['openid']) is not None
    assert 'default' in {m['group_name'] for m in db.group_memberships(det['openid'])}
    assert accounts.main(['discover', '--group', 'missing']) == 2


def test_switch_does_not_change_group_selection(env):
    a, b, c, d = _seed(env)
    before = {x['openid'] for x in db.enumerate_accounts('morning')}
    db.switch_account(c, cfg_path=env / 'config/sportrun.json',
                      accounts_path=env / 'config/accounts.json')
    after = {x['openid'] for x in db.enumerate_accounts('morning')}
    assert before == after


def test_old_physical_commands_are_gone(env):
    for argv in (['subdbs'], ['create', '--name', 'x'], ['rename', '--old', 'a', '--new', 'b'],
                 ['transfer'], ['import']):
        with pytest.raises(SystemExit):
            db.main(argv)
