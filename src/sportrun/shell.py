#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun interactive CLI compatibility facade.

The loop lives in the generic shell_ui module and receives an executor callback;
this module keeps the existing public shell names and product UI helpers.
"""
import sys

from . import cli_help, cli_runtime, shell_context, shell_ui


NEXT_HINTS = shell_ui.NEXT_HINTS


def print_flows(stream=None):
    cli_help.print_flows(stream)


def print_menu(stream=None):
    cli_help.print_help(stream)


def print_command_help(name, stream=None):
    return cli_help.print_command_help(name, stream)


def _split(line):
    return shell_ui.split_line(line)


def _hint(tokens, rc):
    return shell_ui.hint(tokens, rc)


def _banner():
    return shell_context.banner()


def _ctx():
    return shell_context.context()


def execute_command(tokens, startup=False):
    """交互会话的命令执行接缝；不反向依赖 cli.py。"""
    return cli_runtime.dispatch(tokens, startup=startup)


def _interactive_preflight():
    """Compatibility wrapper; shared implementation lives in shell_context."""
    return shell_context.interactive_preflight(cli_runtime.run_startup_preflight)


def main(argv=None, startup=True, execute=None):
    runner = execute or execute_command
    if not argv and startup:
        _interactive_preflight()
    return shell_ui.run_session(
        argv=argv, startup=startup, execute=runner,
        banner_fn=_banner, context_fn=_ctx, split_fn=_split, hint_fn=_hint,
    )


if __name__ == '__main__':
    sys.exit(main())
