#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一退出码与命令错误边界（参考 gh/cobra/argparse 的约定）。"""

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


class CommandError(Exception):
    """业务层可抛出，由 CLI 统一转成 rs=2/1。"""

    def __init__(self, message, exit_code=EXIT_FAIL):
        super().__init__(message)
        self.exit_code = exit_code
