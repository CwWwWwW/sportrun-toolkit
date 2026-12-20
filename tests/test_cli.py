import sys


from sportrun import autoflow, cli, morning, opsec


def test_cli_help_and_version(capsys):
    assert cli.main(['--help']) == 0
    out = capsys.readouterr().out
    assert '用法:' in out and '命令:' in out
    assert 'db' in out and 'run' in out and 'help' in out
    assert cli.main(['--version']) == 0
    out = capsys.readouterr().out
    assert out.strip().startswith('sportrun ')
    assert cli.main(['version']) == 0
    assert capsys.readouterr().out.strip().startswith('sportrun ')


def test_cli_morning_help_returns_fast(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['sportrun'])
    code = cli.main(['morning', '--help'])
    out = capsys.readouterr().out
    assert code == 0
    assert 'sportrun morning' in out and 'watch' in out


def test_cli_morning_unknown_arg(monkeypatch, capsys):
    from sportrun import proxy_bridge
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    monkeypatch.setattr(sys, 'argv', ['sportrun'])
    code = cli.main(['morning', '--bogus'])
    err = capsys.readouterr().err
    assert code == 2
    assert '未知参数' in err


def test_cli_trace_maps_to_opsec_trace(monkeypatch):
    captured = {}
    from sportrun import proxy_bridge

    def fake_main(argv=None):
        captured['argv'] = list(sys.argv)
        return 0

    monkeypatch.setattr(opsec, 'main', fake_main)
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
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


def test_cli_argparse_invalid_choice_is_friendly(monkeypatch, capsys):
    from sportrun import proxy_bridge
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    assert cli.main(['multi', '--task', 'bogus']) == 2
    err = capsys.readouterr().err
    assert '参数 --task 取值无效' in err and '可选' in err
    assert 'python.exe' not in err and 'usage:' not in err


def test_cli_argparse_unknown_flag_is_friendly(monkeypatch, capsys):
    from sportrun import proxy_bridge
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    assert cli.main(['status', '--bogus']) == 2
    err = capsys.readouterr().err
    assert '未知参数: --bogus' in err
    assert 'python.exe' not in err and 'usage:' not in err


def test_keys_help_and_unknown_arg(capsys):
    assert cli.main(['keys', '--help']) == 0
    out = capsys.readouterr().out
    assert 'sportrun keys' in out and '用法:' in out
    assert cli.main(['keys', '--bogus']) == 2
    err = capsys.readouterr().err
    assert '未知参数: --bogus' in err


def test_cli_canonical_subcommands_map_to_flags(monkeypatch):
    from sportrun import runner
    from sportrun import proxy_bridge
    captured = {}

    def fake_main(argv=None):
        captured['argv'] = list(sys.argv)
        return 0

    monkeypatch.setattr(runner, 'main', fake_main)
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    monkeypatch.setattr('sportrun.db.startup_check', lambda apply=True: {'warnings': []})
    cases = {
        ('run', 'check'): ['run', '--check'],
        ('run', 'start'): ['run', '--run'],
        ('run', 'auto'): ['run', '--auto'],
    }
    for argv, expected in cases.items():
        captured.clear()
        assert cli.main(list(argv)) == 0
        assert captured['argv'] == expected


def test_cli_help_is_pure_without_db(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr('sportrun.db.startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    assert cli.main(['bootstrap', '--help']) == 0
    assert cli.main(['db', '--help']) == 0
    assert cli.main(['run', '--help']) == 0
    assert cli.main(['trace', '--help']) == 0
    out = capsys.readouterr().out
    assert 'sportrun bootstrap' in out
    assert calls == []
    # db list --help 交给模块 argparse，但同样不跑 startup（不建库）
    assert cli.main(['db', 'list', '--help']) == 0
    assert calls == []


def test_cli_help_miss_and_unknown_suggestion(capsys):
    assert cli.main(['help', 'nosuchcmd']) == 2
    err = capsys.readouterr().err
    assert '没有找到命令' in err
    assert cli.main(['dbb']) == 2
    err = capsys.readouterr().err
    assert '你是不是想运行: sportrun db' in err


def test_cli_help_alias_trace(capsys):
    assert cli.main(['help', 'trace']) == 0
    out = capsys.readouterr().out
    assert 'sportrun opsec' in out


def test_legacy_help_and_version_aliases(capsys):
    for args in (['-help'], ['--help'], ['-h'], ['help'], ['?']):
        assert cli.main(args) == 0
        assert '用法:' in capsys.readouterr().out
    for args in (['-V'], ['--version'], ['version']):
        assert cli.main(args) == 0
        assert capsys.readouterr().out.strip().startswith('sportrun ')


def test_cli_short_common_options(monkeypatch):
    from sportrun import cli_help
    assert cli_help.normalize_argv(['multi', 'run', '-y', '--accounts', 'all']) == ['multi', '--yes', '--accounts', 'all']
    assert cli_help.normalize_argv(['repair', '-q', 'db']) == ['repair', '--quiet', 'db']
    # -n 不映射为 --dry-run（避免与 uv/ripgrep/pipx 的 -n 语义冲突），保持原样
    assert cli_help.normalize_argv(['run', '-n']) == ['run', '-n']
    assert cli_help.normalize_argv(['db', 'list', '-n']) == ['db', 'list', '-n']


def test_cli_conflicting_modes_are_usage_errors(capsys):
    from sportrun import cli_help
    for argv in (['run', '--check', '--run'], ['morning', '--watch', '--test'],
                 ['verify', '--baseline', '--compare'], ['api', '--smoke', '--registry']):
        try:
            cli_help.normalize_argv(argv)
        except cli_help.CliUsageError as exc:
            assert '只能选一个' in str(exc)
        else:
            raise AssertionError('expected usage error: %r' % (argv,))
    assert cli.main(['run', '--check', '--run']) == 2
    err = capsys.readouterr().err
    assert '只能选一个' in err


def test_cli_two_level_help(capsys):
    assert cli.main(['help', 'db', 'show']) == 0
    out = capsys.readouterr().out
    assert 'sportrun db' in out
    assert 'show' in out and '--account' in out


def test_interactive_argparse_errors_are_friendly(monkeypatch, capsys):
    from sportrun import shell
    from sportrun import proxy_bridge
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda *_a, **_kw: {'state': 'active'})
    it = iter(['db delete', 'multi --task bogus', 'exit'])

    def fake_input(prompt=''):
        try:
            return next(it)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr('builtins.input', fake_input)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    assert shell.main([], startup=False) == 0
    cap = capsys.readouterr()
    assert '缺少必需参数' in cap.err and '取值无效' in cap.err
    assert 'python.exe' not in cap.err and 'usage:' not in cap.err
    assert '命令返回码: 2' in cap.err

def test_pick_output_encoding_matches_parent_console():
    pick = cli._pick_output_encoding
    assert pick(platform='win32', is_tty=False, env={}, console_cp=936) == 'cp936'
    assert pick(platform='win32', is_tty=False, env={}, console_cp=65001) == 'utf-8'
    assert pick(platform='win32', is_tty=False, env={'PYTHONUTF8': '1'}, console_cp=936) == 'utf-8'
    assert pick(platform='win32', is_tty=False, env={'SPORTRUN_IO_ENCODING': 'gbk'}, console_cp=936) == 'gbk'
    assert pick(platform='win32', is_tty=True, env={}, console_cp=936) == 'utf-8'
    assert pick(platform='linux', is_tty=False, env={}, console_cp=936) == 'utf-8'
