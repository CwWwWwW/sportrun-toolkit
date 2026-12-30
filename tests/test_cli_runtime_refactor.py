import argparse
import builtins
import dataclasses
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sportrun import cli, cli_parser, cli_runtime, errors, shell


REPO = Path(__file__).resolve().parents[1]


def _run_clean_cli(args, tmp_path):
    script = (
        "import json,sys; from sportrun import cli; "
        "args=json.loads(sys.argv[1]); rc=cli.main(args); "
        "bad=[m for m in ('sportrun.db','sportrun.runner','sportrun.morning',"
        "'sportrun.proxy_bridge','sportrun.autoflow','requests') if m in sys.modules]; "
        "print(json.dumps({'rc':rc,'bad':bad}))"
    )
    root = tmp_path / 'unused-root'
    env = os.environ.copy()
    env['PYTHONPATH'] = str(REPO / 'src')
    env['SPORTRUN_ROOT'] = str(root)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env.pop('SPORTRUN_HOME', None)
    env.pop('SPORTRUN_DB_DIR', None)
    proc = subprocess.run(
        [sys.executable, '-c', script, json.dumps(args)],
        cwd=str(REPO), env=env, capture_output=True, text=True, encoding='utf-8',
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.startswith('{')]
    return json.loads(lines[-1]), proc.stdout, proc.stderr, root


@pytest.mark.parametrize('args', [
    ['--help'],
    ['-V'],
    ['db', '--help'],
    ['db', 'list', '--help'],
    ['help', 'device', 'resolve'],
    ['account', '--help'],
    ['flows'],
])
def test_help_version_and_flows_are_pure_in_clean_process(args, tmp_path):
    result, stdout, stderr, root = _run_clean_cli(args, tmp_path)
    assert result == {'rc': 0, 'bad': []}, stderr
    assert 'sportrun' in stdout
    assert not root.exists()


@pytest.mark.parametrize('argv,kind,target', [
    (['db', 'list', '--help'], 'help', 'db list'),
    (['run', 'check', '--help'], 'help', 'run check'),
    (['help', 'device', 'resolve'], 'help', 'device resolve'),
    (['-V'], 'version', ''),
    (['--version'], 'version', ''),
    (['flows'], 'flows', ''),
])
def test_resolve_request_help_and_version_plans(argv, kind, target):
    plan = cli_runtime.resolve_request(argv)
    assert plan.kind == kind
    assert plan.help_target == target
    assert plan.exit_code == 0


def test_help_flag_as_option_value_or_after_double_dash_is_not_help():
    as_value = cli_runtime.resolve_request(['db', 'query', '--sql', '--help'])
    assert as_value.kind == 'handler'
    assert as_value.args == ('query', '--sql', '--help')
    after_dash = cli_runtime.resolve_request(
        ['db', 'query', '--sql', 'SELECT 1', '--', '--help'],
    )
    assert after_dash.kind == 'handler'
    assert after_dash.args[-2:] == ('--', '--help')


@pytest.mark.parametrize('argv', [
    ['account', 'set', '--openid', 'X', '--userid', '--help'],
    ['group', 'move', 'X', '--from', 'A', '--to', '--help'],
    ['device', 'show', '--account', 'A', '--profile-id', '--help'],
])
def test_all_value_options_keep_help_as_a_value_not_a_help_request(argv):
    plan = cli_runtime.resolve_request(argv)
    assert plan.kind == 'handler'
    assert plan.args[-1] == '--help'


def test_help_wins_over_mode_conflict_but_conflict_is_usage_error_without_help():
    help_plan = cli_runtime.resolve_request(['run', '--check', '--run', '--help'])
    assert help_plan.kind == 'help' and help_plan.help_target == 'run'
    usage = cli_runtime.resolve_request(['run', '--check', '--run'])
    assert usage.kind == 'error'
    assert usage.error_kind == 'usage' and usage.exit_code == 2
    assert '只能选一个' in usage.message


def test_resolve_request_alias_and_unknown_classification():
    trace = cli_runtime.resolve_request(['trace'])
    assert trace.kind == 'handler' and trace.command == 'opsec'
    assert trace.args == ('--trace',) and trace.business_gate is True
    unknown = cli_runtime.resolve_request(['dbb'])
    assert unknown.kind == 'error' and unknown.error_kind == 'unknown_command'
    assert unknown.exit_code == 2
    unknown_option = cli_runtime.resolve_request(['--bogus'])
    assert unknown_option.kind == 'error'
    assert unknown_option.error_kind == 'unknown_option'


@pytest.mark.parametrize('argv', [
    ['proxy', 'setup', '--port', '7897'],
    ['proxy', 'test'],
    ['run', 'start', '--dry-run'],
    ['auto', '--dry-run'],
    ['init', '--dry-run'],
    ['multi', '--dry-run'],
    ['multi', 'plan'],
    ['status', '--offline'],
])
def test_dry_run_and_side_effecting_commands_are_not_labeled_read_only(argv):
    assert cli_runtime.resolve_request(argv).read_only is False


