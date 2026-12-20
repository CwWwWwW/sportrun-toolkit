#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 统一命令行入口。

  sportrun              启动交互界面（之后命令不带 sportrun 前缀）
  sportrun <命令> ...   一次性执行（兼容旧用法）
  sportrun -help        查看分级命令菜单
"""
from __future__ import annotations

import os
import sys

from . import cli_runtime

USAGE = """SportRun CLI

用法:
  sportrun                        启动交互界面（之后命令不再写 sportrun 前缀）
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

MODULES = cli_runtime.MODULES
SPECIAL = cli_runtime.SPECIAL
_AUTOFLOW_FLAGS = cli_runtime.AUTOFLOW_FLAGS


def _normalize(argv):
    return cli_runtime.normalize_argv(argv)


def _help_requested(argv):
    return bool(argv and argv[0] in ('-h', '--help', '-help', 'help', '?'))


def _exit_code(exc):
    return cli_runtime.exit_code(exc)


def _usage_error(command, message):
    return cli_runtime.print_usage_error(command, message)


def _requires_business_gate(cmd: str, rest: list[str]) -> bool:
    return cli_runtime.requires_business_gate(cmd, rest)


def _emit_gate_failure(exc, rest: list[str]) -> int:
    return cli_runtime.emit_gate_failure(exc, rest)


def _check_device_gate():
    return cli_runtime.check_device_gate()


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
    """只调整当前进程的输出编码；argparse 友好化在执行 handler 时局部启用。"""
    try:
        if not sys.stdout.isatty():
            enc = _pick_output_encoding()
            for stream in (sys.stdin, sys.stdout, sys.stderr):
                if hasattr(stream, 'reconfigure'):
                    stream.reconfigure(encoding=enc, errors='replace')
    except Exception:
        pass


def dispatch(argv, startup=True):
    """兼容入口：规划并执行一次命令；实现位于 cli_runtime。"""
    _prepare_io()
    return cli_runtime.dispatch(argv, startup=startup)


def main(argv=None):
    _prepare_io()
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        if not args:
            from . import shell
            return shell.main()
        return cli_runtime.dispatch(args, startup=True)
    except KeyboardInterrupt:
        print('已中断。', file=sys.stderr)
        return 130
    except BrokenPipeError:
        return 0


if __name__ == '__main__':
    sys.exit(main())
