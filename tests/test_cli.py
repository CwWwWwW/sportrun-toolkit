import sys


from sportrun import autoflow, cli, morning, opsec


def test_cli_help_and_version(capsys):
    assert cli.main(['--help']) == 0
    out = capsys.readouterr().out
    assert 'SportRun CLI 命令菜单' in out
    assert 'db info' in out
    assert 'run --check' in out
    assert cli.main(['--version']) == 0
    out = capsys.readouterr().out
    assert 'sportrun-toolkit' in out


def test_cli_morning_help_returns_fast(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['sportrun'])
    code = cli.main(['morning', '--help'])
    out = capsys.readouterr().out
    assert code == 0
    assert 'sportrun morning --watch' in out


def test_cli_morning_unknown_arg(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['sportrun'])
    code = cli.main(['morning', '--bogus'])
    out = capsys.readouterr().out
    assert code == 2
    assert '未知参数' in out


def test_cli_trace_maps_to_opsec_trace(monkeypatch):
    captured = {}

    def fake_main(argv=None):
        captured['argv'] = list(sys.argv)
        return 0

    monkeypatch.setattr(opsec, 'main', fake_main)
    code = cli.main(['trace'])
    assert code == 0
    assert '--trace' in captured['argv']


def test_autoflow_bare_exits_without_window_and_no_preflight(monkeypatch, capsys):
    from datetime import datetime, timedelta

    cfg = {'datakey': 'k', 'linekey': 'k', 'openid': 'oriTEST0000000000000000000',
           'userid': '20250101000000000000', 'campus_default': 'shangchuan',
           'pace': '6:00', 'km': 1.52, 'brand': 'Xiaomi', 'model': 'M2012K11AC',
           'ua': autoflow.opsec.PROFILE_PRESETS[0]['ua']}
    monkeypatch.setattr(autoflow.cfgmod, 'load', lambda: cfg)
    far = (datetime.now() + timedelta(days=1)).replace(hour=8, minute=30, second=0, microsecond=0)
    monkeypatch.setattr(autoflow, 'window_state', lambda dt=None: ('wait_health', far))

    def boom():
        raise AssertionError('preflight should not run when next window is far away')

    monkeypatch.setattr(autoflow, 'preflight', boom)
    code = autoflow.main([])
    out = capsys.readouterr().out
    assert code == 0
    assert '下个窗口' in out
    assert 'Traceback' not in out


def test_morning_help_does_not_start_watch(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['sportrun'])
    assert morning.main(['--help']) == 0

def test_modules_main_accept_argv():
    import inspect
    from sportrun import api, bootstrap, credentials, keys, verify
    for mod in (api, bootstrap, credentials, keys, verify):
        assert 'argv' in inspect.signature(mod.main).parameters, mod.__name__


def test_cli_argparse_missing_arg_is_friendly(capsys):
    assert cli.main(['db', 'delete']) == 2
    err = capsys.readouterr().err
    assert '缺少必需参数' in err and '--account' in err
    assert '用法错误（sportrun db delete）' in err
    assert 'python.exe' not in err and 'usage:' not in err
    assert 'help db' in err


def test_cli_argparse_invalid_choice_is_friendly(capsys):
    assert cli.main(['multi', '--task', 'bogus']) == 2
    err = capsys.readouterr().err
    assert '参数 --task 取值无效' in err and '可选' in err
    assert 'python.exe' not in err and 'usage:' not in err


def test_cli_argparse_unknown_flag_is_friendly(capsys):
    assert cli.main(['status', '--bogus']) == 2
    err = capsys.readouterr().err
    assert '未知参数: --bogus' in err
    assert 'python.exe' not in err and 'usage:' not in err


def test_keys_help_and_unknown_arg(capsys):
    assert cli.main(['keys', '--help']) == 0
    out = capsys.readouterr().out
    assert '用法：sportrun keys' in out
    assert cli.main(['keys', '--bogus']) == 2
    out = capsys.readouterr().out
    assert '未知参数: --bogus' in out


def test_interactive_argparse_errors_are_friendly(monkeypatch, capsys):
    from sportrun import shell
    it = iter(['db delete', 'multi --task bogus', 'exit'])

    def fake_input(prompt=''):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    assert shell.main([]) == 0
    cap = capsys.readouterr()
    assert '缺少必需参数' in cap.err and '取值无效' in cap.err
    assert 'python.exe' not in cap.err and 'usage:' not in cap.err
    assert '命令返回码: 2' in cap.out