def test_only_explicit_local_views_are_marked_read_only():
    assert cli_runtime.resolve_request(['proxy', 'status']).read_only is True
    assert cli_runtime.resolve_request(['net', 'test', '--offline']).read_only is True
    assert cli_runtime.resolve_request(['db', 'list']).read_only is False


def test_multi_plan_and_run_are_both_business_gated():
    for argv in (['multi', 'plan'], ['multi', '--dry-run'], ['multi', 'run']):
        plan = cli_runtime.resolve_request(argv)
        assert plan.kind == 'handler' and plan.command == 'multi'
        assert plan.business_gate is True


def test_read_only_label_cannot_bypass_legacy_gate(monkeypatch):
    plan = dataclasses.replace(
        cli_runtime.resolve_request(['run', 'check']), read_only=True,
    )
    called = []
    monkeypatch.setattr(
        cli_runtime, '_legacy_gates',
        lambda current: called.append(current) or cli_runtime.errors.EXIT_OK,
    )
    assert cli_runtime.execute_plan(plan, startup=False) == 0
    assert called == [plan]


def test_deep_help_names_subcommand_and_contracts_are_truthful(capsys):
    assert cli.main(['help', 'device', 'resolve']) == 0
    out = capsys.readouterr().out
    assert 'sportrun device resolve' in out and '用法:' in out
    assert cli.main(['help', 'verify']) == 0
    assert '必须显式指定 compare' in capsys.readouterr().out
    assert cli.main(['help', 'account']) == 0
    assert 'import 文件' in capsys.readouterr().out
    assert cli.main(['help', 'db']) == 0
    assert '--show-secret' not in capsys.readouterr().out
    assert cli.main(['flows']) == 0
    flows = capsys.readouterr().out
    assert '第 5 模块' not in flows and '默认禁用' not in flows
    assert 'run start' not in flows and 'multi run' not in flows and 'morning watch' not in flows
    assert cli.main(['help', 'run']) == 0
    help_text = capsys.readouterr().out
    assert '仍可能联网读取' in help_text
    assert '提示：真实外部操作前请确认授权' in help_text
    assert '待第 5 模块隔离' not in help_text
    for target in ('status', 'init', 'db delete'):
        assert cli.main(['help', *target.split()]) == 0
        text = capsys.readouterr().out
        assert '待第 5 模块隔离' not in text and '提示：真实外部操作前请确认授权' in text
    assert 'db export' not in flows and 'db check' not in flows


def test_db_backup_help_matches_json_contract(capsys):
    assert cli.main(['help', 'db', 'backup']) == 0
    out = capsys.readouterr().out
    assert 'JSON' in out and 'SQLite 快照' not in out


def test_friendly_argparse_patch_is_scoped(monkeypatch, capsys):
    original = argparse.ArgumentParser
    original_methods = (
        original.error, original.format_usage, original.format_help,
    )
    plan = cli_runtime.resolve_request(['db', 'delete'])
    assert cli_runtime.execute_plan(plan, startup=False) == 2
    err = capsys.readouterr().err
    assert '缺少必需参数' in err and '--account' in err
    assert argparse.ArgumentParser is original
    assert (original.error, original.format_usage, original.format_help) == original_methods


@pytest.mark.parametrize('argv', [
    ['status', '--offline'],
    ['run', 'check'],
])
def test_lazy_import_failures_return_load_error(monkeypatch, capsys, argv):
    import importlib
    real_import = importlib.import_module

    def failing_import(name, package=None):
        if name in ('sportrun.autoflow', 'sportrun.proxy_bridge'):
            raise ImportError('synthetic dependency missing')
        return real_import(name, package=package)

    monkeypatch.setattr(importlib, 'import_module', failing_import)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(argv), startup=False) == 3
    captured = capsys.readouterr()
    assert '命令加载失败' in captured.err
    assert 'Traceback' not in captured.err


def test_command_error_exit_code_is_used_and_unknown_exception_is_quiet(monkeypatch, capsys):
    def raising(*_args, **_kwargs):
        raise errors.CommandError('hidden sentinel detail', exit_code=7)

    monkeypatch.setitem(sys.modules, 'sportrun.doctor', SimpleNamespace(main=raising))
    rc = cli_runtime.execute_plan(cli_runtime.resolve_request(['doctor']), startup=False)
    assert rc == 7
    assert 'hidden sentinel detail' in capsys.readouterr().err

    def exploding(*_args, **_kwargs):
        raise RuntimeError('sentinel-secret-value')

    monkeypatch.setitem(sys.modules, 'sportrun.doctor', SimpleNamespace(main=exploding))
    rc = cli_runtime.execute_plan(cli_runtime.resolve_request(['doctor']), startup=False)
    err = capsys.readouterr().err
    assert rc == 1
    assert 'RuntimeError' in err and 'sentinel-secret-value' not in err


