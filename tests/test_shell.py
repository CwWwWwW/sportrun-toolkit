import builtins

from sportrun import cli, shell


def _feed(lines, monkeypatch):
    it = iter(lines)

    def fake_input(prompt=''):
        try:
            return next(it)
        except StopIteration:
            raise EOFError
    monkeypatch.setattr(builtins, 'input', fake_input)


def test_help_menu_external(capsys):
    assert cli.main(['-help']) == 0
    out = capsys.readouterr().out
    assert '用法:' in out and '命令:' in out
    assert '[快速开始]' in out and '[数据库与账号]' in out
    assert 'run' in out and 'db' in out
    assert '退出码' in out


def test_help_command_detail(capsys):
    assert cli.main(['-help', 'db']) == 0
    out = capsys.readouterr().out
    assert 'sportrun db' in out
    assert '子命令:' in out
    assert '示例:' in out
    assert '相关命令:' in out


def test_bare_cli_launches_shell(monkeypatch):
    called = []
    monkeypatch.setattr(shell, 'main', lambda *a, **k: called.append(True) or 0)
    assert cli.main([]) == 0
    assert called


def test_shell_executes_without_prefix(monkeypatch):
    calls = []

    def fake_dispatch(tokens, startup=True):
        calls.append(list(tokens))
        return 0
    monkeypatch.setattr(shell, 'execute_command', fake_dispatch)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    _feed(['db info', 'db list --show-secret', 'exit'], monkeypatch)
    assert shell.main([], startup=False) == 0
    assert calls == [['db', 'info'], ['db', 'list', '--show-secret']]


def test_shell_help_and_continue_after_error(monkeypatch, capsys):
    results = iter([2, 0])

    def fake_dispatch(tokens, startup=True):
        return next(results)
    monkeypatch.setattr(shell, 'execute_command', fake_dispatch)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    _feed(['badcmd', '-help', 'help run', 'exit'], monkeypatch)
    assert shell.main([], startup=False) == 0
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert '命令返回码: 2' in err
    assert '用法:' in out and '命令:' in out
    assert 'sportrun run' in out
    assert '再见' in out


def test_shell_eof_exits(monkeypatch, capsys):
    monkeypatch.setattr(shell, '_banner', lambda: None)
    _feed([], monkeypatch)
    assert shell.main([], startup=False) == 0
    assert '再见' in capsys.readouterr().out

def test_split_preserves_windows_path_and_sql_quotes():
    assert shell._split('db export --out C:\\Users\\PC\\x.json')[-1] == 'C:\\Users\\PC\\x.json'
    assert shell._split('db query --sql "SELECT openid FROM accounts"')[-1] == 'SELECT openid FROM accounts'


def test_shell_strips_sportrun_prefix(monkeypatch):
    calls = []

    def fake_dispatch(tokens, startup=True):
        calls.append(list(tokens))
        return 0
    monkeypatch.setattr(shell, 'execute_command', fake_dispatch)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    _feed(['sportrun db info', 'sportrun.exe db list', 'exit'], monkeypatch)
    assert shell.main([], startup=False) == 0
    assert calls == [['db', 'info'], ['db', 'list']]


def test_shell_flows_and_help_db_info(monkeypatch, capsys):
    monkeypatch.setattr(shell, '_banner', lambda: None)
    _feed(['flows', 'help db info', 'exit'], monkeypatch)
    assert shell.main([], startup=False) == 0
    out = capsys.readouterr().out
    assert '跨阶段操作流程' in out
    assert 'sportrun db' in out

def test_dispatch_unknown_skips_startup_and_guide_uses_readonly_preflight(monkeypatch):
    calls = []

    def fake_startup(apply=True):
        calls.append(apply)
        return {'warnings': []}
    monkeypatch.setattr('sportrun.db.startup_check', fake_startup)
    from sportrun import cli
    assert cli.dispatch(['bogus'], startup=True) == 2
    assert calls == []
    # 未知命令不预检；guide 是只读自动流程，启动检查以 apply=False 运行一次。
    import sportrun.autoflow as autoflow
    monkeypatch.setattr(autoflow, 'main', lambda argv: 0)
    assert cli.dispatch(['guide'], startup=True) == 0
    assert calls == [False]


def test_dispatch_shell_help_no_db(monkeypatch):
    calls = []
    monkeypatch.setattr('sportrun.db.startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    from sportrun import cli
    assert cli.dispatch(['shell', '-help'], startup=True) == 0
    assert calls == []


def test_dispatch_reloads_loaded_runner_config(monkeypatch):
    import sportrun.runner as runner
    from sportrun import cli
    called = []
    monkeypatch.setattr(runner, 'reload_config', lambda: called.append(True))
    monkeypatch.setattr('sportrun.db.main', lambda: 0)
    assert cli.dispatch(['db', 'info'], startup=False) == 0
    assert called == [True]
