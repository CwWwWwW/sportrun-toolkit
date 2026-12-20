"""CLI 命令规划与执行边界。

``resolve_request`` 是纯函数：只做别名展开、帮助判定和门禁分类，不导入
业务模块、不写文件、不联网。``execute_plan`` 才延迟导入 handler 并执行。
"""
from __future__ import annotations

import dataclasses
import importlib
import json
import sys

from . import cli_help, cli_parser, errors
from .cli_parser import friendly_argparse

MODULES = {
    'api': 'api', 'run': 'runner', 'morning': 'morning', 'verify': 'verify',
    'bootstrap': 'bootstrap', 'keys': 'keys', 'creds': 'credentials',
    'account': 'accounts', 'group': 'groups', 'doctor': 'doctor',
    'privacy': 'privacy', 'opsec': 'opsec', 'trace': 'opsec', 'db': 'db',
    'multi': 'multirun', 'repair': 'repair', 'detect': 'repair',
    'net': 'netcheck', 'device': 'device_cli', 'proxy': 'proxy_cli',
}
SPECIAL = {'shell', 'flows', 'stages', 'auto', 'init', 'status', 'guide'}
AUTOFLOW_FLAGS = {
    '--wait', '--now', '--dry-run', '--campus', '--pace', '--km',
    '--yes', '--install-tasks', '--offline', '--mask',
}
HELP_TOKENS = ('-h', '--help', '-help', '?')
_TOP_HELP_TOKENS = ('help',) + HELP_TOKENS
_VALUE_OPTIONS = {
    '--account', '--accounts', '--appid', '--call', '--campus', '--config',
    '--days', '--field', '--from', '--group', '--in', '--invoke', '--km',
    '--method', '--name', '--note', '--openid', '--out', '--pace', '--params',
    '--platform', '--port', '--profile-id', '--run-file', '--school',
    '--sign-fields', '--sign-key', '--sql', '--target', '--task', '--timeout',
    '--to', '--userid', '--watch',
}
# Per-command value-taking options used only for help detection.  The same
# spelling can be a boolean flag on another command (``--watch`` is a flag for
# ``morning`` but takes seconds for ``verify``), so a global union would turn
# e.g. ``morning --watch --help`` into a handler invocation.  Commands not
# listed here fall back to the legacy union above.
_COMMAND_VALUE_OPTIONS = {
    'auto': frozenset({'--campus', '--pace', '--km'}),
    'init': frozenset({'--campus', '--pace', '--km'}),
    'status': frozenset({'--campus', '--pace', '--km'}),
    'guide': frozenset({'--campus', '--pace', '--km'}),
    'run': frozenset({'--campus', '--pace', '--km'}),
    'multi': frozenset({'--task', '--accounts', '--group', '--campus', '--pace', '--km'}),
    'verify': frozenset({'--watch'}),
    'morning': frozenset(),
    'api': frozenset({
        '--config', '--invoke', '--params', '--sign-fields', '--sign-key',
        '--call', '--method', '--run-file',
    }),
    'db': frozenset({'--account', '--field', '--out', '--in', '--sql'}),
    'account': frozenset({
        '--openid', '--userid', '--name', '--school', '--note', '--group', '--timeout',
    }),
    'group': frozenset({'--note', '--from', '--to'}),
    'device': frozenset({'--account', '--profile-id', '--platform'}),
    'proxy': frozenset({'--port'}),
    'privacy': frozenset({'--days'}),
    'creds': frozenset({'--name'}),
    'repair': frozenset({'--target'}),
    'detect': frozenset({'--target'}),
    'bootstrap': frozenset(),
    'doctor': frozenset(),
    'net': frozenset(),
    'opsec': frozenset(),
    'keys': frozenset(),
    'trace': frozenset(),
    'help': frozenset(),
    'flows': frozenset(),
    'version': frozenset(),
    'shell': frozenset(),
}