def test_live_operation_disabled_is_typed_and_safe():
    exc = errors.LiveOperationDisabled('run.start')
    assert isinstance(exc, errors.CommandError)
    assert exc.code == 'live_operation_disabled'
    assert exc.capability == 'run.start'
    assert exc.exit_code == 1
    assert 'run.start' in str(exc)


def test_live_operation_disabled_is_wired_to_handler_boundary(monkeypatch, capsys):
    def refusing(*_args, **_kwargs):
        raise errors.LiveOperationDisabled('run.start')

    monkeypatch.setitem(sys.modules, 'sportrun.doctor', SimpleNamespace(main=refusing))
    rc = cli_runtime.execute_plan(cli_runtime.resolve_request(['doctor']), startup=False)
    err = capsys.readouterr().err
    assert rc == 1
    assert 'live_operation_disabled' in err and 'run.start' in err


def test_shell_honors_startup_and_uses_injected_executor(monkeypatch):
    calls = []

    def fake_execute(tokens, startup=True):
        calls.append((list(tokens), startup))
        return 0

    monkeypatch.setattr(shell, '_banner', lambda: None)
    assert shell.main(['db', 'info'], startup=False, execute=fake_execute) == 0
    assert calls == [(['db', 'info'], False)]


def test_shell_handles_string_system_exit_without_crashing(monkeypatch, capsys):
    lines = iter(['bad', 'exit'])

    def fake_input(_prompt=''):
        try:
            return next(lines)
        except StopIteration:
            raise EOFError

    def fake_execute(_tokens, startup=True):
        raise SystemExit('plain string error')

    monkeypatch.setattr(builtins, 'input', fake_input)
    monkeypatch.setattr(shell, '_banner', lambda: None)
    assert shell.main([], startup=False, execute=fake_execute) == 0
    captured = capsys.readouterr()
    assert 'plain string error' in captured.err
    assert '命令返回码: 1' in captured.err


@pytest.mark.parametrize('argv, expected', [
    (['guide'], False),
    (['db', 'info'], False),
    (['db', 'list'], False),
    (['db', 'show', '--account', 'acct'], False),
    (['db', 'verify'], False),
    (['db', 'query', '--sql', 'SELECT 1'], False),
    (['account', 'list'], False),
    (['account', 'show'], False),
    (['group', 'list'], False),
    (['group', 'show', 'team'], False),
    (['device', 'list'], False),
    (['device', 'show'], False),
    (['device', 'catalog', 'list'], False),
    (['status'], False),
    (['detect'], False),
    (['doctor'], False),
    (['proxy', 'setup'], False),
    (['net', 'test'], False),
    (['run', '--dry-run'], False),
    (['auto', '--dry-run'], False),
    (['init', '--dry-run'], False),
    (['multi', 'plan'], False),
    (['multi', '--dry-run'], False),
    (['guide', '--dry-run'], False),
    (['db', 'list', '--dry-run'], False),
    (['run', 'start'], True),
    (['db', 'init'], True),
    (['db', 'check'], True),
    (['account', 'set', '--openid', 'acct'], True),
    (['group', 'create', 'team'], True),
    (['device', 'resolve', '--account', 'acct'], True),
    (['repair'], True),
    (['run', '--', '--dry-run'], True),
    (['multi', '--', '--dry-run'], True),
    (['db', 'check', '--', '--dry-run'], True),
])
def test_startup_apply_policy_matrix(argv, expected):
    plan = cli_runtime.resolve_request(argv)
    assert plan.kind in ('handler', 'autoflow')
    assert plan.startup_apply is expected


@pytest.mark.parametrize('argv', [
    ['shell'],
    ['--help'],
    ['-V'],
    ['flows'],
    ['help', 'db'],
    ['bogus'],
    ['run', '--check', '--run'],
    ['verify', 'watch'],
    ['--bogus'],
])
def test_startup_apply_defaults_false_for_non_executable_plans(argv):
    plan = cli_runtime.resolve_request(argv)
    assert plan.kind not in ('handler', 'autoflow')
    assert plan.startup_apply is False


def test_multi_plan_keeps_business_gate_and_not_read_only_while_dry_run_disables_db_writes():
    for argv in (['multi', 'plan'], ['multi', '--dry-run'], ['multi', 'run']):
        plan = cli_runtime.resolve_request(argv)
        assert plan.business_gate is True
        assert plan.read_only is False
    assert cli_runtime.resolve_request(['multi', 'plan']).startup_apply is False
    assert cli_runtime.resolve_request(['multi', '--dry-run']).startup_apply is False
    assert cli_runtime.resolve_request(['multi', 'run']).startup_apply is True


