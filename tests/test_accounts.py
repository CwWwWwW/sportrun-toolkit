import json

import pytest

from sportrun import accounts, opsec, privacy


@pytest.fixture(autouse=True)
def _runner_context(monkeypatch):
    from sportrun import device, runner as R
    profile = device.build_profile(
        'Xiaomi', 'M2012K11AC',
        'Mozilla/5.0 (Linux; Android 13; M2012K11AC) MiniProgramEnv/android')
    monkeypatch.setattr(R, '_CFG', {'openid': 'openid-test', 'userid': 'userid-test',
                                    'schoolId': 'SH001005'})
    monkeypatch.setattr(R, 'OPENID', 'openid-test')
    monkeypatch.setattr(R, 'USERID', 'userid-test')
    monkeypatch.setattr(R, 'SCHOOL_ID', 'SH001005')
    monkeypatch.setattr(R, 'DEVICE_PROFILE', profile)



@pytest.fixture
def store(tmp_path, monkeypatch):
    cfg = tmp_path / 'sportrun.json'
    cfg.write_text(json.dumps({'api': 'x', 'schoolId': 'SH001005'}), encoding='utf-8')
    monkeypatch.setattr(accounts, 'CONFIG', cfg)
    monkeypatch.setattr(accounts, 'ACCOUNTS', tmp_path / 'accounts.json')
    monkeypatch.setattr(privacy, 'harden_config', lambda *a, **k: 'ok')
    monkeypatch.setattr(opsec, 'audit_event', lambda *a, **k: 'hash')
    return tmp_path


def test_set_switches_config_and_shows_full_output(store, capsys):
    code = accounts.main(['set', '--openid', 'oriTEST0000000000000000000',
                          '--userid', '20250101000000000000', '--name', 'test-a'])
    out = capsys.readouterr().out
    assert code == 0
    cfg = json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))
    assert cfg['openid'] == 'oriTEST0000000000000000000'
    assert cfg['userid'] == '20250101000000000000'
    assert 'oriTEST0000000000000000000' in out


def test_list_and_use(store, capsys):
    accounts.main(['set', '--openid', 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA', '--userid', '11111111111111111111', '--name', 'a'])
    accounts.main(['set', '--openid', 'oriBBBBBBBBBBBBBBBBBBBBBBBBBBB', '--userid', '22222222222222222222', '--name', 'b'])
    assert accounts.main(['use', 'a']) == 0
    cfg = json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))
    assert cfg['openid'] == 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA'
    assert accounts.main(['list', '--saved']) == 0
    out = capsys.readouterr().out
    assert 'a' in out and '*' in out
    assert 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA' in out
    assert accounts.main(['list', '--saved', '--mask']) == 0
    masked = capsys.readouterr().out
    assert 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA' not in masked
    assert '****' in masked
    assert accounts.main(['list']) == 0
    canonical = capsys.readouterr().out
    assert 'oriAAAAAAAAAAAAAAAAAAAAAAAAAAA' in canonical


def test_import_file(store, capsys):
    p = store / 'import.json'
    p.write_text(json.dumps({'openid': 'oriCCCCCCCCCCCCCCCCCCCCCCCCCCC', 'userid': '33333333333333333333'}), encoding='utf-8')
    assert accounts.main(['import', str(p)]) == 0
    data = accounts.load_accounts()
    assert data['accounts']


def test_delete(store):
    accounts.main(['set', '--openid', 'oriDDDDDDDDDDDDDDDDDDDDDDDDDDD', '--userid', '44444444444444444444', '--name', 'x'])
    assert accounts.main(['delete', 'x']) == 0
    assert 'x' not in accounts.load_accounts()['accounts']


def test_show(store, capsys):
    accounts.main(['set', '--openid', 'oriTEST0000000000000000000',
                   '--userid', '20250101000000000000', '--name', 'test-a'])
    capsys.readouterr()
    assert accounts.main(['show']) == 0
    out = capsys.readouterr().out
    assert 'openid' in out and 'oriTEST0000000000000000000' in out
    assert accounts.main(['show', '--mask']) == 0
    masked = capsys.readouterr().out
    assert 'oriTEST0000000000000000000' not in masked
    assert '****' in masked

