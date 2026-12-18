#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容性体检（sportrun doctor）：微信/WMPF/小程序更新后，先跑这个看程序还能不能用。"""
import json, os, shutil, subprocess, sys
from pathlib import Path

from .paths import ROOT
APPID = 'wx38e861eeabefe867'


def _run(cmd):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=30)
        return (p.stdout or b'') + (p.stderr or b'')
    except Exception as e:
        return str(e).encode('utf-8', 'replace')


def _decode(raw):
    for enc in ('utf-8', 'mbcs', 'gbk'):
        try:
            return raw.decode(enc)
        except Exception:
            continue
    return raw.decode('utf-8', 'replace')


def _records():
    from . import privacy
    return privacy


def _frozen():
    return bool(getattr(sys, 'frozen', False))


def check_python_deps():
    mods = [('Crypto', 'pycryptodome'), ('requests', 'requests')]
    if not _frozen():
        mods += [('pefile', 'pefile'), ('capstone', 'capstone')]
    missing = []
    for mod, pkg in mods:
        try:
            __import__(mod)
        except Exception:
            missing.append(pkg)
    detail = '齐全' if not missing else '缺少: %s' % ', '.join(missing)
    if _frozen() and not missing:
        detail = '运行依赖齐全（绿色版内置；pefile/capstone 仅源码重建需要）'
    return {'name': 'python-deps', 'status': 'ok' if not missing else 'fail',
            'detail': detail,
            'hint': '' if not missing else ('改用源码版安装依赖' if _frozen() else 'sportrun bootstrap')}


def check_node():
    node = shutil.which('node')
    if not node:
        return {'name': 'node', 'status': 'fail', 'detail': '未找到 node', 'hint': 'sportrun bootstrap 会自动下载便携版'}
    try:
        out = _decode(_run([node, '--version'])).strip()
        major = int(out.lstrip('v').split('.')[0])
        return {'name': 'node', 'status': 'ok' if major >= 22 else 'warn',
                'detail': '%s (%s)' % (out, node), 'hint': '' if major >= 22 else '建议 Node 22+'}
    except Exception as e:
        return {'name': 'node', 'status': 'warn', 'detail': str(e), 'hint': ''}


def check_wmpfdebugger():
    dbg = ROOT / 'work' / 'WMPFDebugger-main'
    if not (dbg / 'src' / 'index.ts').exists():
        return {'name': 'wmpfdebugger', 'status': 'fail', 'detail': '未安装', 'hint': 'sportrun bootstrap'}
    frida = (dbg / 'node_modules' / 'frida').exists()
    return {'name': 'wmpfdebugger', 'status': 'ok' if frida else 'warn',
            'detail': '源码已存在' + ('，frida 依赖已装' if frida else '，缺 frida 依赖'),
            'hint': '' if frida else 'cd work/WMPFDebugger-main && npm install'}


def find_wechat_exe():
    cands = []
    for base in (os.environ.get('ProgramFiles'), os.environ.get('ProgramFiles(x86)'), 'E:\\Weixin', 'C:\\Program Files\\Tencent\\Weixin'):
        if base:
            for rel in ('Weixin/Weixin.exe', 'Tencent/Weixin/Weixin.exe', 'Weixin.exe'):
                p = Path(base) / rel
                if p.exists():
                    cands.append(p)
    return cands[0] if cands else None


def check_wechat():
    exe = find_wechat_exe()
    if not exe:
        return {'name': 'wechat', 'status': 'fail', 'detail': '未找到 Weixin.exe', 'hint': '确认 PC 微信已安装'}
    try:
        out = _decode(_run(['powershell', '-NoProfile', '-Command',
                            "(Get-Item '%s').VersionInfo.FileVersion" % exe])).strip()
        return {'name': 'wechat', 'status': 'ok', 'detail': '微信 %s (%s)' % (out, exe), 'hint': ''}
    except Exception as e:
        return {'name': 'wechat', 'status': 'warn', 'detail': '%s (%s)' % (e, exe), 'hint': ''}


def find_wmpf_runtime():
    root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/xplugin/plugins/RadiumWMPF'
    best = None
    if root.exists():
        for d in root.iterdir():
            rt = d / 'extracted' / 'runtime'
            if d.name.isdigit() and (rt / 'flue.dll').exists():
                ver = int(d.name)
                if best is None or ver > best[0]:
                    best = (ver, rt)
    return best


def check_offsets():
    rt = find_wmpf_runtime()
    if not rt:
        return {'name': 'wmpf-runtime', 'status': 'fail', 'detail': '未找到 WMPF runtime（flue.dll）',
                'hint': '打开一次 PC 微信/小程序让组件下载'}
    ver, path = rt
    dbg = ROOT / 'work' / 'WMPFDebugger-main'
    cands = [dbg / 'frida' / 'config' / 'win32' / ('addresses.%d.json' % ver),
             ROOT / 'tools' / 'generated_configs' / ('addresses.%d.json' % ver)]
    ok = any(c.exists() for c in cands)
    return {'name': 'wmpf-runtime', 'status': 'ok' if ok else 'warn',
            'detail': 'WMPF %d；偏移配置%s' % (ver, '已存在' if ok else '缺失'),
            'hint': '' if ok else 'sportrun bootstrap（自动用 flue_universal.py 生成）'}