@pytest.mark.parametrize('argv, gate, read_only', [
    (['net', 'test', '--offline'], False, True),
    (['net', 'test', '--', '--offline'], True, False),
    (['api', '--registry'], False, False),
    (['api', '--', '--registry'], True, False),
    (['opsec', '--trace'], True, False),
    (['opsec', '--', '--trace'], False, False),
    (['status', '--offline'], False, False),
    (['status', '--', '--offline'], True, False),
])
def test_option_region_before_double_dash_controls_gate_and_readonly(argv, gate, read_only):
    plan = cli_runtime.resolve_request(argv)
    assert plan.business_gate is gate
    assert plan.read_only is read_only


def test_execute_plan_runs_startup_preflight_once_and_prints_only_three_warnings(monkeypatch, capsys):
    import sportrun.db as db

    calls = []
    handled = []

    def fake_startup(apply=True):
        calls.append(apply)
        return {'warnings': ['w1', 'w2', 'w3', 'w4']}

    monkeypatch.setattr(db, 'startup_check', fake_startup)
    monkeypatch.setattr(db, 'main', lambda: handled.append(True) or 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'init']), startup=True) == 0
    assert calls == [True]
    assert handled == [True]
    err = capsys.readouterr().err
    assert '[db] 启动检查警告:' in err
    assert all(item in err for item in ('w1', 'w2', 'w3'))
    assert 'w4' not in err


@pytest.mark.parametrize('argv, expected_apply', [
    (['guide'], False),
    (['db', 'list'], False),
    (['run', 'check'], True),
])
def test_execute_plan_passes_policy_apply_to_startup_check(argv, expected_apply, monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.runner as runner

    calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    monkeypatch.setattr(db, 'main', lambda: 0)
    monkeypatch.setattr(runner, 'reload_config', lambda: None)
    monkeypatch.setattr(cli_runtime, '_legacy_gates', lambda plan: None)
    if argv[0] == 'guide':
        monkeypatch.setitem(sys.modules, 'sportrun.autoflow', SimpleNamespace(main=lambda _argv: 0))
    elif argv[0] == 'run':
        monkeypatch.setattr(runner, 'main', lambda *_a: 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(argv), startup=True) == 0
    assert calls == [expected_apply]


@pytest.mark.parametrize('argv', [
    ['bogus'],
    ['run', '--check', '--run'],
    ['verify', 'watch'],
    ['--help'],
    ['help', 'db'],
    ['db', 'info', '--help'],
    ['morning', '--watch', '--help'],
    ['-V'],
    ['version'],
    ['flows'],
    ['shell', '-help'],
])
def test_non_executable_plans_never_run_startup_preflight(argv, monkeypatch):
    import sportrun.db as db

    calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    cli_runtime.execute_plan(cli_runtime.resolve_request(argv), startup=True)
    assert calls == []


def test_startup_false_skips_preflight_but_still_runs_handler(monkeypatch):
    import sportrun.db as db
    import sportrun.runner as runner

    calls = []
    handled = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    monkeypatch.setattr(db, 'main', lambda: handled.append(True) or 0)
    monkeypatch.setattr(runner, 'reload_config', lambda: None)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'init']), startup=False) == 0
    assert calls == []
    assert handled == [True]


def test_startup_failure_is_safe_and_does_not_block_handler(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.runner as runner

    handled = []

    def failing(apply=True):
        raise RuntimeError('startup-secret-value')

    monkeypatch.setattr(db, 'startup_check', failing)
    monkeypatch.setattr(db, 'main', lambda: handled.append(True) or 0)
    monkeypatch.setattr(runner, 'reload_config', lambda: None)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'init']), startup=True) == 0
    assert handled == [True]
    err = capsys.readouterr().err
    assert '[db] 启动检查失败（不影响当前命令）' in err
    assert 'RuntimeError' in err
    assert 'startup-secret-value' not in err


def test_startup_then_reload_then_handler_order(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.runner as runner

    events = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: events.append(('startup', apply)) or {'warnings': []})
    monkeypatch.setattr(runner, 'reload_config', lambda: events.append(('reload',)))
    monkeypatch.setattr(db, 'main', lambda: events.append(('handler',)) or 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'init']), startup=True) == 0
    assert events == [('startup', True), ('reload',), ('handler',)]


def test_proxy_rejection_happens_after_startup_and_reload_and_before_handler(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.proxy_bridge as proxy_bridge
    import sportrun.runner as runner

    events = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: events.append('startup') or {'warnings': []})
    monkeypatch.setattr(runner, 'reload_config', lambda: events.append('reload'))
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: events.append('begin'))

    def reject(scope):
        events.append(('scope', scope))
        raise proxy_bridge.ProxyGateError('blocked')

    monkeypatch.setattr(proxy_bridge, 'require_scope', reject)
    monkeypatch.setattr(runner, 'main', lambda: events.append('handler') or 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['run', 'check']), startup=True) == 2
    assert events == ['startup', 'reload', 'begin', ('scope', 'business')]
    capsys.readouterr()