def test_credentials_detect_shows_full_identifiers(store, monkeypatch, capsys):
    from sportrun import credentials as C
    openid, userid = 'oriTEST0000000000000000000', '20250101000000000000'
    monkeypatch.setattr(C, 'CFG_PATH', store / 'sportrun.json')
    monkeypatch.setattr(C, 'detect_current_credential', lambda timeout=60: {
        'ok': True, 'openid': openid, 'userid': userid, 'schoolId': 'SH001005'})
    assert C.main(['--detect']) == 0
    out = capsys.readouterr().out
    assert openid in out and userid in out
    assert C.main(['--detect', '--mask']) == 0
    masked = capsys.readouterr().out
    assert openid not in masked and userid not in masked
    assert '****' in masked


def test_autoflow_banner_and_status_show_full_identifiers(monkeypatch, capsys):
    from datetime import datetime
    from sportrun import autoflow
    openid, userid = 'oriTEST0000000000000000000', '20250101000000000000'
    cfg = {'datakey': 'k', 'linekey': 'k', 'openid': openid, 'userid': userid,
           'campus_default': 'shangchuan', 'pace': '6:00', 'km': 1.52}
    autoflow._banner(('health_now', datetime.now()), cfg)
    out = capsys.readouterr().out
    assert openid in out and userid in out
    autoflow._banner(('health_now', datetime.now()), cfg, mask=True)
    masked = capsys.readouterr().out
    assert openid not in masked and userid not in masked
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    monkeypatch.setattr(autoflow, 'window_state', lambda dt=None: ('health_now', datetime.now()))
    monkeypatch.setattr(autoflow.opsec, 'validate_profile', lambda c: [])
    monkeypatch.setattr(autoflow.opsec, 'verify_audit', lambda: {})

    class _Opts:
        offline = True
        mask = False

    assert autoflow.status(_Opts()) == 0
    out = capsys.readouterr().out
    assert openid in out and userid in out

    class _OptsMask:
        offline = True
        mask = True

    assert autoflow.status(_OptsMask()) == 0
    masked = capsys.readouterr().out
    assert openid not in masked and userid not in masked


def test_runner_check_shows_full_identity(monkeypatch, capsys):
    from sportrun import runner
    openid, userid = 'oriTEST0000000000000000000', '20250101000000000000'
    monkeypatch.setattr(runner, 'OPENID', openid)
    monkeypatch.setattr(runner, 'USERID', userid)
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_time_status', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_personal', lambda: {})
    monkeypatch.setattr(runner, 'get_run_line', lambda campus: {'retcode': '000001'})
    monkeypatch.setattr(runner, 'in_health_window', lambda: False)
    monkeypatch.setattr(runner.opsec, 'audit_event', lambda *a, **k: None)
    assert runner.cmd_check('shangchuan') is True
    out = capsys.readouterr().out
    assert openid in out and userid in out
    assert runner.cmd_check('shangchuan', mask=True) is True
    masked = capsys.readouterr().out
    assert openid not in masked and userid not in masked
    assert '****' in masked


def test_rejects_masked_identity(store, capsys):
    assert accounts.main(['set', '--openid', 'ori0****', '--userid', '2025****64']) == 2
    assert not json.loads((store / 'sportrun.json').read_text(encoding='utf-8')).get('openid')


def test_delete_active_clears_config(store):
    assert accounts.main(['set', '--openid', 'oriDEL0000000000000000001',
                          '--userid', '20250101000000000044', '--name', 'del']) == 0
    assert json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))['openid'] == 'oriDEL0000000000000000001'
    assert accounts.main(['delete', 'del']) == 0
    cfg = json.loads((store / 'sportrun.json').read_text(encoding='utf-8'))
    assert 'openid' not in cfg and 'userid' not in cfg
