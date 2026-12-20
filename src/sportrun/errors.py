#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一退出码与命令错误边界（参考 gh/cobra/argparse 的约定）。"""
import sys

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_USAGE = 2
EXIT_LOAD = 3
EXIT_LOCK = 4
EXIT_INTERRUPT = 130

EXIT_MEANINGS = {
    EXIT_OK: '成功',
    EXIT_FAIL: '运行失败',
    EXIT_USAGE: '用法/参数错误',
    EXIT_LOAD: '命令加载失败',
    EXIT_LOCK: '已有另一个批次在运行',
    EXIT_INTERRUPT: '已中断',
}


class SportRunError(Exception):
    """可安全展示给 CLI 用户的错误基类。"""

    code = 'error'
    exit_code = EXIT_FAIL


class CommandError(SportRunError):
    """业务层可抛出，由 CLI 统一转成对应退出码。"""

    def __init__(self, message, exit_code=EXIT_FAIL):
        super().__init__(message)
        self.exit_code = exit_code


class UsageError(CommandError):
    """用法/参数错误，默认退出码 2。"""

    code = 'usage_error'

    def __init__(self, message):
        super().__init__(message, exit_code=EXIT_USAGE)


class LiveOperationDisabled(CommandError):
    """高风险外部能力在离线边界中被禁用；不读取入参、不触发任何副作用。"""

    code = 'live_operation_disabled'

    def __init__(self, capability, message=None):
        self.capability = str(capability or 'unknown')
        super().__init__(
            message or '该操作在离线重构边界中已禁用: %s' % self.capability,
            exit_code=EXIT_FAIL,
        )


def public_message(exc):
    """只返回可安全展示的信息；未知异常不回显原始消息。"""
    if isinstance(exc, SportRunError):
        return str(exc)
    return type(exc).__name__


def system_exit_code(exc):
    """Normalize SystemExit codes for both command and interactive callers."""
    code = getattr(exc, 'code', None)
    if code is None:
        return EXIT_OK
    if isinstance(code, int):
        return code
    if isinstance(code, BaseException):
        print(public_message(code), file=sys.stderr)
    else:
        print(str(code), file=sys.stderr)
    return EXIT_FAIL