def test_reload_runs_once_for_startup_false(monkeypatch):
    import sportrun.db as db
    import sportrun.runner as runner

    calls = []
    handled = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: (_ for _ in ()).throw(AssertionError('no startup')))
    monkeypatch.setattr(runner, 'reload_config', lambda: calls.append(True))
    monkeypatch.setattr(db, 'main', lambda: handled.append(True) or 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'info']), startup=False) == 0
    assert calls == [True]
    assert handled == [True]


def test_reload_does_not_import_an_unloaded_runner(monkeypatch):
    monkeypatch.delitem(sys.modules, 'sportrun.runner', raising=False)
    monkeypatch.setitem(sys.modules, 'sportrun.doctor', SimpleNamespace(main=lambda: 0))
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['doctor']), startup=False) == 0
    assert 'sportrun.runner' not in sys.modules


def test_reload_failure_is_swallowed_without_leaking_message(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.runner as runner

    handled = []

    def failing():
        raise RuntimeError('reload-secret-value')

    monkeypatch.setattr(runner, 'reload_config', failing)
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: {'warnings': []})
    monkeypatch.setattr(db, 'main', lambda: handled.append(True) or 0)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['db', 'info']), startup=True) == 0
    assert handled == [True]
    captured = capsys.readouterr()
    assert 'reload-secret-value' not in captured.out + captured.err


def test_shell_plan_injects_dispatch_into_shell_ui_without_shell_main(monkeypatch):
    import sportrun.db as db
    import sportrun.runner as runner
    import sportrun.shell as shell_module
    import sportrun.shell_context as shell_context
    import sportrun.shell_ui as shell_ui

    calls = []
    startup_calls = []
    reload_calls = []

    def forbidden_shell_main(*_args, **_kwargs):
        raise AssertionError('shell plan must not call shell.main')

    def fake_run_session(**kwargs):
        calls.append(kwargs)
        return 0

    monkeypatch.setattr(shell_module, 'main', forbidden_shell_main)
    monkeypatch.setattr(shell_ui, 'run_session', fake_run_session)
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: startup_calls.append(apply) or {'warnings': []})
    monkeypatch.setattr(runner, 'reload_config', lambda: reload_calls.append(True))
    plan = cli_runtime.resolve_request(['shell', 'db', 'info'])
    assert plan.kind == 'shell'
    assert cli_runtime.execute_plan(plan, startup=True) == 0
    assert len(calls) == 1
    kwargs = calls[0]
    assert kwargs['argv'] == ['db', 'info']
    assert kwargs['startup'] is True
    assert kwargs['execute'] is cli_runtime.dispatch
    assert kwargs['banner_fn'] is shell_context.banner
    assert kwargs['context_fn'] is shell_context.context
    assert kwargs['split_fn'] is shell_ui.split_line
    assert kwargs['hint_fn'] is shell_ui.hint
    assert startup_calls == [] and reload_calls == []


def test_shell_plan_uses_injected_dispatch_not_shell_execute_command(monkeypatch):
    import sportrun.shell as shell_module

    calls = []

    def fake_dispatch(tokens, startup=True):
        calls.append((list(tokens), startup))
        return 0

    def forbidden_execute_command(*_args, **_kwargs):
        raise AssertionError('shell plan must not call shell.execute_command')

    monkeypatch.setattr(cli_runtime, 'dispatch', fake_dispatch)
    monkeypatch.setattr(shell_module, 'execute_command', forbidden_execute_command)
    assert cli_runtime.execute_plan(
        cli_runtime.resolve_request(['shell', 'db', 'info']), startup=True,
    ) == 0
    assert calls == [(['db', 'info'], True)]


def test_direct_shell_main_still_uses_execute_command_seam(monkeypatch):
    import sportrun.shell as shell_module

    calls = []

    def fake_execute(tokens, startup=True):
        calls.append((list(tokens), startup))
        return 0

    monkeypatch.setattr(shell_module, 'execute_command', fake_execute)
    assert shell_module.main(['db', 'info'], startup=False) == 0
    assert calls == [(['db', 'info'], False)]


def test_shell_plan_interactive_uses_shared_preflight_and_context(monkeypatch):
    import sportrun.db as db
    import sportrun.shell as shell_module
    import sportrun.shell_context as shell_context
    import sportrun.shell_ui as shell_ui

    events = []
    monkeypatch.setattr(
        shell_module, 'main',
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError('must not call shell.main')),
    )
    monkeypatch.setattr(cli_runtime, 'run_startup_preflight', lambda apply=True: events.append(('startup', apply)))
    monkeypatch.setattr(db, 'list_accounts', lambda _group: events.append(('accounts',)) or [])

    def fake_run_session(**kwargs):
        events.append((
            'run', kwargs['argv'], kwargs['startup'],
            kwargs['execute'] is cli_runtime.dispatch,
            kwargs['banner_fn'] is shell_context.banner,
            kwargs['context_fn'] is shell_context.context,
        ))
        return 0

    monkeypatch.setattr(shell_ui, 'run_session', fake_run_session)
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['shell']), startup=True) == 0
    assert events == [('startup', True), ('accounts',), ('run', [], True, True, True, True)]