# Commands whose startup preflight must not repair/migrate the database.
# They are local views, guidance, diagnostics, or gate-only commands.
_STARTUP_APPLY_FALSE_COMMANDS = frozenset({
    'guide', 'status', 'detect', 'doctor', 'proxy', 'net',
})
# Explicit subcommands that only read the canonical database (or need no DB
# maintenance) and therefore must not mutate it during startup preflight.
_STARTUP_APPLY_FALSE_SUBCOMMANDS = {
    'db': frozenset({'info', 'list', 'show', 'verify', 'query'}),
    'account': frozenset({'list', 'show'}),
    'group': frozenset({'list', 'show'}),
    'device': frozenset({'list', 'show', 'catalog'}),
}


@dataclasses.dataclass(frozen=True)
class CommandPlan:
    kind: str
    argv: tuple[str, ...] = ()
    command: str = ''
    args: tuple[str, ...] = ()
    auto_argv: tuple[str, ...] = ()
    help_target: str = ''
    version_detail: bool = False
    error_kind: str = ''
    message: str = ''
    exit_code: int = 0
    read_only: bool = True
    business_gate: bool = False
    device_probe: bool = False
    # True only when the CLI startup preflight may repair/migrate the DB.
    # Default False keeps synthesized/unknown plans on the no-write side.
    startup_apply: bool = False


def normalize_argv(argv):
    argv = list(argv)
    if argv and argv[0].lstrip('-') in ('repair', 'detect') and argv[0].startswith('-'):
        argv[0] = argv[0].lstrip('-')
    return argv


def _option_region(tokens):
    """Return tokens before the first ``--`` option terminator."""
    return cli_parser.option_region(tokens)


def _find_help_index(tokens, cmd=''):
    value_options = _COMMAND_VALUE_OPTIONS.get(cmd, _VALUE_OPTIONS)
    return cli_parser.find_help_index(tokens, value_options, HELP_TOKENS)


def _subcommand_names(cmd):
    names = set(cli_help.SUBCOMMANDS.get(cmd, {}))
    spec = cli_help.command_spec(cmd)
    if spec:
        for label, _description in spec.get('subs') or []:
            token = label.split()[0] if label.split() else ''
            if token:
                names.add(token)
    return names


def _help_target_for(cmd, before_help):
    if cmd not in cli_help.COMMAND_NAMES and cmd not in MODULES:
        return ''
    if before_help and not before_help[0].startswith('-'):
        names = _subcommand_names(cmd)
        spec = cli_help.command_spec(cmd) or {}
        if before_help[0] in names or (spec.get('subs') or []):
            return '%s %s' % (cmd, before_help[0])
    return cmd


def requires_business_gate(cmd: str, rest: list[str]) -> bool:
    """Return True for commands that may perform normal project networking."""
    rest = _option_region(rest)
    if cmd.startswith('-'):
        return True
    if cmd in ('run', 'morning', 'verify', 'auto', 'status'):
        return not (cmd == 'status' and '--offline' in rest)
    if cmd == 'api':
        return '--registry' not in rest
    if cmd == 'net':
        return '--offline' not in rest
    if cmd == 'multi':
        return True
    if cmd == 'trace':
        return True
    if cmd == 'opsec':
        return '--trace' in rest or '--egress' in rest
    return False


def _is_read_only(cmd: str, rest: list[str]) -> bool:
    """Conservative classification for callers; never used to bypass a gate.

    ``--dry-run`` is not a read-only promise: legacy run/auto/init handlers can
    network or write. Unknown commands and any operation whose side effects
    have not been proven stay ``False``. Only the explicitly local, no-write
    proxy status and offline net summary are currently classified as read-only.
    """
    rest = _option_region(rest)
    if cmd in ('proxy',) and rest and rest[0] == 'status':
        return True
    if cmd == 'net' and rest and rest[0] == 'test' and '--offline' in rest:
        return True
    return False


def _startup_apply(cmd: str, rest: list[str]) -> bool:
    """Whether the startup preflight may repair/migrate the database.

    This is deliberately independent from :func:`_is_read_only`: the latter is
    a conservative promise for callers and must never authorize writes.  This
    switch governs only the legacy DB ``startup_check(apply=...)`` argument.

    Write/business commands keep the historical default ``True``.  It becomes
    ``False`` for:

    * any plan whose option region (tokens before the first ``--``) contains
      ``--dry-run``;
    * ``guide/status/detect/doctor/proxy/net``;
    * explicit read-only / no-maintenance subcommands listed in
      ``_STARTUP_APPLY_FALSE_SUBCOMMANDS``.

    Tokens after ``--`` are positional values and never change this policy.
    """
    option_region = _option_region([cmd] + list(rest))
    if '--dry-run' in option_region:
        return False
    if cmd in _STARTUP_APPLY_FALSE_COMMANDS:
        return False
    read_only_subcommands = _STARTUP_APPLY_FALSE_SUBCOMMANDS.get(cmd, ())
    if rest and rest[0] in read_only_subcommands:
        return False
    return True


