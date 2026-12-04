from datetime import datetime

from sportrun import autoflow


def _cfg():
    return {'datakey': 'k', 'linekey': 'k', 'openid': 'oriTEST0000000000000000000',
            'userid': '20250101000000000000', 'campus_default': 'shangchuan',
            'pace': '6:00', 'km': 1.52, 'brand': 'Xiaomi', 'model': 'M2012K11AC',
            'ua': autoflow.opsec.PROFILE_PRESETS[0]['ua']}


def test_window_state_morning_now():
    dt = datetime(2026, 12, 1, 7, 30)  # 周二
    assert autoflow.window_state(dt)[0] == 'morning_now'


def test_window_state_health_now():
    dt = datetime(2026, 12, 1, 9, 0)
    assert autoflow.window_state(dt)[0] == 'health_now'


def test_window_state_wait_morning():
    dt = datetime(2026, 12, 1, 6, 0)
    kind, start = autoflow.window_state(dt)
    assert kind == 'wait_morning'
    assert start.hour == 7 and start.minute == 0


def test_window_state_weekend_waits_for_monday_health():
    dt = datetime(2026, 12, 5, 10, 0)  # 周六
    kind, start = autoflow.window_state(dt)
    assert kind == 'wait_health'
    assert start.weekday() == 0 and start.hour == 8 and start.minute == 30


def test_parse_pace():
    assert autoflow.parse_pace('6:00') == 360
    assert autoflow.parse_pace('5:30') == 330
    assert autoflow.parse_pace('bad') == 360


def test_guide_text_has_core_steps(capsys):
    assert autoflow.guide() == 0
    out = capsys.readouterr().out
    for token in ('sportrun init', 'sportrun', '刷卡', '审计链', '边界'):
        assert token in out


def test_run_auto_dry_run(monkeypatch, capsys):
    cfg = _cfg()
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    code = autoflow.main(['auto', '--dry-run'])
    out = capsys.readouterr().out
    assert code == 0
    assert 'dry_run' in out


def test_run_auto_missing_credentials(monkeypatch, capsys):
    cfg = {'datakey': '', 'linekey': '', 'openid': '', 'userid': ''}
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    code = autoflow.main(['auto', '--dry-run'])
    out = capsys.readouterr().out
    assert code == 2
    assert 'sportrun init' in out


def test_init_wizard_missing_credentials(monkeypatch, capsys):
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: {'datakey': ''})
    code = autoflow.main(['init', '--yes'])
    out = capsys.readouterr().out
    assert code == 1
    assert 'sportrun bootstrap' in out


def test_status_offline(monkeypatch, capsys):
    cfg = _cfg()
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    code = autoflow.main(['status', '--offline'])
    out = capsys.readouterr().out
    assert code == 0
    assert 'window' in out and 'audit' in out