def _feed_lines(monkeypatch, lines):
    iterator = iter(lines)

    def fake_input(prompt=''):
        try:
            return next(iterator)
        except StopIteration:
            raise EOFError

    monkeypatch.setattr(builtins, 'input', fake_input)


def test_shell_interactive_startup_preflight_enters_device_resolve_in_order(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.device as device
    import sportrun.device_cli as device_cli
    import sportrun.proxy_bridge as proxy_bridge
    import sportrun.shell as shell_module

    events = []
    monkeypatch.setattr(
        db, 'startup_check',
        lambda apply=True: events.append(('startup', apply)) or {'warnings': ['w1', 'w2', 'w3', 'w4']},
    )
    monkeypatch.setattr(
        db, 'list_accounts',
        lambda _group: events.append(('accounts',)) or [{'active': True, 'alias': 'acct', 'openid': 'openid-placeholder'}],
    )
    monkeypatch.setattr(device, 'is_device_setup_required', lambda _row: events.append(('required',)) or True)
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: events.append(('begin',)))
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda scope: events.append(('scope', scope)) or {'state': 'active'})
    monkeypatch.setattr(device_cli, 'main', lambda argv: events.append(('resolve', list(argv))) or 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: events.append(('banner',)))
    monkeypatch.setattr(shell_module, '_ctx', lambda: '> ')
    monkeypatch.setattr(shell_module.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    _feed_lines(monkeypatch, ['exit'])
    assert shell_module.main([], startup=True) == 0
    assert events == [
        ('startup', True), ('accounts',), ('required',), ('begin',), ('scope', 'device'),
        ('resolve', ['resolve', '--account', 'acct']), ('banner',),
    ]
    err = capsys.readouterr().err
    assert '[db] 启动检查警告:' in err
    assert 'w4' not in err


def test_shell_interactive_proxy_rejection_prompts_without_resolve_or_crash(monkeypatch, capsys):
    import sportrun.db as db
    import sportrun.device as device
    import sportrun.device_cli as device_cli
    import sportrun.proxy_bridge as proxy_bridge
    import sportrun.shell as shell_module

    events = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: events.append('startup') or {'warnings': []})
    monkeypatch.setattr(db, 'list_accounts', lambda _group: [{'active': True, 'alias': 'acct'}])
    monkeypatch.setattr(device, 'is_device_setup_required', lambda _row: True)
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: events.append('begin'))

    def reject(scope):
        events.append(('scope', scope))
        raise RuntimeError('proxy-secret-value')

    monkeypatch.setattr(proxy_bridge, 'require_scope', reject)
    resolve_calls = []
    monkeypatch.setattr(device_cli, 'main', lambda argv: resolve_calls.append(argv) or 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: events.append('banner'))
    monkeypatch.setattr(shell_module, '_ctx', lambda: '> ')
    monkeypatch.setattr(shell_module.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    _feed_lines(monkeypatch, ['exit'])
    assert shell_module.main([], startup=True) == 0
    assert resolve_calls == []
    assert events == ['startup', 'begin', ('scope', 'device'), 'banner']
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert 'proxy-secret-value' not in text
    assert '[proxy]' in text and 'sportrun proxy setup' in text
    assert '再见' in captured.out


@pytest.mark.parametrize('required, tty', [(False, True), (True, False)])
def test_shell_interactive_device_branch_needs_required_flag_and_tty(required, tty, monkeypatch):
    import sportrun.db as db
    import sportrun.device as device
    import sportrun.device_cli as device_cli
    import sportrun.proxy_bridge as proxy_bridge
    import sportrun.shell as shell_module

    events = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: events.append(('startup', apply)) or {'warnings': []})
    monkeypatch.setattr(db, 'list_accounts', lambda _group: [{'active': True, 'alias': 'acct'}])
    monkeypatch.setattr(device, 'is_device_setup_required', lambda _row: events.append(('required',)) or required)
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: events.append(('begin',)))
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda scope: events.append(('scope', scope)) or {'state': 'active'})
    monkeypatch.setattr(device_cli, 'main', lambda argv: events.append(('resolve', list(argv))) or 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: events.append(('banner',)))
    monkeypatch.setattr(shell_module, '_ctx', lambda: '> ')
    monkeypatch.setattr(shell_module.sys, 'stdin', SimpleNamespace(isatty=lambda: tty))
    _feed_lines(monkeypatch, ['exit'])
    assert shell_module.main([], startup=True) == 0
    assert [event for event in events if event[0] in ('begin', 'scope', 'resolve')] == []
    assert events[0] == ('startup', True)
    assert events[-1] == ('banner',)


