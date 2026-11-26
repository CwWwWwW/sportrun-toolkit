#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""凭据恢复：通过 WMPFDebugger CDP 调 wx.login 取 code，再换 openid/userid 并更新配置。
前置条件：WMPFDebugger 已启动、PC 微信里 SportRun 小程序已打开（见 tools/refresh_credentials.md）。
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
from . import runner as A
from . import privacy

CFG_PATH = ROOT / 'config/sportrun.json'


def main():
    node = subprocess.run(['node', str(ROOT / 'tools' / 'cdp_wxlogin.js')],
                          capture_output=True, text=True, errors='replace', timeout=60)
    print(node.stdout.strip())
    if node.returncode != 0:
        print('获取 wx.login code 失败，请确认 WMPFDebugger 已启动且小程序已打开。')
        return 1
    try:
        code = json.loads(node.stdout.strip().splitlines()[-1]).get('code')
    except Exception:
        print('解析 code 失败:', node.stdout); return 1
    if not code:
        print('code 为空'); return 1
    print('wx.login code =', code[:12], '...')
    r = A._request('GET', A.API + '/f/wx/authLogin?code=' + code,
                   headers={'User-Agent': A.UA}, timeout=30)
    try:
        data = r.json()
    except Exception:
        print('authLogin 返回非 JSON:', r.text[:300]); return 1
    print('authLogin =>', privacy.redact_json(data)[:600])
    if data.get('retcode') != '000000':
        print('换 openid/userid 失败'); return 1
    cfg = json.loads(CFG_PATH.read_text(encoding='utf-8')) if CFG_PATH.exists() else {}
    old = (cfg.get('openid'), cfg.get('userid'))
    cfg['openid'] = data.get('openid', cfg.get('openid'))
    cfg['userid'] = data.get('userid', cfg.get('userid'))
    CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    print('openid/userid:', privacy.mask_text(str(old)), '->', privacy.mask_text(str((cfg['openid'], cfg['userid']))))
    print(privacy.clear_clipboard())
    print('已更新', CFG_PATH)
    try:
        from . import opsec
        opsec.audit_event('credentials_refresh', {'openid_changed': old[0] != cfg.get('openid'), 'userid_changed': old[1] != cfg.get('userid')})
    except Exception:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
