#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从本机微信缓存的最新小程序包中重新提取 datakey / linekey 并更新 sportrun_config.json。
小程序更新导致签名 key 变化时使用；只读取本地缓存，不联网。
"""
import json, os, re, sys
from pathlib import Path

from .paths import ROOT
from . import srlib  # noqa
from . import privacy

APPID = 'wx38e861eeabefe867'
CACHE = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'
CFG_PATH = ROOT / 'config/sportrun.json'
KEYS_USAGE = '''从本机微信缓存重新提取签名 key（只读本地缓存，不联网）。

用法：sportrun keys [--help]
说明：读取 %s，提取 datakey/linekey/schoolkey，变化时更新 config/sportrun.json。''' % CACHE


def find_latest(prefix):
    hits = []
    for user_dir in CACHE.glob('*'):
        pkg_dir = user_dir / 'applet/packages' / APPID
        if not pkg_dir.exists():
            continue
        for ver_dir in pkg_dir.iterdir():
            if not ver_dir.is_dir():
                continue
            for name in ('__APP__.wxapkg', '_module-run_.wxapkg'):
                f = ver_dir / name
                if f.exists():
                    hits.append((f, int(ver_dir.name) if ver_dir.name.isdigit() else 0))
    hits.sort(key=lambda x: (x[1], x[0].stat().st_mtime))
    return hits


def unpack_js(wxapkg_path):
    raw = wxapkg_path.read_bytes()
    p = srlib.Wxapkg(raw, APPID)
    result = {}
    for name, data in p.files.items():
        if name.endswith('.js'):
            try:
                result[name] = data.decode('utf-8', 'replace')
            except Exception:
                pass
    return p, result


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ('-h', '--help', 'help') for a in args):
        print(KEYS_USAGE)
        return 0
    unknown = [a for a in args if a]
    if unknown:
        print('错误: 未知参数: %s' % ' '.join(unknown), file=sys.stderr)
        print(KEYS_USAGE, file=sys.stderr)
        return 2
    unpacked = {}
    for f, ver in find_latest(APPID):
        p, js = unpack_js(f)
        unpacked[str(f)] = js
        print('已解包:', f, 'version=', ver)
    if not unpacked:
        print('未找到小程序缓存包'); return 1

    datakey = None
    linekey = None
    schoolkey = None
    all_keys = set()
    for path, files in unpacked.items():
        for name, js in files.items():
            m = re.search(r'datakey\s*:\s*"([0-9a-f]{32})"', js)
            if m:
                datakey = m.group(1)
            # sortKey(obj,"<32hex>") 形式的硬编码 key
            for km in re.finditer(r'sortKey\([^;]{0,200}?,\s*"([0-9a-f]{32})"\s*\)', js):
                all_keys.add(km.group(1))
            idx = js.find('/f/api/getSchoolRunLine')
            if idx > 0:
                seg = js[max(0, idx - 2500):idx]
                lm = re.findall(r'sortKey\([^;]{0,200}?,\s*"([0-9a-f]{32})"\s*\)', seg)
                if lm:
                    linekey = lm[-1]
            idx2 = js.find('/f/api/stopSchoolRun')
            if idx2 > 0:
                seg = js[max(0, idx2 - 2500):idx2]
                lm = re.findall(r'sortKey\([^;]{0,200}?,\s*"([0-9a-f]{32})"\s*\)', seg)
                if lm:
                    schoolkey = lm[-1]

    cfg = json.loads(CFG_PATH.read_text(encoding='utf-8')) if CFG_PATH.exists() else {}
    changed = False
    def upd(k, v):
        nonlocal changed
        if v and cfg.get(k) != v:
            print('%s: %s -> %s' % (k, privacy.mask_text(str(cfg.get(k))), privacy.mask_text(str(v))))
            cfg[k] = v
            changed = True
    upd('datakey', datakey)
    upd('linekey', linekey)
    if schoolkey:
        upd('schoolkey', schoolkey)
    print('收集到的硬编码 32 位 key:', [privacy.mask_text(k) for k in sorted(all_keys)])
    if changed:
        CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
        print('已更新', CFG_PATH)
        try:
            from . import opsec
            opsec.audit_event('keys_refresh', {'changed': True, 'datakey_changed': bool(datakey), 'linekey_changed': bool(linekey)})
        except Exception:
            pass
    else:
        print('key 未变化，无需更新')
    return 0


if __name__ == '__main__':
    sys.exit(main())
