import sys


def test_run_auto_health_uses_dry_kwarg(monkeypatch):
    from sportrun import autoflow

    monkeypatch.setattr(autoflow.cfgmod, 'load',
                        lambda: {'campus_default': 'shangchuan', 'pace': '6:00', 'km': 1.52})
    monkeypatch.setattr(autoflow, 'window_state', lambda: ('health_now', None))
    monkeypatch.setattr(autoflow, '_banner', lambda *a: True)
    monkeypatch.setattr(autoflow, 'preflight', lambda: {'profile_issues': [], 'audit': {'ok': True}})
    called = {}

    def fake_do_run(*a, **k):
        called['args'] = a
        called['kwargs'] = k
        return True

    monkeypatch.setattr(autoflow.R, 'do_run', fake_do_run)
    monkeypatch.setattr(autoflow.opsec, 'audit_event', lambda *a, **k: None)
    monkeypatch.setattr(autoflow.privacy, 'scrub_logs', lambda: None)

    class Opts:
        campus = 'shangchuan'
        pace = '6:00'
        km = 1.52
        dry_run = False
        now = True
        wait = False

    assert autoflow.run_auto(Opts()) == 0
    assert called['kwargs'].get('dry') is False
    assert 'dry_run' not in called['kwargs']


def test_bootstrap_locate_extracted_dir(tmp_path):
    from sportrun import bootstrap

    d = tmp_path / 'WMPFDebugger-9be0b2d0'
    (d / 'src').mkdir(parents=True)
    (d / 'frida').mkdir()
    assert bootstrap._locate_wmpfdbg_extracted(tmp_path) == d
    assert bootstrap._locate_wmpfdbg_extracted(tmp_path / 'missing') is None


def test_verify_rejects_conflicting_flags(monkeypatch, tmp_path):
    from sportrun import verify

    monkeypatch.setattr(verify, 'snapshot', lambda: {'personal': {}})
    assert verify.main(['--baseline', '--compare']) == 2
    assert verify.main(['--watch', '1']) == 2
    monkeypatch.setattr(verify, 'OUT', tmp_path / 'verify.json')
    assert verify.main(['--compare']) == 1


def test_cli_restores_argv(monkeypatch):
    from sportrun import cli

    old = list(sys.argv)
    assert cli.main(['definitely-not-a-command']) == 2
    assert cli.main(['api', '--help']) == 0
    assert sys.argv == old


def test_cdp_script_has_no_developer_paths():
    from pathlib import Path

    script = Path(__file__).resolve().parents[1] / 'tools' / 'cdp_wxlogin.js'
    text = script.read_text(encoding='utf-8')
    assert 'C:/Users' not in text
    assert 'globalThis.WebSocket' in text or 'typeof WebSocket' in text


def test_launcher_forwards_no_browser(monkeypatch):
    from sportrun import launcher, webui

    calls = {}
    monkeypatch.setattr(launcher, '_free_port', lambda: 9123)
    def fake_main(args):
        calls['args'] = args
        return 0

    monkeypatch.setattr(webui, 'main', fake_main)
    assert launcher.main(['--no-browser']) == 0
    assert calls['args'] == ['--port', '9123', '--no-browser']


def test_doctor_frozen_skips_optional_tools(monkeypatch):
    from sportrun import doctor

    monkeypatch.setattr(doctor.sys, 'frozen', True, raising=False)
    item = doctor.check_python_deps()
    assert item['status'] == 'ok'
    assert '绿色版' in item['detail']
