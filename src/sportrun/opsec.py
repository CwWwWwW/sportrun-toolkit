#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OPSEC：设备指纹一致性、可验证审计日志、运行时痕迹清理、服务端可见指纹报告。"""
import hashlib, hmac, json, secrets, shutil, subprocess, sys, threading, time
from datetime import datetime

from pathlib import Path

from .paths import ROOT
WORK = ROOT / 'work'
CONFIG = ROOT / 'config/sportrun.json'
AUDIT = WORK / 'audit.jsonl'

PROFILE_PRESETS = [
    {'name': 'xiaomi-m2012k11ac', 'brand': 'Xiaomi', 'model': 'M2012K11AC', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'xiaomi-13', 'brand': 'Xiaomi', 'model': '2211133C', 'os': 'Android 14',
     'ua': 'Mozilla/5.0 (Linux; Android 14; 2211133C Build/UKQ1.231003.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/122.0.6261.120 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'redmi-note12', 'brand': 'Redmi', 'model': '22111317C', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; 22111317C Build/TKQ1.221013.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'redmi-k60', 'brand': 'Redmi', 'model': '23013RK75C', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; 23013RK75C Build/TKQ1.221114.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'huawei-mate40', 'brand': 'HUAWEI', 'model': 'NOH-AN00', 'os': 'Android 12',
     'ua': 'Mozilla/5.0 (Linux; Android 12; NOH-AN00 Build/HUAWEINOH-AN00; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/114.0.5735.196 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'honor-90', 'brand': 'HONOR', 'model': 'REA-AN00', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; REA-AN00 Build/HONORREA-AN00; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'oppo-findx6', 'brand': 'OPPO', 'model': 'PGFM10', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; PGFM10 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'vivo-x90', 'brand': 'vivo', 'model': 'V2241A', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; V2241A Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'oneplus-11', 'brand': 'OnePlus', 'model': 'PHB110', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; PHB110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
    {'name': 'samsung-s23', 'brand': 'samsung', 'model': 'SM-S9110', 'os': 'Android 13',
     'ua': 'Mozilla/5.0 (Linux; Android 13; SM-S9110 Build/TP1A.220624.014; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'},
]


def validate_profile(cfg):
    """检查设备配置自洽性；返回问题列表。只校验本地，不能证明服务端常用设备绑定。"""
    from . import device
    cfg = cfg or {}
    try:
        profile = device.DeviceProfile(
            str(cfg.get('brand') or ''), str(cfg.get('model') or ''), str(cfg.get('ua') or ''))
        return device.profile_issues(profile)
    except Exception as e:
        return [str(e)]


def find_profile(brand, model):
    brand = str(brand or '').strip().lower()
    model = str(model or '').strip()
    for preset in PROFILE_PRESETS:
        if preset['brand'].lower() == brand and preset['model'] == model:
            return preset
    return None


def apply_profile(name=None, config_path=None, dry_run=False):
    """显式用户操作：套用预设。返回 previous/changed/backup；不自动被 repair 调用。"""
    preset = None
    for p in PROFILE_PRESETS:
        if name is None or p['name'] == name:
            preset = p
            break
    if preset is None:
        return {'ok': False, 'error': 'unknown profile: %s' % name}
    from . import config
    path = Path(config_path) if config_path else CONFIG
    previous = config.read_json_file(path) if path.exists() else {}
    changed = {k: previous.get(k) for k in ('brand', 'model', 'ua')
               if previous.get(k) != (preset['brand'] if k == 'brand' else preset['model'] if k == 'model' else preset['ua'])}
    if dry_run:
        return {'ok': True, 'dry_run': True, 'profile': preset['name'],
                'previous': {k: previous.get(k) for k in ('brand', 'model', 'ua')},
                'target': {'brand': preset['brand'], 'model': preset['model'], 'ua': preset['ua']},
                'changed': changed}
    updated = dict(previous)
    updated['brand'] = preset['brand']
    updated['model'] = preset['model']
    updated['ua'] = preset['ua']
    config.save_atomic(updated, path)
    return {'ok': True, 'profile': preset['name'], 'brand': preset['brand'],
            'model': preset['model'], 'previous': {k: previous.get(k) for k in ('brand', 'model', 'ua')},
            'changed': changed}


def _sha256(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _last_hash():
    if not AUDIT.exists():
        return 'GENESIS'
    last = None
    for line in AUDIT.read_text(encoding='utf-8').splitlines():
        if line.strip():
            last = line
    if not last:
        return 'GENESIS'
    try:
        return json.loads(last).get('hash', 'GENESIS')
    except Exception:
        return 'GENESIS'


_AUDIT_LOCK = threading.Lock()
AUDIT_KEY = WORK / '.audit.key'


def _audit_key():
    try:
        if AUDIT_KEY.exists():
            key = AUDIT_KEY.read_text(encoding='utf-8').strip()
            if len(key) >= 32:
                return key.encode('utf-8')
        WORK.mkdir(parents=True, exist_ok=True)
        key = secrets.token_hex(32)
        AUDIT_KEY.write_text(key, encoding='utf-8')
        try:
            from . import privacy
            privacy.harden_config(AUDIT_KEY)
        except Exception:
            pass
        return key.encode('utf-8')
    except Exception:
        return None


def audit_event(kind, detail=None):
    """追加哈希链事件：新事件 HMAC-SHA256（本机密钥），兼容旧 SHA256 事件。"""
    from . import privacy
    with _AUDIT_LOCK:
        WORK.mkdir(parents=True, exist_ok=True)
        prev = _last_hash()
        body = {'ts': datetime.now().isoformat(timespec='seconds'), 'kind': kind,
                'detail': privacy.redact_obj(detail or {}), 'prev': prev}
        canon = json.dumps(body, ensure_ascii=False, sort_keys=True)
        key = _audit_key()
        if key:
            body['alg'] = 'hmac-sha256'
            body['hash'] = hmac.new(key, (prev + canon).encode('utf-8'), hashlib.sha256).hexdigest()
        else:
            body['hash'] = _sha256(prev + canon)
        with open(AUDIT, 'a', encoding='utf-8') as f:
            f.write(json.dumps(body, ensure_ascii=False, sort_keys=True) + chr(10))
        return body['hash']


def verify_audit():
    if not AUDIT.exists():
        return {'ok': True, 'events': 0, 'note': 'no audit log yet'}
    prev = 'GENESIS'
    n = 0
    for line in AUDIT.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except Exception:
            return {'ok': False, 'events': n, 'error': 'malformed line %d' % (n + 1)}
        stored = ev.pop('hash', '')
        alg = ev.pop('alg', '')
        if ev.get('prev') != prev:
            return {'ok': False, 'events': n, 'error': 'broken chain at event %d' % (n + 1)}
        canon = json.dumps(ev, ensure_ascii=False, sort_keys=True)
        if alg == 'hmac-sha256':
            key = _audit_key()
            if not key or hmac.new(key, (prev + canon).encode('utf-8'), hashlib.sha256).hexdigest() != stored:
                return {'ok': False, 'events': n, 'error': 'hmac mismatch at event %d' % (n + 1)}
        elif _sha256(prev + canon) != stored:
            return {'ok': False, 'events': n, 'error': 'hash mismatch at event %d' % (n + 1)}
        prev = stored
        n += 1
    return {'ok': True, 'events': n, 'last': prev}


def purge(delete_work=False, remove_tasks=False, keep_state=True):
    """清理运行时痕迹：下载缓存/日志/截图/调试器；可选删除计划任务。"""
    result = {'removed': [], 'tasks_removed': False}
    if remove_tasks:
        for name in ('SportRunAutoMorningRun', 'SportRunAutoHealthRun'):
            try:
                subprocess.run(['schtasks', '/Delete', '/TN', name, '/F'], capture_output=True, timeout=30)
                result['removed'].append('task:' + name)
            except Exception:
                pass
        result['tasks_removed'] = True
    patterns = ['*.zip', '*.png', '*.log', '*.log.*', 'bootstrap_debugger.log', 'cdp_*.log', '*.tmp']
    if delete_work:
        if WORK.exists():
            shutil.rmtree(WORK, ignore_errors=True)
            result['removed'].append('work/')
        return result
    if WORK.exists():
        state = WORK / 'sportrun_state.json'
        state_backup = state.read_bytes() if (keep_state and state.exists()) else None
        for pat in patterns:
            for p in WORK.rglob(pat):
                try:
                    p.unlink()
                    result['removed'].append(str(p.relative_to(ROOT)))
                except Exception:
                    pass
        dbg = WORK / 'WMPFDebugger-main'
        if (dbg / 'logs').exists():
            shutil.rmtree(dbg / 'logs', ignore_errors=True)
            result['removed'].append('WMPFDebugger logs')
        if state_backup is not None:
            state.write_bytes(state_backup)
    return result


def trace_report(api=None, egress=False):
    """生成"服务端可见指纹"报告：本地痕迹清单 + 单次只读请求的完整可见字段。"""
    from . import privacy
    report = {'time': datetime.now().isoformat(), 'local_traces': [], 'request_view': {}, 'notes': []}
    for p in (CONFIG, ROOT / '.git/config'):
        report['local_traces'].append({'path': str(p.relative_to(ROOT)), 'exists': p.exists()})
    tasks = []
    try:
        from . import privacy
        text = privacy.run_text(['schtasks', '/Query', '/FO', 'CSV', '/NH'])
        import csv, io
        for row in csv.reader(io.StringIO(text)):
            if row and 'SportRunAuto' in str(row[0]):
                tasks.append(str(row[0]))
    except Exception:
        pass
    report['local_traces'].append({'scheduled_tasks': tasks})
    logs = [str(p.relative_to(ROOT)) for p in WORK.rglob('*.log')] if WORK.exists() else []
    report['local_traces'].append({'work_logs': logs, 'work_log_count': len(logs)})
    if api is not None:
        import requests
        t0 = time.time()
        headers = {}
        try:
            sess = requests.Session()
            prep = sess.prepare_request(requests.Request(
                'POST', str(api.cfg.get('api', '')) + '/f/api/getTimeStatus',
                headers={'User-Agent': str(api.cfg.get('ua', ''))},
                params={'mobileTime': int(time.time()), 'userid': api.cfg.get('userid', ''),
                        'openid': api.cfg.get('openid', ''), 'schoolId': api.cfg.get('schoolId', ''), 'runType': '1'}))
            headers = {k: (privacy.mask_text(v) if k.lower() == 'user-agent' else v) for k, v in prep.headers.items()}
        except Exception as e:
            headers = {'error': str(e)}
        r = api.get_time_status()
        dt = round((time.time() - t0) * 1000)
        report['request_view'] = {
            'path': '/f/api/getTimeStatus',
            'method': 'POST',
            'transport': 'query (params in URL)',
            'headers': headers,
            'http_version': 'HTTP/1.1 (requests/urllib3; server raw_version=11)',
            'cookie': 'none（客户端不复用会话，不回传 Set-Cookie）',
            'params': {'mobileTime': 'now', 'userid': '***', 'openid': '***', 'schoolId': api.cfg.get('schoolId'), 'runType': '1'},
            'latency_ms': dt,
            'retcode': r.get('retcode') if isinstance(r, dict) else None,
            'note': '以上 header 由与正式请求相同的 PreparedRequest 复现；服务端日志/网关可见 IP、时间、UA、路径、参数、签名。',
        }
        report['notes'].append('服务端可记录：来源 IP、时间、UA、openid/userid、参数、签名、返回码；这些不由客户端控制。')
    if egress:
        try:
            import urllib.request
            with urllib.request.urlopen('https://api.ipify.org?format=json', timeout=10) as resp:
                ip = json.loads(resp.read().decode()).get('ip')
            report['egress_ip'] = ip
            report['notes'].append('egress_ip 通过第三方服务查询，会产生额外外部请求；仅在需要时使用。')
        except Exception as e:
            report['egress_ip'] = 'query failed: %s' % e
    return report


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='sportrun opsec', description='OPSEC：指纹一致性/审计链/痕迹清理/指纹报告')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--fix-profile', nargs='?', const='xiaomi-m2012k11ac')
    ap.add_argument('--audit-verify', action='store_true')
    ap.add_argument('--purge', action='store_true')
    ap.add_argument('--yes', action='store_true', help='purge 时跳过确认')
    ap.add_argument('--dry-run', action='store_true', help='purge 只显示计划')
    ap.add_argument('--all', action='store_true', help='purge 时删除整个 work/')
    ap.add_argument('--remove-tasks', action='store_true')
    ap.add_argument('--trace', action='store_true')
    ap.add_argument('--json', action='store_true', help='JSON 输出（兼容）')
    ap.add_argument('--egress', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if args.fix_profile:
        print(json.dumps(apply_profile(args.fix_profile), ensure_ascii=False))
    if args.audit_verify:
        print(json.dumps(verify_audit(), ensure_ascii=False))
    if args.purge:
        if args.dry_run:
            print(json.dumps({'action': 'purge', 'all': bool(args.all),
                              'remove_tasks': bool(args.remove_tasks), 'dry_run': True},
                             ensure_ascii=False))
            return 0
        if not args.yes:
            if not sys.stdin.isatty():
                print('opsec purge 需要显式 --yes（非交互模式）', file=sys.stderr)
                return 2
            try:
                answer = input('确认清理本机痕迹%s？输入 YES: ' % ('（含整个 work/）' if args.all else ''))
            except (EOFError, OSError):
                print('opsec purge 需要显式 --yes（无法读取确认输入）', file=sys.stderr)
                return 2
            if answer.strip() != 'YES':
                print('已取消。')
                return 0
        print(json.dumps(purge(args.all, args.remove_tasks), ensure_ascii=False))
    if args.trace:
        from .api import SportRunAPI
        print(json.dumps(trace_report(SportRunAPI(), args.egress), ensure_ascii=False, indent=1))
    if args.check or not (args.fix_profile or args.audit_verify or args.purge or args.trace):
        cfg = {}
        try:
            path = CONFIG
            cfg = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        except Exception:
            pass
        out = {'profile': {'brand': cfg.get('brand'), 'model': cfg.get('model')},
               'profile_issues': validate_profile(cfg),
               'audit': verify_audit(),
               'profiles_available': [p['name'] for p in PROFILE_PRESETS]}
        print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())