def test_shell_interactive_startup_false_skips_all_preflight(monkeypatch):
    import sportrun.db as db
    import sportrun.device as device
    import sportrun.device_cli as device_cli
    import sportrun.proxy_bridge as proxy_bridge
    import sportrun.shell as shell_module

    calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(('startup', apply)) or {'warnings': []})
    monkeypatch.setattr(db, 'list_accounts', lambda _group: calls.append(('accounts',)) or [{'active': True, 'alias': 'acct'}])
    monkeypatch.setattr(device, 'is_device_setup_required', lambda _row: calls.append(('required',)) or True)
    monkeypatch.setattr(proxy_bridge, 'begin_command', lambda: calls.append(('begin',)))
    monkeypatch.setattr(proxy_bridge, 'require_scope', lambda scope: calls.append(('scope', scope)) or {'state': 'active'})
    monkeypatch.setattr(device_cli, 'main', lambda argv: calls.append(('resolve', list(argv))) or 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: None)
    monkeypatch.setattr(shell_module, '_ctx', lambda: '> ')
    monkeypatch.setattr(shell_module.sys, 'stdin', SimpleNamespace(isatty=lambda: True))
    _feed_lines(monkeypatch, ['exit'])
    assert shell_module.main([], startup=False) == 0
    assert calls == []


def test_shell_main_nonempty_argv_does_not_run_interactive_preflight(monkeypatch):
    import sportrun.db as db
    import sportrun.shell as shell_module

    startup_calls = []
    account_calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: startup_calls.append(apply) or {'warnings': []})
    monkeypatch.setattr(db, 'list_accounts', lambda _group: account_calls.append(True) or [])
    monkeypatch.setattr(db, 'main', lambda: 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: None)
    assert shell_module.main(['db', 'init'], startup=True) == 0
    assert startup_calls == [True]
    assert account_calls == []


def test_shell_main_nonempty_argv_startup_false_skips_preflight(monkeypatch):
    import sportrun.db as db
    import sportrun.shell as shell_module

    startup_calls = []
    account_calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: startup_calls.append(apply) or {'warnings': []})
    monkeypatch.setattr(db, 'list_accounts', lambda _group: account_calls.append(True) or [])
    calls = []

    def fake_execute(tokens, startup=True):
        calls.append((list(tokens), startup))
        return 0

    monkeypatch.setattr(shell_module, '_banner', lambda: None)
    assert shell_module.main(['db', 'info'], startup=False, execute=fake_execute) == 0
    assert calls == [(['db', 'info'], False)]
    assert startup_calls == [] and account_calls == []


def test_shell_interactive_dispatch_refreshes_loaded_runner_without_startup(monkeypatch):
    import sportrun.db as db
    import sportrun.runner as runner
    import sportrun.shell as shell_module

    events = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: events.append('startup') or {'warnings': []})
    monkeypatch.setattr(runner, 'reload_config', lambda: events.append('reload'))
    monkeypatch.setattr(db, 'main', lambda: events.append('handler') or 0)
    monkeypatch.setattr(shell_module, '_banner', lambda: None)
    monkeypatch.setattr(shell_module, '_ctx', lambda: '> ')
    _feed_lines(monkeypatch, ['db info', 'exit'])
    assert shell_module.main([], startup=False) == 0
    assert events == ['reload', 'handler']


def test_morning_watch_is_boolean_for_help_but_verify_watch_and_db_sql_take_values():
    morning_help = cli_runtime.resolve_request(['morning', '--watch', '--help'])
    assert morning_help.kind == 'help' and morning_help.help_target == 'morning'
    verify_watch = cli_runtime.resolve_request(['verify', '--watch', '--help'])
    assert verify_watch.kind == 'handler' and verify_watch.args == ('--watch', '--help')
    db_sql = cli_runtime.resolve_request(['db', 'query', '--sql', '--help'])
    assert db_sql.kind == 'handler' and db_sql.args == ('query', '--sql', '--help')
    # Value options are recognized per command, not from a global union.
    assert cli_runtime.resolve_request(['status', '--watch', '--help']).kind == 'help'
    assert cli_runtime.resolve_request(['verify', '--campus', '--help']).kind == 'help'


@pytest.mark.parametrize('argv', [
    ['db', 'bogus', '--help'],
    ['help', 'db', 'bogus'],
    ['account', 'bogus', '--help'],
    ['help', 'account', 'bogus'],
    ['group', 'bogus', '--help'],
    ['help', 'group', 'bogus'],
    ['device', 'bogus', '--help'],
    ['help', 'device', 'bogus'],
    ['run', 'bogus', '--help'],
    ['help', 'run', 'bogus'],
])
def test_unknown_deep_help_returns_usage_error_and_no_parent_help(argv, monkeypatch, capsys):
    import sportrun.db as db

    calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(argv), startup=True) == 2
    captured = capsys.readouterr()
    assert '没有找到子命令' in captured.err
    assert '用法:' not in captured.out
    assert calls == []


