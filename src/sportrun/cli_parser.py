"""CLI 解析的纯辅助逻辑：argv token 扫描与 argparse 友好化适配。

不导入业务模块、不读写配置、不联网，也不永久修改标准库类。
"""
from __future__ import annotations

import argparse
import re
import sys
from contextlib import contextmanager


def option_region(tokens):
    """Return tokens before the first ``--`` option terminator.

    Accepts any iterable and always returns a new list, including when no
    terminator is present.  A reusable sequence is not modified; a one-shot
    iterator is consumed by materialization.
    """
    tokens = list(tokens)
    if '--' in tokens:
        return tokens[:tokens.index('--')]
    return tokens


def find_help_index(tokens, value_options, help_tokens):
    """Return the first help-token index that is not an option value.

    ``value_options`` and ``help_tokens`` are supplied by the caller so the
    command option metadata stays outside this pure scanner.  ``--`` ends the
    option region: it and every later token are never treated as help.
    ``tokens`` is scanned as given, so it must be an indexable sequence.
    """
    for index, token in enumerate(tokens):
        if token == '--':
            return None
        if token not in help_tokens:
            continue
        if index > 0 and tokens[index - 1] in value_options:
            continue
        return index
    return None


_PROG_DROP = {
    'python.exe', 'python', 'py', '-m', 'sportrun.cli', 'sportrun.exe',
    'sportrun', 'cli.py',
}


def friendly_prog(prog):
    """把 argparse 的 prog 规范成 sportrun 命令，不暴露启动器路径。"""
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


def friendly_argparse_message(message):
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


def friendly_hint(prog):
    parts = friendly_prog(prog).split()
    if len(parts) > 1:
        return '输入 help %s 查看用法，或 help 查看命令列表。' % parts[1]
    return '输入 help 查看命令列表，或 help <命令> 查看用法。'


@contextmanager
def friendly_argparse():
    """仅在当前命令的解析调用栈内临时替换 argparse 的格式化/错误方法。"""
    parser_cls = argparse.ArgumentParser
    original_error = parser_cls.error
    original_format_usage = parser_cls.format_usage
    original_format_help = parser_cls.format_help

    def friendly_error(self, message):
        msg = friendly_argparse_message(message)
        prog = friendly_prog(getattr(self, 'prog', ''))
        print('用法错误（%s）: %s' % (prog, msg), file=sys.stderr)
        print(friendly_hint(prog), file=sys.stderr)
        raise SystemExit(2)

    def friendly_format_usage(self):
        text = original_format_usage(self)
        raw = str(getattr(self, 'prog', '') or '')
        friendly = friendly_prog(raw)
        if raw and friendly != raw:
            text = text.replace(raw, friendly, 1)
        return text

    def friendly_format_help(self):
        text = original_format_help(self)
        for old, new in (
            ('usage: ', '用法: '),
            ('positional arguments:', '位置参数:'),
            ('optional arguments:', '选项:'),
            ('options:', '选项:'),
            ('show this help message and exit', '显示帮助并退出'),
        ):
            text = text.replace(old, new)
        return text

    parser_cls.error = friendly_error
    parser_cls.format_usage = friendly_format_usage
    parser_cls.format_help = friendly_format_help
    try:
        yield
    finally:
        parser_cls.error = original_error
        parser_cls.format_usage = original_format_usage
        parser_cls.format_help = original_format_help