def _error_plan(argv, *, error_kind, message='', command=''):
    return CommandPlan(
        kind='error', argv=tuple(argv), command=command, error_kind=error_kind,
        message=message, exit_code=errors.EXIT_USAGE,
    )


def resolve_request(argv) -> CommandPlan:
    raw = normalize_argv(list(argv))
    raw = cli_help.expand_legacy(raw)
    if not raw:
        return CommandPlan(kind='help', argv=())
    head = raw[0]
    if head == '-V':
        return CommandPlan(kind='version', argv=tuple(raw))
    if head in ('--version', 'version'):
        return CommandPlan(kind='version', argv=tuple(raw), version_detail=True)
    if head in _TOP_HELP_TOKENS:
        target = ' '.join(raw[1:])
        if target in ('flows', 'stages'):
            return CommandPlan(kind='flows', argv=tuple(raw))
        if target == 'version':
            return CommandPlan(kind='version', argv=tuple(raw))
        return CommandPlan(kind='help', argv=tuple(raw), help_target=target)
    if head in ('flows', 'stages'):
        return CommandPlan(kind='flows', argv=tuple(raw))
    if head == 'shell' and len(raw) > 1 and raw[1] in HELP_TOKENS:
        return CommandPlan(kind='help', argv=tuple(raw))

    help_index = _find_help_index(raw[1:], head) if len(raw) > 1 else None
    if help_index is not None:
        before = raw[1:1 + help_index]
        target = _help_target_for(head, before)
        return CommandPlan(kind='help', argv=tuple(raw), help_target=target)

    try:
        normalized = cli_help.normalize_argv(raw)
    except cli_help.CliUsageError as exc:
        return _error_plan(raw, error_kind='usage', message=str(exc), command=raw[0])
    cmd, rest = normalized[0], normalized[1:]
    allowed = set(cli_help.COMMAND_NAMES) | set(MODULES) | SPECIAL | {'shell'}
    if cmd not in allowed and not cmd.startswith('-'):
        return _error_plan(raw, error_kind='unknown_command', command=cmd)
    if cmd.startswith('-') and cmd not in AUTOFLOW_FLAGS:
        return _error_plan(raw, error_kind='unknown_option', command=cmd)

    read_only = _is_read_only(cmd, rest)
    business_gate = requires_business_gate(cmd, rest)
    device_probe = cmd == 'device' and bool(rest) and rest[0] == 'resolve'
    common = {
        'argv': tuple(normalized),
        'command': cmd,
        'args': tuple(rest),
        'read_only': read_only,
        'business_gate': business_gate,
        'device_probe': device_probe,
    }
    if cmd == 'shell':
        return CommandPlan(kind='shell', **common)
    startup_apply = _startup_apply(cmd, list(rest))
    if cmd.startswith('-'):
        return CommandPlan(
            kind='autoflow', auto_argv=('auto',) + tuple(normalized),
            startup_apply=startup_apply, **common,
        )
    if cmd in ('auto', 'init', 'status', 'guide'):
        return CommandPlan(
            kind='autoflow', auto_argv=tuple(normalized),
            startup_apply=startup_apply, **common,
        )
    if cmd in MODULES:
        return CommandPlan(kind='handler', startup_apply=startup_apply, **common)
    return _error_plan(raw, error_kind='unknown_command', command=cmd)


def exit_code(exc):
    """把 SystemExit.code 规范为整数，避免字符串 code 冒泡成崩溃。"""
    return errors.system_exit_code(exc)


def print_usage_error(command, message):
    print('用法错误（sportrun %s）: %s' % (command, message), file=sys.stderr)
    print('输入 help %s 查看用法，或 help 查看命令列表。' % command, file=sys.stderr)
    return errors.EXIT_USAGE


