import pytest

from sportrun import autoflow, multirun, opsec, runner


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



def test_multi_rejects_bad_pace(monkeypatch, tmp_path):
    monkeypatch.setattr(multirun, '_accounts', lambda group=None: [{'openid': 'oriTEST0000000000000001', 'alias': 'a'}])
    assert multirun.main(['plan', '--accounts', 'all', '--pace', '6:75']) == 2


def test_cmd_check_reflects_network_failure(monkeypatch, capsys):
    monkeypatch.setattr(runner, 'get_home', lambda: {'retcode': 'NET_ERR', 'retmsg': 'network'})
    monkeypatch.setattr(runner, 'get_time_status', lambda: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'get_personal', lambda: {})
    monkeypatch.setattr(runner, 'get_run_line', lambda campus: {'retcode': '000000'})
    monkeypatch.setattr(runner, 'in_health_window', lambda: False)
    monkeypatch.setattr(runner.opsec, 'audit_event', lambda *a, **k: None)
    assert runner.cmd_check('shangchuan') is False
    assert 'NET_ERR' in capsys.readouterr().out


def test_opsec_purge_requires_yes_noninteractive(monkeypatch):
    monkeypatch.setattr('sys.stdin.isatty', lambda: False)
    called = []
    monkeypatch.setattr(opsec, 'purge', lambda *a, **k: called.append(1) or {})
    assert opsec.main(['--purge']) == 2
    assert called == []


def test_init_rejects_invalid_campus(monkeypatch):
    cfg = {'datakey': 'k', 'linekey': 'k', 'schoolkey': 'k',
           'openid': 'oriTEST0000000000000001', 'userid': '20250101000000000001',
           'campus_default': 'shangchuan', 'pace': '6:00', 'km': 1.52}
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    monkeypatch.setattr(autoflow.cfgmod, 'save', lambda c: None)
    assert autoflow.main(['init', '--yes', '--campus', 'foo']) == 2