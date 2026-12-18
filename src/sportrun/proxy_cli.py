#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspect and test the project's Clash Verge forwarding interface."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys

from . import config as config_mod
from . import proxy_bridge


IP_URL = 'https://api.ipify.org?format=json'


def _load_config():
    try:
        return config_mod.load_strict(), ''
    except Exception as exc:
        return {}, str(exc)


def _probe_ip(proxies: dict) -> dict:
    import requests

    session = requests.Session()
    session.trust_env = False
    response = session.get(IP_URL, proxies=proxies, timeout=15)
    response.raise_for_status()
    value = str(response.json().get('ip') or '').strip()
    if not value:
        raise ValueError('出口查询返回空 IP')
    return {
        'ok': True,
        'egress_hash': hashlib.sha256(value.encode('utf-8')).hexdigest()[:12],
        'http_status': response.status_code,
    }


def cmd_status(args) -> int:
    cfg, config_error = _load_config()
    result = proxy_bridge.status(cfg)
    if config_error:
        result['config_error'] = config_error
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        clash = result.get('clash_verge') or {}
        print('生效来源: %s' % result.get('effective_source'))
        print('代理地址: %s' % (result.get('proxy_url') or '直连'))
        print('本地可用: %s' % ('是' if result.get('available') else '否'))
        if clash.get('available'):
            ports = clash.get('ports') or {}
            print('Clash Verge: %s，mode=%s，mixed=%s，socks=%s，redir=%s' % (
                clash.get('core_version') or '已检测', clash.get('mode') or '?',
                ports.get('mixed'), ports.get('socks'), ports.get('redir')))
            print('控制通道: %s' % clash.get('controller'))
        else:
            print('Clash Verge: 未检测到')
    return 0 if result.get('available') else 1


def cmd_test(args) -> int:
    cfg, _config_error = _load_config()
    status = proxy_bridge.status(cfg)
    if not status.get('available'):
        result = {'ok': False, 'status': status, 'error': '没有可用的转发接口'}
    else:
        proxies = proxy_bridge.primary_request_proxies(cfg)
        try:
            result = {
                'ok': True,
                'source': status.get('effective_source'),
                'proxy_url': status.get('proxy_url'),
                **_probe_ip(proxies),
            }
        except Exception as exc:
            result = {
                'ok': False,
                'source': status.get('effective_source'),
                'proxy_url': status.get('proxy_url'),
                'error': type(exc).__name__ + ': ' + str(exc)[:200],
            }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        if result.get('ok'):
            print('转发测试: PASS (%s, egress=%s)' % (result.get('source'), result.get('egress_hash')))
        else:
            print('转发测试: FAIL - %s' % result.get('error'), file=sys.stderr)
    return 0 if result.get('ok') else 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog='sportrun proxy', description='Clash Verge 本地转发接口')
    sub = parser.add_subparsers(dest='cmd', required=True)
    p_status = sub.add_parser('status', help='查看显式配置与 Clash Verge 自动发现结果')
    p_status.add_argument('--json', action='store_true')
    p_test = sub.add_parser('test', help='通过当前转发接口执行一次无内容出口测试')
    p_test.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.cmd == 'status':
        return cmd_status(args)
    if args.cmd == 'test':
        return cmd_test(args)
    return 2


if __name__ == '__main__':
    sys.exit(main())
