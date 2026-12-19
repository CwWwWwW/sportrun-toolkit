#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 统一命令行入口。

  sportrun              启动交互界面（之后命令不带 sportrun 前缀）
  sportrun <命令> ...   一次性执行（兼容旧用法）
  sportrun -help        查看分级命令菜单
"""
import argparse
import json
import os
import re
import sys

from . import cli_help

USAGE = """SportRun CLI

用法:
  sportrun                        启动交互界面（之后命令不带 sportrun 前缀）
  sportrun <命令> [子命令] [选项]  一次性执行
  sportrun help [命令]            查看帮助（等价 <命令> --help）
  sportrun --version / -V         查看版本

常用示例:
  sportrun init
  sportrun db info
  sportrun detect
  sportrun repair --yes
  sportrun multi plan --accounts all
  sportrun run check

文档: docs/CLI.md / docs/USAGE.md
"""


MODULES = {'api': 'api', 'run': 'runner', 'morning': 'morning', 'verify': 'verify',
           'bootstrap': 'bootstrap', 'keys': 'keys', 'creds': 'credentials',
           'account': 'accounts', 'group': 'groups', 'doctor': 'doctor',
           'privacy': 'privacy', 'opsec': 'opsec', 'trace': 'opsec', 'db': 'db',
           'multi': 'multirun', 'repair': 'repair', 'detect': 'repair', 'net': 'netcheck',
           'device': 'device_cli', 'proxy': 'proxy_cli'}
SPECIAL = {'shell', 'flows', 'stages', 'auto', 'init', 'status', 'guide'}


_FRIENDLY_ARGPARSE_INSTALLED = False
_PROG_DROP = {'python.exe', 'python', 'py', '-m', 'sportrun.cli', 'sportrun.exe', 'sportrun', 'cli.py'}


def _friendly_prog(prog):
    """把 argparse 的 prog（可能含 python.exe / -m 等启动器信息）规范成 sportrun 命令。"""
    raw = str(prog or '').strip()
    if not raw:
        return 'sportrun'
    if raw.startswith('sportrun'):
        return raw
    kept = []
    for token in raw.split():
        name = token.replace('\\', '/').rsplit('/', 1)[-1]
        if name.lower() in _PROG_DROP or name.endswith('cli.py'):
            continue
        kept.append(name)
    return 'sportrun' + (' ' + ' '.join(kept) if kept else '')


def _friendly_argparse_message(message):
    """把 argparse 常见英文报错翻译为中文提示。"""
    msg = str(message).strip()
    if msg.startswith('the following arguments are required: cmd'):
        return '缺少子命令（例如 init / info / list；输入 help db 查看用法）'
    rules = (
        (r'the following arguments are required: (.+)', r'缺少必需参数: \1'),
        (r'unrecognized arguments: (.+)', r'未知参数: \1'),
        (r"argument ([^:]+): invalid choice: ['\"]?([^'\"]+)['\"]? \(choose from (.+)\)",
         r'参数 \1 取值无效: \2（可选: \3）'),
        (r'argument ([^:]+): expected one argument', r'参数 \1 缺少值'),
        (r'argument ([^:]+): invalid int value: (.+)', r'参数 \1 需要整数，收到: \2'),
        (r'argument ([^:]+): invalid float value: (.+)', r'参数 \1 需要数字，收到: \2'),
        (r'argument ([^:]+): not allowed with argument (.+)', r'参数 \1 不能与 \2 同时使用'),
        (r'ambiguous option: (.+) could match (.+)', r'参数 \1 有歧义（可匹配: \2）'),
    )
    for pattern, repl in rules:
        new = re.sub(pattern, repl, msg)
        if new != msg:
            return new
    return msg


def _friendly_hint(prog):
    parts = _friendly_prog(prog).split()
    if len(parts) > 1:
        return '输入 help %s 查看用法，或 help 查看命令列表。' % parts[1]
    return '输入 help 查看命令列表，或 help <命令> 查看用法。'


def _install_argparse_friendly():
    """统一 argparse 报错为中文，并去掉 python.exe/-m 等启动器 prog 前缀。"""
    global _FRIENDLY_ARGPARSE_INSTALLED
    if _FRIENDLY_ARGPARSE_INSTALLED:
        return
    try:
        original_format_usage = argparse.ArgumentParser.format_usage
        original_format_help = argparse.ArgumentParser.format_help

        def friendly_error(self, message):
            msg = _friendly_argparse_message(message)
            prog = _friendly_prog(getattr(self, 'prog', ''))
            print('用法错误（%s）: %s' % (prog, msg), file=sys.stderr)
            print(_friendly_hint(prog), file=sys.stderr)
            raise SystemExit(2)

        def friendly_format_usage(self):
            text = original_format_usage(self)
            raw = str(getattr(self, 'prog', '') or '')
            friendly = _friendly_prog(raw)
            if raw and friendly != raw:
                text = text.replace(raw, friendly, 1)
            return text

        def friendly_format_help(self):
            text = original_format_help(self)
            for old, new in (('usage: ', '用法: '),
                             ('positional arguments:', '位置参数:'),
                             ('optional arguments:', '选项:'),
                             ('options:', '选项:'),
                             ('show this help message and exit', '显示帮助并退出')):
                text = text.replace(old, new)
            return text

        argparse.ArgumentParser.error = friendly_error
        argparse.ArgumentParser.format_usage = friendly_format_usage
        argparse.ArgumentParser.format_help = friendly_format_help
    except Exception:
        pass
    _FRIENDLY_ARGPARSE_INSTALLED = True


def _pick_output_encoding(platform=None, is_tty=None, env=None, console_cp=None):
    """选择与父终端/管道匹配的输出编码；可用 SPORTRUN_IO_ENCODING 显式覆盖。"""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    is_tty = (sys.stdout.isatty() if is_tty is None else is_tty)
    override = env.get('SPORTRUN_IO_ENCODING') or ''
    if override:
        return override
    if platform != 'win32' or is_tty:
        return 'utf-8'
    configured = env.get('PYTHONIOENCODING') or ''
    if configured:
        return configured.split(':', 1)[0] or 'utf-8'
    if str(env.get('PYTHONUTF8') or '').lower() in ('1', 'true', 'yes'):
        return 'utf-8'
    if console_cp is None:
        try:
            import ctypes
            console_cp = int(ctypes.windll.kernel32.GetConsoleOutputCP())
        except Exception:
            console_cp = 0
    if console_cp and console_cp != 65001:
        return 'cp%d' % console_cp
    return 'utf-8'


def _prepare_io():
    _install_argparse_friendly()
    try:
        if not sys.stdout.isatty():
            enc = _pick_output_encoding()
            for stream in (sys.stdin, sys.stdout, sys.stderr):
                if hasattr(stream, 'reconfigure'):
                    stream.reconfigure(encoding=enc, errors='replace')
    except Exception:
        pass


def _normalize(argv):
    argv = list(argv)
    if argv and argv[0].lstrip('-') in ('repair', 'detect') and argv[0].startswith('-'):
        argv[0] = argv[0].lstrip('-')
    return argv


def _help_requested(argv):
    return bool(argv and argv[0] in ('-h', '--help', '-help', 'help', '?'))


_AUTOFLOW_FLAGS = {'--wait', '--now', '--dry-run', '--campus', '--pace', '--km',
                   '--yes', '--install-tasks', '--offline', '--mask'}


def _exit_code(exc):
    """把 SystemExit 的 code 规范成 int（字符串 code 不崩）。"""
    code = getattr(exc, 'code', None)
    if code is None:
        return 0
    if isinstance(code, int):
        return code
    print(str(code), file=sys.stderr)
    return 1


def _usage_error(command, message):
    print('用法错误（sportrun %s）: %s' % (command, message), file=sys.stderr)
    print('输入 help %s 查看用法，或 help 查看命令列表。' % command, file=sys.stderr)
    return 2


def _requires_business_gate(cmd: str, rest: list[str]) -> bool:
    """Return True for commands that may perform normal project networking."""
    if cmd.startswith('-'):
        return True
    if cmd in ('run', 'morning', 'verify', 'auto', 'status'):
        return not (cmd == 'status' and '--offline' in rest)
    if cmd == 'api':
        return '--registry' not in rest
    if cmd == 'net':
        return '--offline' not in rest
    if cmd == 'multi':
        # normalize_argv turns the canonical `multi plan` into --dry-run. A
        # value such as `--accounts plan` must never look like the subcommand.
        return '--dry-run' not in rest
    if cmd == 'trace':
        return True
    if cmd == 'opsec':
        return '--trace' in rest or '--egress' in rest
    return False


def _emit_gate_failure(exc, rest: list[str]) -> int:
    result = {'status': exc.status, 'reason': exc.reason, 'next_action': exc.next_action}
    if not sys.stdin.isatty() or '--json' in rest:
        print(json.dumps(result, ensure_ascii=False))
    print('[proxy] %s' % exc, file=sys.stderr)
    print('[proxy] 下一步: %s' % exc.next_action, file=sys.stderr)
    return 2


def _check_device_gate() -> int | None:
    """Keep the existing fixed device-resolution gate fail closed."""
    from . import config as _cfgmod, db as _dbmod, device as _devmod
    try:
        cfg = _cfgmod.load_strict()
    except Exception:
        # Let the command itself report a malformed configuration.
        return None
    openid = str((cfg or {}).get('openid') or '')
    if not openid or not _dbmod.MASTER_PATH.exists():
        return None
    try:
        row = _dbmod.get_account(openid)
        required = bool(row and _devmod.is_device_setup_required(row))
    except Exception as exc:
        print('[device] 无法确认账号设备状态，已拒绝业务命令: %s' % exc, file=sys.stderr)
        return 2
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
    return 2


def dispatch(argv, startup=True):
    """执行一条命令；交互界面和外部一次性调用共用。

    命令结构模仿主流 CLI（ruff/uv/cargo/git）：
      sportrun [--version] [--help] <command> [subcommand] [options]
    旧参数写法（run --check 等）保持兼容。
    """
    _prepare_io()
    argv = _normalize(argv)
    argv = cli_help.expand_legacy(argv)
    if not argv:
        cli_help.print_help()
        return 0
    if argv[0] == '-V':
        cli_help.print_version()
        return 0
    if argv[0] in ('--version', 'version'):
        cli_help.print_version(detail=True)
        return 0
    if argv[0] in ('help', '-h', '--help', '-help', '?'):
        target = ' '.join(argv[1:])
        if target in ('flows', 'stages'):
            cli_help.print_flows()
            return 0
        if target == 'version':
            cli_help.print_version()
            return 0
        if target:
            parts = target.split()
            if len(parts) > 1 and parts[0] in cli_help.COMMAND_NAMES:
                return dispatch(parts + ['--help'], startup=False)
            return cli_help.print_command_help(target)
        cli_help.print_help()
        return 0
    if argv[0] in ('flows', 'stages'):
        cli_help.print_flows()
        return 0
    if argv[0] == 'shell' and len(argv) > 1 and argv[1] in ('-h', '--help', '-help', 'help', '?'):
        cli_help.print_help()
        return 0
    try:
        argv = cli_help.normalize_argv(argv)
    except cli_help.CliUsageError as e:
        return _usage_error(argv[0], str(e))
    cmd = argv[0]
    rest = argv[1:]
    help_tokens = ('-h', '--help', '-help', '?')
    native_sub = cmd in ('db', 'account', 'group')
    if native_sub:
        # 原生 argparse 子命令：help flag 交给模块，但不做 startup 写库
        if any(tok in help_tokens for tok in rest):
            startup = False
    elif any(tok in help_tokens for tok in rest):
        # 非原生命令：-h/--help 一旦出现即纯帮助；不把选项值 "help" 当帮助
        if cmd in cli_help.COMMAND_NAMES:
            return cli_help.print_command_help(cmd)
        cli_help.print_help()
        return 0
    allowed = set(cli_help.COMMAND_NAMES) | set(MODULES) | SPECIAL | {'shell'}
    if cmd not in allowed and not cmd.startswith('-'):
        hint = cli_help.suggest(cmd)
        print('错误: 未知命令 "%s"' % cmd, file=sys.stderr)
        if hint:
            print('你是不是想运行: sportrun %s' % hint, file=sys.stderr)
        print('输入 help 查看命令列表；例如 sportrun db info / sportrun detect。', file=sys.stderr)
        return 2
    if cmd.startswith('-') and cmd not in _AUTOFLOW_FLAGS:
        print('用法错误（sportrun）: 未知选项: %s' % cmd, file=sys.stderr)
        print('输入 help 查看命令列表。', file=sys.stderr)
        return 2
    read_only_subs = {'db': {'info', 'list', 'show', 'verify', 'query'},
                      'account': {'list', 'show'},
                      'group': {'list', 'show'},
                      'device': {'list', 'show', 'catalog'},
                      'proxy': {'setup', 'test', 'status'}}
    subcmd = rest[0] if rest and not rest[0].startswith('-') else ''
    read_only = cmd.lstrip('-') in ('detect', 'help', 'flows', 'guide', 'version', 'status', 'doctor')
    read_only = read_only or subcmd in read_only_subs.get(cmd, set())
    if cmd == 'multi' and (subcmd == 'plan' or '--dry-run' in rest):
        read_only = True
    if '--dry-run' in rest:
        read_only = True  # dry-run 只读：不做数据库迁移等写操作
    if startup:
        try:
            from . import db as dbmod
            report = dbmod.startup_check(apply=not read_only)
            if report.get('warnings'):
                print('[db] 启动检查警告: %s' % '; '.join(report['warnings'][:3]), file=sys.stderr)
        except Exception as e:
            print('[db] 启动检查失败（不影响当前命令）: %s' % e, file=sys.stderr)
    if 'sportrun.runner' in sys.modules:
        try:
            sys.modules['sportrun.runner'].reload_config()
        except Exception:
            pass
    # Fixed order: proxy port lease first, then device identity/profile.
    from . import proxy_bridge
    proxy_bridge.begin_command()
    business_gate = _requires_business_gate(cmd, rest)
    device_probe = cmd == 'device' and bool(rest) and rest[0] == 'resolve'
    if business_gate or device_probe:
        try:
            proxy_bridge.require_scope('business' if business_gate else 'device')
        except proxy_bridge.ProxyGateError as exc:
            return _emit_gate_failure(exc, rest)
    if business_gate:
        denied = _check_device_gate()
        if denied is not None:
            return denied
    if cmd == 'shell':
        from . import shell
        return shell.main(rest, startup=False)
    if cmd.startswith('-'):
        if cmd not in _AUTOFLOW_FLAGS:
            print('用法错误（sportrun）: 未知选项: %s' % cmd, file=sys.stderr)
            print('输入 help 查看命令列表。', file=sys.stderr)
            return 2
        from . import autoflow as auto
        try:
            return auto.main(['auto'] + argv) or 0
        except SystemExit as e:
            return _exit_code(e)
    if cmd in ('auto', 'init', 'status', 'guide'):
        from . import autoflow as auto
        try:
            return auto.main(argv) or 0
        except SystemExit as e:
            return _exit_code(e)
    if cmd not in MODULES:
        print('未知命令: %s' % cmd)
        print('输入 help 查看命令列表。')
        return 2
    import importlib
    try:
        mod = importlib.import_module('sportrun.' + MODULES[cmd])
    except SystemExit as e:
        print('命令加载失败（可能是依赖缺失）: %s' % getattr(e, 'code', e), file=sys.stderr)
        return 3
    except Exception as e:
        print('命令加载失败（可能是依赖缺失）: %s' % e, file=sys.stderr)
        return 3
    old_argv = sys.argv
    try:
        if cmd in ('repair', 'detect'):
            return mod.main([cmd] + rest) or 0
        sys.argv = [cmd] + rest
        return mod.main() or 0
    except SystemExit as e:
        return _exit_code(e)
    except Exception as e:
        print('命令执行异常: %s' % e, file=sys.stderr)
        return 1
    finally:
        sys.argv = old_argv


def main(argv=None):
    _prepare_io()
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if not argv:
            from . import shell
            return shell.main()
        return dispatch(argv, startup=True)
    except KeyboardInterrupt:
        print('已中断。', file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0


if __name__ == '__main__':
    sys.exit(main())