def _emit_error(plan):
    if plan.error_kind == 'unknown_command':
        print('错误: 未知命令 "%s"' % plan.command, file=sys.stderr)
        hint = cli_help.suggest(plan.command)
        if hint:
            print('你是不是想运行: sportrun %s' % hint, file=sys.stderr)
        print('输入 help 查看命令列表；例如 sportrun db info / sportrun detect。', file=sys.stderr)
        return errors.EXIT_USAGE
    if plan.error_kind == 'usage':
        return print_usage_error(plan.command, plan.message)
    if plan.error_kind == 'unknown_option':
        print('用法错误（sportrun）: 未知选项: %s' % plan.command, file=sys.stderr)
        print('输入 help 查看命令列表。', file=sys.stderr)
        return errors.EXIT_USAGE
    print('用法错误（sportrun）', file=sys.stderr)
    return errors.EXIT_USAGE


def emit_gate_failure(exc, rest):
    result = {'status': exc.status, 'reason': exc.reason, 'next_action': exc.next_action}
    if not sys.stdin.isatty() or '--json' in rest:
        print(json.dumps(result, ensure_ascii=False))
    print('[proxy] %s' % exc, file=sys.stderr)
    print('[proxy] 下一步: %s' % exc.next_action, file=sys.stderr)
    return errors.EXIT_USAGE


def check_device_gate():
    """兼容旧行为的新账号设备闸门，直至存储/设备模块接管此规则。"""
    from . import config as _cfgmod, db as _dbmod, device as _devmod
    try:
        cfg = _cfgmod.load_strict()
    except Exception:
        return None
    openid = str((cfg or {}).get('openid') or '')
    if not openid or not _dbmod.MASTER_PATH.exists():
        return None
    try:
        row = _dbmod.get_account(openid)
        required = bool(row and _devmod.is_device_setup_required(row))
    except Exception as exc:
        print('[device] 无法确认账号设备状态，已拒绝业务命令: %s' % errors.public_message(exc),
              file=sys.stderr)
        return errors.EXIT_USAGE
    if not required:
        return None
    alias = row.get('alias') or row.get('userid') or openid[-6:]
    if not sys.stdin.isatty():
        print(json.dumps({
            'status': 'needs_device_resolution',
            'next_action': 'sportrun device resolve --account %s' % alias,
        }, ensure_ascii=False))
    print('[device] 账号尚未完成设备选项解析，已阻止业务命令。', file=sys.stderr)
    print('[device] 请先运行: sportrun device resolve --account %s' % alias, file=sys.stderr)
    return errors.EXIT_USAGE


def _legacy_gates(plan):
    if plan.kind not in ('handler', 'autoflow'):
        return None
    if not (plan.business_gate or plan.device_probe):
        return None
    proxy_bridge = importlib.import_module('sportrun.proxy_bridge')
    proxy_bridge.begin_command()
    try:
        proxy_bridge.require_scope('business' if plan.business_gate else 'device')
    except proxy_bridge.ProxyGateError as exc:
        return emit_gate_failure(exc, list(plan.args))
    if plan.business_gate:
        return check_device_gate()
    return None