@pytest.mark.parametrize('argv', [
    ['help', 'db', 'info'],
    ['help', 'device', 'resolve'],
    ['db', 'info', '--help'],
    ['device', 'resolve', '--help'],
])
def test_valid_deep_help_stays_successful(argv, monkeypatch, capsys):
    import sportrun.db as db

    calls = []
    monkeypatch.setattr(db, 'startup_check', lambda apply=True: calls.append(apply) or {'warnings': []})
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(argv), startup=True) == 0
    assert '用法:' in capsys.readouterr().out
    assert calls == []


def test_multi_and_auto_help_disclose_gate_probe(capsys):
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['help', 'multi']), startup=True) == 0
    multi_help = capsys.readouterr().out
    assert '仍受业务/设备门禁约束' in multi_help
    assert '可能进行门禁探测' in multi_help
    assert cli_runtime.execute_plan(cli_runtime.resolve_request(['help', 'auto']), startup=True) == 0
    auto_help = capsys.readouterr().out
    assert '仍受业务/设备门禁约束' in auto_help
    assert '可能进行门禁探测' in auto_help


@pytest.mark.parametrize('tokens, expected', [
    ([], []),
    (['run', 'check'], ['run', 'check']),
    (['run', '--', '--dry-run'], ['run']),
    (['--', 'run'], []),
    (['run', '--', 'a', '--', 'b'], ['run']),
    (('db', '--', 'query'), ['db']),
])
def test_cli_parser_option_region_stops_at_first_terminator(tokens, expected):
    original = list(tokens)
    result = cli_parser.option_region(tokens)
    assert result == expected
    assert isinstance(result, list)
    assert list(tokens) == original


def test_cli_parser_option_region_returns_a_copy_and_accepts_an_iterator():
    tokens = ['run', '--', '--dry-run']
    assert cli_parser.option_region(tokens) == ['run']
    assert cli_parser.option_region(tokens) is not tokens
    assert cli_parser.option_region(iter(tokens)) == ['run']
    assert cli_runtime._option_region(iter(tokens)) == ['run']
    no_terminator = ['run', 'check']
    assert cli_parser.option_region(no_terminator) == ['run', 'check']
    assert cli_parser.option_region(no_terminator) is not no_terminator
    assert cli_runtime._option_region(no_terminator) is not no_terminator


def test_cli_parser_find_help_index_is_generic_and_honors_the_double_dash_boundary():
    value_options = {'--sql'}
    help_tokens = ('-h', '--help', '-help', '?')
    assert cli_parser.find_help_index([], value_options, help_tokens) is None
    assert cli_parser.find_help_index(['--', '--help'], value_options, help_tokens) is None
    assert cli_parser.find_help_index(['query', '--sql', 'SELECT 1'], value_options, help_tokens) is None
    assert cli_parser.find_help_index(['query', '--sql', '--help'], value_options, help_tokens) is None
    assert cli_parser.find_help_index(
        ['query', '--sql', '--help', '--help'], value_options, help_tokens,
    ) == 3
    assert cli_parser.find_help_index(['query', '--', '--help'], value_options, help_tokens) is None
    assert cli_parser.find_help_index(
        ['query', '--help', '--', '-h'], value_options, help_tokens,
    ) == 1
    assert cli_parser.find_help_index(['-h'], set(), ('-h',)) == 0
    assert cli_parser.find_help_index(
        ['query', '--help'], value_options=value_options, help_tokens=help_tokens,
    ) == 1


@pytest.mark.parametrize('cmd, tokens, expected', [
    ('morning', ['--watch', '--help'], 1),
    ('verify', ['--watch', '--help'], None),
    ('run', ['--campus', '--help'], None),
    ('verify', ['--campus', '--help'], 1),
    ('db', ['query', '--sql', '--help'], None),
    ('run', ['--sql', '--help'], 1),
    ('morning', ['--watch', '--', '--help'], None),
    ('status', ['--watch', '--help'], 1),
    ('', ['--campus', '--help'], None),
    ('unlisted', ['--sql', '--help'], None),
])
def test_cli_runtime_private_help_entry_keeps_command_option_metadata(cmd, tokens, expected):
    assert cli_runtime._find_help_index(tokens, cmd) == expected
    assert cli_runtime._find_help_index(tokens, cmd=cmd) == expected
    value_options = cli_runtime._COMMAND_VALUE_OPTIONS.get(cmd, cli_runtime._VALUE_OPTIONS)
    assert cli_parser.find_help_index(tokens, value_options, cli_runtime.HELP_TOKENS) == expected


def test_cli_parser_does_not_own_runtime_command_metadata():
    for name in ('HELP_TOKENS', '_VALUE_OPTIONS', '_COMMAND_VALUE_OPTIONS'):
        assert hasattr(cli_runtime, name)
        assert not hasattr(cli_parser, name)
