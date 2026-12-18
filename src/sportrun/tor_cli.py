#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Manage and test the project-owned Tor forwarding interface."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from . import config as config_mod
from . import tor_bridge


IP_URL = 'https://api.ipify.org?format=json'


def _strict_proxies(cfg) -> dict:
    return tor_bridge.primary_request_proxies(cfg, strict_tor=True)


def _probe_ip(proxies: dict) -> dict:
    import requests

    session = requests.Session()
    session.trust_env = False
    response = session.get(IP_URL, proxies=proxies, timeout=20)
    response.raise_for_status()
    value = str(response.json().get('ip') or '').strip()
    if not value:
        raise ValueError('出口查询返回空 IP')
    return {
        'egress_hash': hashlib.sha256(value.encode('utf-8')).hexdigest()[:12],
        'http_status': response.status_code,
    }


def cmd_status(args) -> int:
    try:
        cfg = config_mod.load_strict()
    except Exception:
        cfg = {}
    summary = tor_bridge.safe_summary()
    result = {
        'available': bool(summary.get('available')),
        'effective_source': 'project-tor' if summary.get('available') else 'tor-unavailable',
        'proxy_url': summary.get('proxy_url'),
        'strict_tor_required': bool(cfg.get('require_tor', True)),
        'tor': summary,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print('项目 Tor: %s' % ('可用' if result['available'] else '不可用'))
        print('SOCKS: %s' % (result.get('proxy_url') or '-'))
        print('传输: %s，bootstrap=%s%%，country=%s' % (
            summary.get('transport', '-'), summary.get('bootstrap_progress', 0),
            summary.get('country_code') or '?',
        ))
        if not result['available']:
            print('原因: %s' % summary.get('reason', 'unknown'))
    return 0 if result['available'] else 1


def cmd_test(args) -> int:
    try:
        cfg = config_mod.load_strict()
        proxies = _strict_proxies(cfg)
        state = tor_bridge.require_verified_state()
        country = str(state.get('country_code') or '')
        result = {
            'ok': True,
            'source': 'project-tor',
            'country_code': country,
            'verified_at': state.get('verified_at', ''),
            'verified_until': state.get('verified_until', ''),
            **_probe_ip(proxies),
        }
    except Exception as exc:
        result = {'ok': False, 'error': str(exc)}
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result.get('ok'):
        print('Tor 转发测试: PASS (%s, egress=%s)' % (result['country_code'], result['egress_hash']))
    else:
        print('Tor 转发测试: FAIL - %s' % result.get('error'), file=sys.stderr)
    return 0 if result.get('ok') else 1


def _run_action(fn) -> tuple[dict, int]:
    try:
        return fn(), 0
    except Exception as exc:
        return {'ok': False, 'error': str(exc)}, 1


def _emit(result: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result.get('error'):
        print('[tor] %s' % result['error'], file=sys.stderr)
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_provision(args) -> int:
    result, code = _run_action(lambda: tor_bridge.provision(
        bundle=args.bundle or None,
        transport=args.transport,
        socks_port=args.socks_port,
        control_port=args.control_port,
        force_download=args.force_download,
    ))
    _emit(result, args.json)
    return code


def cmd_start(args) -> int:
    result, code = _run_action(tor_bridge.start)
    _emit(result, args.json)
    return code


def cmd_stop(args) -> int:
    result, code = _run_action(tor_bridge.stop)
    _emit(result, args.json)
    return code


def cmd_verify(args) -> int:
    result, code = _run_action(tor_bridge.verify)
    _emit(result, args.json)
    return code


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='sportrun tor', description='项目自有 Tor 严格转发接口')
    sub = parser.add_subparsers(dest='cmd', required=True)
    for name in ('start', 'stop', 'verify'):
        command = sub.add_parser(name)
        command.add_argument('--json', action='store_true')
    status = sub.add_parser('status')
    status.add_argument('--json', action='store_true')
    test = sub.add_parser('test')
    test.add_argument('--json', action='store_true')
    provision = sub.add_parser('provision')
    provision.add_argument('--bundle', default='', help='已核验的 Tor Expert Bundle 本地路径')
    provision.add_argument('--transport', choices=['auto', 'direct', 'obfs4', 'webtunnel', 'snowflake'], default='auto')
    provision.add_argument('--socks-port', type=int, default=tor_bridge.DEFAULT_SOCKS_PORT)
    provision.add_argument('--control-port', type=int, default=tor_bridge.DEFAULT_CONTROL_PORT)
    provision.add_argument('--force-download', action='store_true')
    provision.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    return {
        'provision': cmd_provision,
        'start': cmd_start,
        'stop': cmd_stop,
        'verify': cmd_verify,
        'status': cmd_status,
        'test': cmd_test,
    }[args.cmd](args)


if __name__ == '__main__':
    sys.exit(main())
