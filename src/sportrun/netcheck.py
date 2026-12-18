#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网络/代理自动测试。

只读检查：
1. 配置和设备档案是否完整；
2. proxies 是否配置、本地代理端口是否监听；
3. 代理出口 IP 与直连出口 IP 是否不同（只输出哈希和布尔值）；
4. 通过代理执行一次只读 getHome，报告 retcode（不打印 openid/userid）。

用法：
    sportrun net test
    sportrun net test --offline
    sportrun net test --no-baseline --json
"""
import argparse
import hashlib
import json
import socket
import sys

import requests

from . import api as api_mod
from . import config as config_mod
from . import device as device_mod
from . import server_errors
from . import tor_bridge

IP_URLS = (
    ('https://api.ipify.org?format=json', 'json'),
    ('https://ifconfig.me/ip', 'text'),
    ('https://ipinfo.io/ip', 'text'),
)


def _proxy_dict(cfg):
    return tor_bridge.normalize_proxy_mapping((cfg or {}).get('proxies'))


def _port_open(host, port):
    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except Exception:
        return False


def _proxy_port(proxies):
    if not proxies:
        return None, None
    url = proxies.get('https') or proxies.get('http') or proxies.get('all') or ''
    try:
        body = url.split('://', 1)[1]
        hostport = body.split('@')[-1].split('/')[0]
        host, port = hostport.rsplit(':', 1)
        return host, int(port)
    except Exception:
        return None, None


def _ip_hash(proxies=None):
    errors = []
    effective_proxies = proxies if proxies is not None else tor_bridge.DIRECT_PROXY
    for url, kind in IP_URLS:
        try:
            r = requests.get(url, proxies=effective_proxies, timeout=20)
            r.raise_for_status()
            if kind == 'json':
                ip = str(r.json().get('ip') or '').strip()
            else:
                ip = str(r.text or '').strip().splitlines()[0].strip()
            if ip:
                return hashlib.sha256(ip.encode('utf-8')).hexdigest()[:12]
            errors.append('%s: 空响应' % url)
        except Exception as e:
            errors.append('%s: %s' % (url, e))
    raise RuntimeError('; '.join(errors))


def _add(results, name, ok, detail, **extra):
    item = {'name': name, 'ok': bool(ok), 'detail': detail}
    item.update(extra)
    results.append(item)
    return item


def run_test(offline=False, no_baseline=False):
    results = []
    cfg = config_mod.load_strict()
    profile = device_mod.from_config(cfg)
    _add(results, 'config', True, 'config/sportrun.json 可读取', **{
        'api': cfg.get('api', ''), 'brand': profile.brand, 'model': profile.model,
        'ua_len': len(profile.user_agent)})
    issues = device_mod.profile_issues(profile)
    _add(results, 'device', not issues, '设备档案校验通过' if not issues else '; '.join(issues),
         brand=profile.brand, model=profile.model)
    proxies = None
    source = ''
    if cfg.get('require_tor'):
        try:
            proxies = tor_bridge.primary_request_proxies(cfg, strict_tor=True)
            source = 'project-tor'
        except Exception as exc:
            _add(results, 'proxy_config', False, '严格 Tor 不可用: %s' % exc, source='blocked')
            return results, False
    else:
        proxies = _proxy_dict(cfg)
        source = 'project-config' if proxies else ''
    _add(results, 'proxy_config', bool(proxies),
         ('已启用代理（%s）' % source) if proxies else 'proxies 未配置/为空',
         proxies=sorted((proxies or {}).keys()), source=source or 'direct')
    if not proxies:
        return results, False
    host, port = _proxy_port(proxies)
    listening = bool(host and port and _port_open(host, port))
    _add(results, 'proxy_port', listening,
         '本地代理端口可用: %s:%s' % (host, port) if listening else '本地代理端口不可用: %s:%s' % (host, port),
         host=host, port=port)
    if offline:
        _add(results, 'offline', True, '--offline，跳过出口与 getHome')
        return results, all(x['ok'] for x in results)
    if not listening:
        return results, False
    hidden = None
    try:
        proxy_hash = _ip_hash(proxies)
        if no_baseline:
            _add(results, 'egress', True, '代理出口可用；未比较直连', proxy_ip_hash=proxy_hash, hidden=None)
        else:
            direct_hash = _ip_hash(None)
            hidden = proxy_hash != direct_hash
            _add(results, 'egress', hidden,
                 '代理出口与直连不同（已隐藏）' if hidden else '代理出口与直连相同（未隐藏）',
                 proxy_ip_hash=proxy_hash, direct_ip_hash=direct_hash, hidden=hidden)
    except Exception as e:
        _add(results, 'egress', False, '出口查询失败: %s' % e)
    try:
        client = api_mod.SportRunAPI()
        resp = client.get_home()
        code = str(resp.get('retcode') or '')
        err = server_errors.classify_server_error(resp)
        ok = code == '000000'
        _add(results, 'sportrun_getHome', ok,
             'getHome retcode=%s，请求可被服务端接受' % code if ok else 'getHome retcode=%s，服务端未接受' % code,
             retcode=code, retmsg=str(resp.get('retmsg') or '')[:200],
             category=(err.category if err else 'ok'))
    except Exception as e:
        _add(results, 'sportrun_getHome', False, 'getHome 异常: %s' % e)
    return results, all(x['ok'] for x in results)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun net', description='网络/代理自动测试')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('test', help='执行只读自动测试')
    p.add_argument('--offline', action='store_true', help='只检查本地配置和代理端口，不联网')
    p.add_argument('--no-baseline', action='store_true', help='不查询直连出口，只检查代理出口')
    p.add_argument('--json', action='store_true', help='JSON 输出')
    args = ap.parse_args(argv)
    results, ok = run_test(offline=args.offline, no_baseline=args.no_baseline)
    if args.json:
        print(json.dumps({'all_ok': ok, 'checks': results}, ensure_ascii=False, indent=1))
    else:
        for item in results:
            print('[%s] %-16s %s' % ('OK' if item['ok'] else 'FAIL', item['name'], item['detail']))
        print('结果: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
