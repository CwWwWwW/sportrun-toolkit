#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 统一命令行入口。

  sportrun              启动交互界面（之后命令不带 sportrun 前缀）
  sportrun <命令> ...   一次性执行（兼容旧用法）
  sportrun -help        查看分级命令菜单
"""
import argparse
import re
import sys

USAGE = """SportRun CLI

启动方式：
  sportrun             启动交互界面，之后直接输入命令（不带 sportrun 前缀）
  sportrun -help       查看分级命令菜单
  sportrun <命令> ...  一次性执行，例如：sportrun db info

交互界面常用命令：
  -help                分级命令菜单
  help db              查看某个命令详情
  detect / repair      检测 / 修复（无对象=全部）
  db init/info/list    账号数据库
  db create/transfer   分库创建/转移
  db export/import-json 备份/迁移
  account / creds      账号/微信凭据
  run --check         健康跑检查
  run --run           立即健康跑
  multi --dry-run     多账号遍历预演
  status              状态
  exit                退出

一次性执行示例：
  sportrun init
  sportrun db info
  sportrun detect
  sportrun repair --yes
  sportrun multi --task health --accounts all --dry-run
"""


MODULES = {'api': 'api', 'run': 'runner', 'morning': 'morning', 'verify': 'verify',
           'bootstrap': 'bootstrap', 'keys': 'keys', 'creds': 'credentials',
           'account': 'accounts', 'doctor': 'doctor',
           'privacy': 'privacy', 'opsec': 'opsec', 'trace': 'opsec', 'db': 'db',
           'multi': 'multirun', 'repair': 'repair', 'detect': 'repair'}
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
        return '输入 help %s 查看用法，或 -help 查看命令菜单。' % parts[1]
    return '输入 -help 查看命令菜单，或 help <命令> 查看用法。'


def _install_argparse_friendly():
    """统一 argparse 报错为中文，并去掉 python.exe/-m 等启动器 prog 前缀。"""
    global _FRIENDLY_ARGPARSE_INSTALLED
    if _FRIENDLY_ARGPARSE_INSTALLED:
        return
    try:
        original_format_usage = argparse.ArgumentParser.format_usage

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

        argparse.ArgumentParser.error = friendly_error
        argparse.ArgumentParser.format_usage = friendly_format_usage
    except Exception:
        pass
    _FRIENDLY_ARGPARSE_INSTALLED = True


def _prepare_io():
    _install_argparse_friendly()
    try:
        if hasattr(sys.stdout, 'reconfigure') and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding='utf-8', errors='replace')
            sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass


def _normalize(argv):
    argv = list(argv)
    if argv and argv[0].lstrip('-') in ('repair', 'detect') and argv[0].startswith('-'):
        argv[0] = argv[0].lstrip('-')
    return argv


def _help_requested(argv):
    return bool(argv and argv[0] in ('-h', '--help', '-help', 'help', '?'))


def dispatch(argv, startup=True):
    """执行一条命令；交互界面和外部一次性调用共用。"""
    _prepare_io()
    argv = _normalize(argv)
    if not argv:
        try:
            from . import shell
            shell.print_menu()
        except Exception:
            print(USAGE)
        return 0
    if _help_requested(argv):
        try:
            from . import shell
            if len(argv) > 1:
                shell.print_command_help(argv[1])
            else:
                shell.print_menu()
        except Exception:
            print(USAGE)
        return 0
    if argv[0] in ('-V', '--version', 'version'):
        from . import __version__
        print('sportrun-toolkit %s' % __version__)
        return 0
    if argv[0] == 'shell' and len(argv) > 1 and _help_requested(argv[1:]):
        try:
            from . import shell
            shell.print_menu()
        except Exception:
            print(USAGE)
        return 0
    if not argv[0].startswith('-') and argv[0] not in SPECIAL and argv[0] not in MODULES:
        print('未知命令: %s' % argv[0])
        print('输入 -help 查看分级命令菜单；例如 db info / detect / run --check。')
        return 2
    read_only = argv[0].lstrip('-') in ('detect', 'help', '--help', '-h', '-help', 'flows', 'stages', 'guide')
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
    if argv[0] == 'shell':
        from . import shell
        return shell.main(argv[1:])
    if argv[0] in ('flows', 'stages'):
        from . import shell
        shell.print_flows()
        return 0
    if argv[0].startswith('-'):
        from . import autoflow as auto
        try:
            return auto.main(['auto'] + argv) or 0
        except SystemExit as e:
            return int(e.code or 0)
    if argv[0] in ('auto', 'init', 'status', 'guide'):
        from . import autoflow as auto
        try:
            return auto.main(argv) or 0
        except SystemExit as e:
            return int(e.code or 0)
    cmd = argv[0]
    rest = argv[1:]
    if cmd == 'trace':
        rest = ['--trace']
    import importlib
    try:
        mod = importlib.import_module('sportrun.' + MODULES[cmd])
    except Exception as e:
        print('命令加载失败（可能是依赖缺失）: %s' % e)
        return 3
    old_argv = sys.argv
    try:
        if cmd in ('repair', 'detect'):
            return mod.main([cmd] + rest) or 0
        sys.argv = [cmd] + rest
        return mod.main() or 0
    except SystemExit as e:
        return int(e.code or 0)
    except Exception as e:
        print('命令执行异常: %s' % e)
        return 1
    finally:
        sys.argv = old_argv


def main(argv=None):
    _prepare_io()
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        from . import shell
        return shell.main()
    return dispatch(argv, startup=True)


if __name__ == '__main__':
    sys.exit(main())