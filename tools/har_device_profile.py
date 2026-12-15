#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从官方 SportRun HAR 中提取真实设备三元组（brand/model/UA）。

只读取 HAR，不调用微信 API、不发网络请求、不修改配置。
只输出设备字段，不输出 openid/userid/sign/wx.login code 等凭据。

用法：
    python tools/har_device_profile.py <har文件> [--json]
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse


def _header(headers, name):
    for h in headers or []:
        if str(h.get('name', '')).lower() == name.lower():
            return str(h.get('value', ''))
    return ''


def extract(path):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig', errors='replace'))
    entries = (data.get('log') or {}).get('entries') or []
    found = []
    for e in entries:
        req = e.get('request') or {}
        res = e.get('response') or {}
        url = str(req.get('url') or '')
        if not urlparse(url).path.endswith('/f/api/getHome'):
            continue
        try:
            body = json.loads((res.get('content') or {}).get('text') or '{}')
        except Exception:
            body = {}
        if str(body.get('retcode') or '') != '000000':
            continue
        form = parse_qs(str((req.get('postData') or {}).get('text') or ''), keep_blank_values=True)
        brand = (form.get('brand') or [''])[0]
        model = (form.get('model') or [''])[0]
        ua = _header(req.get('headers'), 'User-Agent')
        if not (brand and model and ua):
            continue
        found.append({
            'brand': brand,
            'model': model,
            'ua': ua,
            'startedDateTime': e.get('startedDateTime'),
            'referer': _header(req.get('headers'), 'Referer'),
        })
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description='从 HAR 提取官方 getHome 设备三元组')
    ap.add_argument('har', help='HAR 文件路径')
    ap.add_argument('--json', action='store_true', help='JSON 输出')
    args = ap.parse_args(argv)
    try:
        found = extract(args.har)
    except Exception as e:
        print('读取 HAR 失败: %s' % e, file=sys.stderr)
        return 1
    if not found:
        print('没有找到 retcode=000000 的 getHome 请求', file=sys.stderr)
        return 2
    unique = []
    seen = set()
    for item in found:
        key = (item['brand'], item['model'], item['ua'])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    result = {
        'successful_getHome_count': len(found),
        'distinct_profiles': len(unique),
        'profiles': unique,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        print('成功 getHome 次数: %d；不同设备档案数: %d' % (len(found), len(unique)))
        for i, item in enumerate(unique, 1):
            print('--- 档案 %d ---' % i)
            print('brand: %s' % item['brand'])
            print('model: %s' % item['model'])
            print('ua: %s' % item['ua'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