def _invoke_autoflow(plan):
    try:
        autoflow = importlib.import_module('sportrun.autoflow')
    except SystemExit as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % exit_code(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    except Exception as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % errors.public_message(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    with friendly_argparse():
        try:
            return autoflow.main(list(plan.auto_argv)) or 0
        except SystemExit as exc:
            return exit_code(exc)
        except errors.CommandError as exc:
            print('%s: %s' % (getattr(exc, 'code', 'error'), errors.public_message(exc)), file=sys.stderr)
            return exc.exit_code
        except BrokenPipeError:
            return errors.EXIT_OK
        except Exception as exc:
            print('命令执行异常: %s' % errors.public_message(exc), file=sys.stderr)
            return errors.EXIT_FAIL


def _invoke_handler(plan):
    try:
        mod = importlib.import_module('sportrun.' + MODULES[plan.command])
    except SystemExit as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % exit_code(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    except Exception as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % errors.public_message(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    old_argv = sys.argv
    try:
        with friendly_argparse():
            if plan.command in ('repair', 'detect'):
                return mod.main([plan.command] + list(plan.args)) or 0
            sys.argv = [plan.command] + list(plan.args)
            return mod.main() or 0
    except SystemExit as exc:
        return exit_code(exc)
    except errors.CommandError as exc:
        print('%s: %s' % (getattr(exc, 'code', 'error'), errors.public_message(exc)), file=sys.stderr)
        return exc.exit_code
    except BrokenPipeError:
        return errors.EXIT_OK
    except KeyboardInterrupt:
        raise
    except Exception as exc:
        print('命令执行异常: %s' % errors.public_message(exc), file=sys.stderr)
        return errors.EXIT_FAIL
    finally:
        sys.argv = old_argv


def run_startup_preflight(apply=True):
    """Run the legacy DB startup check once and print its safe warnings.

    A startup failure (including a broken/missing DB module) is reported with
    a safe message and never blocks the current command.  The caller decides
    whether this is a handler/autoflow command; pure help/version/flows/error
    plans never reach this function.
    """
    try:
        db = importlib.import_module('sportrun.db')
        report = db.startup_check(apply=apply)
    except SystemExit as exc:
        print('[db] 启动检查失败（不影响当前命令）: %s' % errors.public_message(exc),
              file=sys.stderr)
        return
    except Exception as exc:
        print('[db] 启动检查失败（不影响当前命令）: %s' % errors.public_message(exc),
              file=sys.stderr)
        return
    try:
        warnings = report.get('warnings') if isinstance(report, dict) else None
        if isinstance(warnings, str):
            warnings = [warnings]
        shown = [str(item) for item in list(warnings or [])[:3]]
    except Exception:
        shown = []
    if shown:
        print('[db] 启动检查警告: %s' % '; '.join(shown), file=sys.stderr)


def refresh_runner_config():
    """Refresh an already-loaded runner snapshot; never import the runner.

    Long-lived interactive sessions reuse the runner module across commands.
    External config/credential changes are picked up by calling its
    ``reload_config`` only when that module is already in ``sys.modules``.
    Refresh failures are swallowed silently: they must not abort the command
    or echo configuration values.
    """
    runner = sys.modules.get('sportrun.runner')
    if runner is None:
        return
    try:
        runner.reload_config()
    except SystemExit:
        pass
    except Exception:
        pass


def execute_plan(plan: CommandPlan, startup=True):
    if plan.kind == 'version':
        cli_help.print_version(detail=plan.version_detail)
        return errors.EXIT_OK
    if plan.kind == 'help':
        if plan.help_target:
            return cli_help.print_command_help(plan.help_target)
        cli_help.print_help()
        return errors.EXIT_OK
    if plan.kind == 'flows':
        cli_help.print_flows()
        return errors.EXIT_OK
    if plan.kind == 'error':
        return _emit_error(plan)
    if plan.kind == 'shell':
        # Compose the interactive UI here so cli_runtime never imports the
        # shell facade (which imports cli_runtime for its direct-call seam).
        # Import lazily to keep help/version/flows free of UI/db imports.
        from . import shell_context, shell_ui
        args = list(plan.args)
        if not args and startup:
            shell_context.interactive_preflight(run_startup_preflight)
        return shell_ui.run_session(
            argv=args, startup=startup, execute=dispatch,
            banner_fn=shell_context.banner,
            context_fn=shell_context.context,
            split_fn=shell_ui.split_line,
            hint_fn=shell_ui.hint,
        ) or 0
    if plan.kind not in ('handler', 'autoflow'):
        return errors.EXIT_USAGE
    if startup:
        run_startup_preflight(apply=plan.startup_apply)
    refresh_runner_config()
    try:
        gate_result = _legacy_gates(plan)
    except SystemExit as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % exit_code(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    except Exception as exc:
        print('命令加载失败（可能是依赖缺失）: %s' % errors.public_message(exc), file=sys.stderr)
        return errors.EXIT_LOAD
    if gate_result is not None:
        return gate_result
    if plan.kind == 'autoflow':
        return _invoke_autoflow(plan)
    if plan.kind == 'handler':
        return _invoke_handler(plan)
    return errors.EXIT_USAGE


def dispatch(argv, startup=True):
    return execute_plan(resolve_request(argv), startup=startup)