def check_miniapp():
    root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'
    vers = []
    if root.exists():
        for u in root.glob('*'):
            pkg = u / 'applet' / 'packages' / APPID
            if pkg.exists():
                for d in pkg.iterdir():
                    if d.is_dir() and (d / '__APP__.wxapkg').exists():
                        vers.append(int(d.name) if d.name.isdigit() else 0)
    if not vers:
        return {'name': 'miniapp-package', 'status': 'fail', 'detail': '本机没有 SportRun 小程序缓存',
                'hint': '在 PC 微信里打开一次 SportRun'}
    return {'name': 'miniapp-package', 'status': 'ok', 'detail': 'SportRun 小程序版本 %d 已缓存' % max(vers), 'hint': ''}


def check_config():
    from . import config as cfgmod, opsec
    cfg = cfgmod.load()
    missing = [k for k in ('datakey', 'linekey', 'openid', 'userid') if not cfg.get(k)]
    issues = opsec.validate_profile(cfg) if cfg.get('brand') else ['brand/model/ua 不完整']
    if missing:
        return {'name': 'config', 'status': 'fail', 'detail': '缺少: %s' % ', '.join(missing),
                'hint': 'sportrun bootstrap / keys / creds'}
    if issues:
        return {'name': 'config', 'status': 'warn', 'detail': '指纹问题: %s' % issues,
                'hint': 'sportrun device resolve --account <别名>'}
    return {'name': 'config', 'status': 'ok', 'detail': '凭据/签名 key 齐全，设备指纹一致', 'hint': ''}


def check_registry():
    p = ROOT / 'data' / 'sportrun_endpoints.json'
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
        verified = sum(1 for e in data if e.get('verified'))
        return {'name': 'api-registry', 'status': 'ok' if len(data) >= 80 else 'warn',
                'detail': '%d 个接口，%d 个已验证' % (len(data), verified), 'hint': ''}
    except Exception as e:
        return {'name': 'api-registry', 'status': 'fail', 'detail': '读取失败: %s' % e,
                'hint': 'python tools/build_registry.py'}


def check_tasks():
    rows = []
    for name in ('SportRunAutoMorningRun', 'SportRunAutoHealthRun'):
        out = _decode(_run(['schtasks', '/Query', '/TN', name, '/FO', 'LIST']))
        ok = 'Ready' in out or '就绪' in out
        next_run = ''
        for line in out.splitlines():
            if 'Next Run' in line or '下次运行' in line:
                next_run = line.split(':', 1)[-1].strip()
        rows.append('%s=%s%s' % (name, 'Ready' if ok else '未知', (' ' + next_run) if next_run else ''))
    return {'name': 'scheduled-tasks', 'status': 'ok' if all('Ready' in r for r in rows) else 'warn',
            'detail': '; '.join(rows), 'hint': '' if all('Ready' in r for r in rows) else 'scripts/install_tasks.ps1'}


def check_audit():
    from . import opsec
    ok = opsec.verify_audit()
    return {'name': 'audit-chain', 'status': 'ok' if ok.get('ok') else 'fail',
            'detail': '事件 %s 条，hash 链%s' % (ok.get('events'), '正常' if ok.get('ok') else '异常'),
            'hint': '' if ok.get('ok') else 'sportrun opsec --audit-verify'}


def checks():
    return [check_python_deps(), check_node(), check_wmpfdebugger(), check_wechat(),
            check_offsets(), check_miniapp(), check_config(), check_registry(),
            check_tasks(), check_audit()]


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='sportrun doctor', description='兼容性体检：上游更新后确认程序还能不能用')
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    items = checks()
    if args.json:
        print(json.dumps(items, ensure_ascii=False, indent=1))
        return 0 if all(i['status'] != 'fail' for i in items) else 1
    fails = 0
    print('=' * 74)
    print('SportRun 兼容性体检（微信/WMPF/小程序更新后先跑这个）')
    print('=' * 74)
    for i in items:
        mark = {'ok': '[OK]  ', 'warn': '[WARN]', 'fail': '[FAIL]'}[i['status']]
        if i['status'] == 'fail':
            fails += 1
        print('%s %-18s %s' % (mark, i['name'], i['detail']))
        if i['hint']:
            print('        -> %s' % i['hint'])
    print('=' * 74)
    print('结论：%s' % ('全部就绪，可以直接运行 sportrun' if fails == 0 else '有 %d 项失败，按提示处理后重跑' % fails))
    return 0 if fails == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
