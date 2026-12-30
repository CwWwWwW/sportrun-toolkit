#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Configure and inspect the strict loopback proxy binding."""
from __future__ import annotations

import argparse
import json
import sys

from . import proxy_bridge


def _emit(result: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    if result.get('ok'):
        print('状态: %s' % result.get('status'))
        print('端口: %s:%s' % (proxy_bridge.HOST, result.get('port')))
        if result.get('lease_remaining_seconds') is not None:
            print('剩余验证时间: %s 秒' % result.get('lease_remaining_seconds'))
        if result.get('next_action'):
            print('下一步: %s' % result.get('next_action'))
        return
    print('[proxy] %s' % (result.get('error') or result.get('reason') or '代理门禁未通过'), file=sys.stderr)
    if result.get('next_action'):
        print('[proxy] 下一步: %s' % result['next_action'], file=sys.stderr)


def _ask_port() -> int:
    while True:
        raw = input('请输入本机代理端口（仅 1-65535 数字）: ').strip()
        try:
            return proxy_bridge.validate_port(raw)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)


def cmd_setup(args) -> int:
    as_json = bool(args.json or not sys.stdin.isatty())
    if args.port is None:
        if not sys.stdin.isatty():
            result = {
                'ok': False,
                'status': 'needs_port',
                'error': '交互终端未提供端口',
                'next_action': 'sportrun proxy setup --port <1-65535>',
            }
            _emit(result, as_json)
            return 2
        try:
            port = _ask_port()
        except (EOFError, KeyboardInterrupt):
            return 130
    else:
        try:
            port = proxy_bridge.validate_port(args.port)
        except ValueError as exc:
            result = {'ok': False, 'status': 'invalid_port', 'error': str(exc)}
            _emit(result, as_json)
            return 2
    result = proxy_bridge.setup_port(port)
    _emit(result, as_json)
    return 0 if result.get('ok') else 1


def cmd_test(args) -> int:
    result = proxy_bridge.test_current()
    _emit(result, bool(args.json or not sys.stdin.isatty()))
    return 0 if result.get('ok') else 1


def cmd_status(args) -> int:
    result = proxy_bridge.summary()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print('本机代理绑定: %s' % result.get('status'))
        if result.get('port'):
            print('端口: %s:%s' % (proxy_bridge.HOST, result.get('port')))
        print('可用范围: %s' % (', '.join(result.get('usable_for') or ['无'])))
        print('剩余验证时间: %s 秒' % result.get('lease_remaining_seconds', 0))
        if result.get('next_action'):
            print('下一步: %s' % result['next_action'])
    return 0 if result.get('available') else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog='sportrun proxy',
        description='测试并固定本机 127.0.0.1 HTTP/mixed 代理端口',
    )
    sub = parser.add_subparsers(dest='cmd', required=True)
    setup = sub.add_parser('setup', help='输入端口并执行完整代理门禁测试')
    setup.add_argument('--port', default=None, help='本机端口（1-65535；省略时交互输入）')
    setup.add_argument('--json', action='store_true', help='JSON 输出')
    test = sub.add_parser('test', help='重新测试当前保存的端口')
    test.add_argument('--json', action='store_true', help='JSON 输出')
    status = sub.add_parser('status', help='离线查看验证状态')
    status.add_argument('--json', action='store_true', help='JSON 输出')
    args = parser.parse_args(argv)
    if args.cmd == 'setup':
        return cmd_setup(args)
    if args.cmd == 'test':
        return cmd_test(args)
    return cmd_status(args)


if __name__ == '__main__':
    sys.exit(main())
