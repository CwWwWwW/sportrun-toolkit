import datetime as _dt

import pytest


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
    monkeypatch.setattr(R, 'reload_config', lambda *a, **k: {})



def _isolate_runner(monkeypatch, tmp_path):
    from sportrun import runner as R
    monkeypatch.setattr(R, 'WORK', tmp_path)
    monkeypatch.setattr(R, 'LOG', tmp_path / 'run.log')
    monkeypatch.setattr(R, 'STATE', tmp_path / 'state.json')
    monkeypatch.setattr(R, '_RUN_LOCK_FILE', tmp_path / '.run.lock')
    monkeypatch.setattr(R, 'today_state', lambda: {})
    monkeypatch.setattr(R, 'get_home', lambda: {'retcode': '000000'})
    monkeypatch.setattr(R, 'get_run_line', lambda *a, **k: {
        'retcode': '000000', 'latitude': '31.280848', 'longitude': '121.656922',
        'lineId': '1', 'lineArray': []})
    monkeypatch.setattr(R, 'in_health_window', lambda: True)
    monkeypatch.setattr(R, 'log', lambda *a, **k: None)
    return R


def test_do_run_preflight_blocks_start(monkeypatch, tmp_path):
    R = _isolate_runner(monkeypatch, tmp_path)
    monkeypatch.setattr(R, 'stop_prereqs_ok', lambda: False)
    called = {}
    monkeypatch.setattr(R, 'start_run', lambda *a, **k: called.setdefault('start', 1))
    assert R.do_run() is False
    assert 'start' not in called


def test_do_run_lock_prevents_concurrent(monkeypatch, tmp_path):
    R = _isolate_runner(monkeypatch, tmp_path)
    monkeypatch.setattr(R, 'stop_prereqs_ok', lambda: True)
    called = {}
    monkeypatch.setattr(R, 'start_run', lambda *a, **k: called.setdefault('start', 1))
    handle = R.acquire_run_lock(timeout=0)
    assert handle is not None
    try:
        assert R.do_run() is False
        assert 'start' not in called
    finally:
        R.release_run_lock(handle)
    assert R.acquire_run_lock(timeout=0) is not None


def test_plan_duration_units_and_intersection():
    from sportrun import runner as R
    d = R.plan_duration(360, 1.52, 3.0, 8.0)
    assert 460 <= d <= 480
    d2 = R.plan_duration(60, 1.52, 3.0, 8.0)
    assert d2 >= 1.52 * 180
    with pytest.raises(ValueError):
        R.plan_duration(360, 1.52, 9.0, 8.0)


def test_morning_window_tue_fri_only(monkeypatch):
    from sportrun import morning

    class FakeDT(_dt.datetime):
        @classmethod
        def now(cls):
            return cls(2026, 12, 7, 7, 10)  # 周一

    monkeypatch.setattr(morning, 'datetime', FakeDT)
    monkeypatch.setattr(morning, 'minute_of_day', lambda ts=None: 430)
    assert morning.in_morning_window() is False

    class FakeTue(FakeDT):
        @classmethod
        def now(cls):
            return cls(2026, 12, 8, 7, 10)  # 周二

    monkeypatch.setattr(morning, 'datetime', FakeTue)
    assert morning.in_morning_window() is True


def test_morning_test_mode_never_starts_run(monkeypatch):
    from sportrun import morning
    monkeypatch.setattr(morning, 'get_line_info', lambda *a: {'retcode': '000000', 'lineId': '1'})
    monkeypatch.setattr(morning, 'log_line', lambda *a: None)
    monkeypatch.setattr(morning.A, 'log', lambda *a, **k: None)
    monkeypatch.setattr(morning.A, 'get_time_status', lambda: {'retcode': '000000'})
    monkeypatch.setattr(morning.A, 'start_run', lambda *a, **k: pytest.fail('test 模式不应 startRun'))
    assert morning.main(['--test']) == 0


def test_meters_array_last_segment_non_negative():
    from sportrun import runner as R
    arr, total, seq, times = R.build_meters_array(1800, 1500.0)
    assert all(x['meters'] >= 0 for x in arr)
    assert abs(sum(x['meters'] for x in arr) - 1500.0) < 0.01
