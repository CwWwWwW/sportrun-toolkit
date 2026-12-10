#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地数据痕迹最小化与配置加固。

设计原则：
- 能在本地少留的痕迹就少留：日志脱敏、自动轮转、白名单保留。
- 不伪造/删除服务端审计记录（请求日志、跑步记录、刷卡记录由服务端/学校持有，
  客户端无法也不应该去"混淆"或"擦除"）；本模块只处理本机数据面。
"""
import json, os, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

from .paths import ROOT
WORK = ROOT / 'work'
CONFIG = ROOT / 'config/sportrun.json'

SENSITIVE_KEYS = {
    'openid', 'userid', 'sign', 'datakey', 'linekey', 'schoolkey', 'deviceid',
    'token', 'code', 'mobileno', 'idcard', 'realname', 'studentno', 'sessionkey',
}
OPENID_RE = re.compile(r'\bori[A-Za-z0-9_\-]{15,}\b')
HEX32_RE = re.compile(r'\b[0-9a-fA-F]{32}\b')
USERID_RE = re.compile(r'\b\d{16,24}\b')
SIGN_RE = re.compile(r'(sign["\s:=]+)[0-9a-fA-F]{32}')


def decode_bytes(data):
    """Windows 本地化工具(icacls/schtasks 等)输出可能是 GBK，统一安全解码。"""
    if data is None:
        return ''
    if isinstance(data, str):
        return data
    for enc in ('utf-8', 'mbcs', 'gbk'):
        try:
            return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode('utf-8', 'replace')


def run_text(cmd, timeout=30, cwd=None):
    """执行命令并安全解码输出（不抛 UnicodeDecodeError）。"""
    try:
        p = subprocess.run([str(c) for c in cmd], capture_output=True, timeout=timeout, cwd=cwd)
        return decode_bytes((p.stdout or b'') + (p.stderr or b''))
    except Exception as e:
        return 'ERROR: %s' % e


def mask_text(s):
    if not isinstance(s, str):
        return s
    s = OPENID_RE.sub(lambda m: m.group(0)[:4] + '****', s)
    s = HEX32_RE.sub(lambda m: m.group(0)[:6] + '****' + m.group(0)[-4:], s)
    s = USERID_RE.sub(lambda m: m.group(0)[:4] + '****' + m.group(0)[-2:], s)
    s = SIGN_RE.sub(lambda m: m.group(1) + '****', s)
    return s


def redact_obj(obj, depth=0):
    if depth > 8:
        return '...'
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if str(k).lower() in SENSITIVE_KEYS:
                out[k] = '****'
            else:
                out[k] = redact_obj(v, depth + 1)
        return out
    if isinstance(obj, list):
        return [redact_obj(v, depth + 1) for v in obj]
    if isinstance(obj, str):
        return mask_text(obj)
    return obj


def redact_json(data):
    try:
        return json.dumps(redact_obj(data), ensure_ascii=False)
    except Exception:
        return str(data)


def rotate_log(path, max_bytes=2_000_000, keep=1):
    p = Path(path)
    if not p.exists() or p.stat().st_size <= max_bytes:
        return
    for i in range(keep, 0, -1):
        old = p.with_suffix(p.suffix + '.%d' % i)
        if old.exists():
            if i == keep:
                old.unlink(missing_ok=True)
            else:
                old.rename(p.with_suffix(p.suffix + '.%d' % (i + 1)))
    p.rename(p.with_suffix(p.suffix + '.1'))


def scrub_file(path):
    p = Path(path)
    try:
        text = p.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return False
    new = mask_text(text)
    if new != text:
        p.write_text(new, encoding='utf-8')
        return True
    return False


def scrub_logs(days=14):
    """脱敏 work/ 下的日志/状态文件；删除超过 days 天的日志归档。"""
    changed = []
    if not WORK.exists():
        return changed
    cutoff = time.time() - days * 86400
    for p in WORK.rglob('*'):
        if not p.is_file():
            continue
        if p.suffix in ('.log', '.txt', '.json'):
            if p.stat().st_mtime < cutoff and ('.log' in p.name or '.txt' in p.name):
                p.unlink(missing_ok=True)
                continue
            if scrub_file(p):
                changed.append(str(p.relative_to(ROOT)))
    return changed


def harden_config(path=None):
    """收紧配置文件 ACL（Windows）：去掉继承，只保留当前用户完全控制。"""
    p = Path(path or CONFIG)
    if not p.exists():
        return 'config not found: %s' % p
    if os.name != 'nt':
        try:
            os.chmod(p, 0o600)
            return 'chmod 600 ok'
        except Exception as e:
            return 'chmod failed: %s' % e
    user = os.environ.get('USERNAME', '')
    cmds = [
        ['icacls', str(p), '/inheritance:r'],
        ['icacls', str(p), '/grant:r', '%s:F' % user],
    ]
    out = []
    for c in cmds:
        out.append(run_text(c).strip())
    return '; '.join(out)


def clear_clipboard():
    if os.name != 'nt':
        return 'skip (non-windows)'
    return run_text(['powershell', '-NoProfile', '-Command', 'Set-Clipboard -Value ""']) and 'clipboard cleared' 


def check():
    report = {'time': datetime.now().isoformat(), 'root': str(ROOT)}
    cfg = {}
    try:
        cfg = json.loads(CONFIG.read_text(encoding='utf-8'))
    except Exception:
        pass
    report['config'] = {
        'path': str(CONFIG),
        'exists': CONFIG.exists(),
        'has_secrets': any(bool(cfg.get(k)) for k in ('datakey', 'linekey', 'openid', 'userid')),
        'profile': {
            'brand': cfg.get('brand'),
            'model': cfg.get('model'),
            'ua_is_android': 'MiniProgramEnv/android' in (cfg.get('ua') or ''),
            'ua_is_pc': 'MiniProgramEnv/Windows' in (cfg.get('ua') or ''),
        },
    }
    try:
        r = subprocess.run(['icacls', str(CONFIG)], capture_output=True, text=True, timeout=20)
        report['config']['acl'] = (r.stdout or '').strip().splitlines()[:4]
    except Exception:
        report['config']['acl'] = 'n/a'
    logs = []
    if WORK.exists():
        for p in sorted(WORK.rglob('*')):
            if p.is_file() and p.suffix in ('.log', '.txt'):
                logs.append({'file': str(p.relative_to(ROOT)), 'bytes': p.stat().st_size})
    report['work_logs'] = logs
    report['work_total_files'] = sum(1 for p in WORK.rglob('*') if p.is_file()) if WORK.exists() else 0
    report['repo'] = {'config_committed': True, 'note': 'config/sportrun.json 含凭据与 key，必须保持私密仓库'}
    return report


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='sportrun privacy', description='SportRun 本地痕迹最小化 / 隐私加固')
    ap.add_argument('--check', action='store_true', help='检查配置/日志/指纹一致性')
    ap.add_argument('--harden', action='store_true', help='收紧 config/sportrun.json ACL')
    ap.add_argument('--scrub', action='store_true', help='脱敏 work/ 日志并按天数清理归档')
    ap.add_argument('--days', type=int, default=14)
    ap.add_argument('--clipboard', action='store_true', help='清空剪贴板（wx.login code 用后）')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.harden:
        print('harden:', harden_config())
    if args.scrub:
        changed = scrub_logs(args.days)
        print('scrub:', json.dumps(changed, ensure_ascii=False))
    if args.clipboard:
        print(clear_clipboard())
    if args.check or not (args.harden or args.scrub or args.clipboard):
        print(json.dumps(check(), ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
