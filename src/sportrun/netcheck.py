#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only diagnostics for the verified loopback proxy binding."""
from __future__ import annotations

import argparse
import json
import sys

from . import proxy_bridge


def _add(results, name, ok, detail, **extra):
    item = {'name': name, 'ok': bool(ok), 'detail': detail}
    item.update(extra)
    results.append(item)
    return item


def run_test(offline: bool = False):
    results = []
    snapshot = proxy_bridge.summary()
    _add(
        results,
        'proxy_binding',
        bool(snapshot.get('available')),
        '端口绑定状态=%s' % snapshot.get('status'),
        port=snapshot.get('port'),
        usable_for=list(snapshot.get('usable_for') or []),
    )
    if offline:
        _add(results, 'offline', True, '--offline，仅查看本地验证状态')
        return results, bool(snapshot.get('available'))
    try:
        record = proxy_bridge.require_scope('business')
        _add(results, 'proxy_lease', True, '租约、端口、代理协议和出口指纹复核通过',
             port=record.get('port'))
    except Exception as exc:
        _add(results, 'proxy_lease', False, str(exc))
        return results, False
    try:
        from . import api as api_mod
        response = api_mod.SportRunAPI().get_home()
        code = str(response.get('retcode') or '')
        ok = code == '000000'
        _add(
            results,
            'sportrun_getHome',
            ok,
            'getHome retcode=%s' % (code or '(empty)'),
            retcode=code,
            retmsg=str(response.get('retmsg') or '')[:200],
        )
    except Exception as exc:
        _add(results, 'sportrun_getHome', False, 'getHome 异常: %s' % exc)
    return results, all(item['ok'] for item in results)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='sportrun net', description='本机代理门禁只读诊断')
    sub = parser.add_subparsers(dest='cmd', required=True)
    test = sub.add_parser('test', help='复核代理门禁并调用只读 getHome')
    test.add_argument('--offline', action='store_true', help='只查看本地验证状态，不联网')
    test.add_argument('--json', action='store_true', help='输出 JSON')
    args = parser.parse_args(argv)
    results, ok = run_test(offline=args.offline)
    if args.json:
        print(json.dumps({'all_ok': ok, 'checks': results}, ensure_ascii=False, indent=2))
    else:
        for item in results:
            print('[%s] %-16s %s' % ('OK' if item['ok'] else 'FAIL', item['name'], item['detail']))
        print('结果: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
