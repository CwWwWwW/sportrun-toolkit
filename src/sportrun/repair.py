#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一修复/检测命令。

  sportrun repair [target ...] [--json] [--dry-run] [--force] [--yes]
  sportrun detect [target ...] [--json] [--offline] [--strict]
  sportrun -repair --config       兼容前置单横线写法

无 target = 全部对象。
检测: config device keys creds state tasks audit db api debugger node privacy env
修复: config device keys creds state tasks privacy audit db（node/debugger/api/env 给出手动提示）
"""
import argparse
import json
import os
import sys

from . import db
from . import server_errors
from . import doctor
from . import nodeutil
from . import privacy
from . import runner as R
from .paths import ROOT

DETECT_TARGETS = ['config', 'device', 'keys', 'creds', 'state', 'tasks', 'audit', 'db',
                  'api', 'debugger', 'node', 'privacy', 'env']
REPAIR_TARGETS = ['config', 'device', 'keys', 'creds', 'state', 'tasks', 'privacy',
                  'audit', 'db', 'node', 'debugger', 'api', 'env']
ALIASES = {'credentials': 'creds', 'key': 'keys', 'database': 'db', 'task': 'tasks',
           'debug': 'debugger', 'wmfp': 'debugger', 'local-state': 'state',
           'all': 'all', 'all-targets': 'all'}
MANUAL_REPAIRS = {'node', 'debugger', 'api', 'env'}
DESTRUCTIVE_REPAIRS = {'tasks', 'privacy', 'state', 'audit'}

CFG_PATH = ROOT / 'config/sportrun.json'


def _cfg():
    try:
        from .config import read_json_file
        return read_json_file(CFG_PATH)
    except Exception:
        return {}


def _item(target, status, detail, hint=''):
    return {'target': target, 'status': status, 'detail': detail, 'hint': hint}


def _port_open(port):
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            return s.connect_ex(('127.0.0.1', port)) == 0
    except Exception:
        return False


# ---------------- detect（只读） ----------------
def detect_config():
    if not CFG_PATH.exists():
        return _item('config', 'fail', '配置文件不存在', 'sportrun repair config')
    try:
        cfg = json.loads(CFG_PATH.read_text(encoding='utf-8'))
    except Exception as e:
        return _item('config', 'fail', 'JSON 损坏: %s' % e, 'sportrun repair config')
    required = ['openid', 'userid', 'datakey', 'linekey', 'schoolkey', 'schoolId', 'brand', 'model']
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        return _item('config', 'fail', '缺少: %s' % ', '.join(missing), 'sportrun repair config')
    try:
        from . import device as device_mod
        issues = device_mod.profile_issues(device_mod.DeviceProfile(
            cfg.get('brand', ''), cfg.get('model', ''), cfg.get('ua', '')))
        ua_ok = not issues
    except Exception:
        issues = ['设备档案无法校验']
        ua_ok = False
    return _item('config', 'ok' if ua_ok else 'warn',
                 '字段齐全' + ('' if ua_ok else '；' + '; '.join(issues)),
                 '' if ua_ok else 'sportrun repair device')


def detect_device():
    try:
        from . import opsec
        issues = opsec.validate_profile(_cfg())
    except Exception as e:
        return _item('device', 'warn', '校验失败: %s' % e)
    return _item('device', 'ok' if not issues else 'warn',
                 '一致' if not issues else str(issues), '' if not issues else 'sportrun repair device')


def detect_keys():
    cfg = _cfg()
    missing = [k for k in ('datakey', 'linekey', 'schoolkey') if not cfg.get(k)]
    return _item('keys', 'ok' if not missing else 'fail',
                 '齐全' if not missing else '缺少: %s' % ', '.join(missing),
                 '' if not missing else 'sportrun repair keys')


def detect_creds():
    cfg = _cfg()
    missing = [k for k in ('openid', 'userid') if not cfg.get(k)]
    if missing:
        return _item('creds', 'fail', '缺少: %s' % ', '.join(missing), 'sportrun repair creds')
    owner = ''
    try:
        owner = db.read_owner(cfg.get('openid'))
    except Exception:
        owner = ''
    return _item('creds', 'ok', '存在' + ('，数据库归属: %s' % owner if owner else '（数据库未登记）'),
                 '' if owner else 'sportrun repair db')


def detect_state():
    try:
        path = ROOT / 'work/sportrun_state.json'
        if not path.exists():
            return _item('state', 'ok', '尚无本地状态文件')
        st = json.loads(path.read_text(encoding='utf-8'))
        accounts = st.get('accounts') if isinstance(st.get('accounts'), dict) else {}
        legacy = list((ROOT / 'work').glob('sportrun_state.legacy-*.json'))
        detail = '日期=%s 账号=%d' % (st.get('date'), len(accounts))
        if legacy:
            detail += '；旧状态归档 %d 个' % len(legacy)
        return _item('state', 'ok', detail)
    except Exception as e:
        return _item('state', 'fail', '状态文件读取失败: %s' % e, 'sportrun repair state')


def detect_tasks():
    if os.name != 'nt':
        return _item('tasks', 'skipped', '非 Windows，跳过计划任务检测')
    try:
        item = doctor.check_tasks()
    except Exception as e:
        return _item('tasks', 'warn', str(e))
    return _item('tasks', item.get('status', 'warn'), item.get('detail', ''), item.get('hint', ''))


def detect_audit():
    try:
        from . import opsec
        res = opsec.verify_audit()
    except Exception as e:
        return _item('audit', 'warn', str(e))
    return _item('audit', 'ok' if res.get('ok') else 'fail',
                 '事件 %s 条%s' % (res.get('events'), '' if res.get('ok') else '；' + str(res.get('error'))),
                 '' if res.get('ok') else 'sportrun repair audit --force')


def detect_db():
    try:
        snap = db.read_snapshot()
    except Exception as e:
        return _item('db', 'fail', str(e), 'sportrun repair db')
    detail = '账号 %s / 分组 %s / 跑步记录 %s / 警告 %s' % (
        snap.get('accounts'), snap.get('groups'), snap.get('runs'), len(snap.get('warnings') or []))
    if not snap.get('exists'):
        return _item('db', 'warn', detail, '首次运行会自动创建主库，或执行 sportrun db init')
    bad = bool(snap.get('warnings') or snap.get('duplicate_openids') or snap.get('active_count', 1) > 1)
    return _item('db', 'warn' if bad else 'ok', detail, 'sportrun repair db' if bad else '')


def detect_api(offline=False):
    if offline:
        return _item('api', 'skipped', '--offline 跳过')
    try:
        R.reload_config()
        home = R.get_home()
        home_err = server_errors.classify_server_error(home)
        if home_err and home_err.code == '000017':
            return _item('api', 'fail',
                         'getHome 返回 000017：设备绑定不符（不是 creds/config 本身）',
                         '核对该账号真实常用设备；不要自动轮换设备档案')
        personal = R.get_personal()
        ts = R.get_time_status()
        line = R.get_run_line(_cfg().get('campus_default') or 'shangchuan')
    except Exception as e:
        return _item('api', 'fail', '请求异常: %s' % e, '检查网络/代理/keys')
    codes = {'getHome': home.get('retcode'), 'getPersonaldata': personal.get('retcode'),
             'getTimeStatus': ts.get('retcode'), 'getRunLine': line.get('retcode')}
    bad = {k: v for k, v in codes.items() if v not in ('000000', '000012')}
    detail = '; '.join('%s=%s' % (k, v) for k, v in codes.items())
    if line.get('retcode') == '000012':
        detail += '；存在未结束跑步 detailId=%s' % line.get('detailId')
    return _item('api', 'ok' if not bad else 'fail', detail,
                 '' if not bad else 'sportrun repair creds / sportrun repair config')


def detect_debugger():
    ports = {62000: _port_open(62000), 9421: _port_open(9421)}
    ok = all(ports.values())
    extra = []
    try:
        extra.append(doctor.check_wmpfdebugger())
        extra.append(doctor.check_offsets())
    except Exception:
        pass
    st = 'ok' if ok and all(x.get('status') == 'ok' for x in extra) else (
        'warn' if ok or extra else 'fail')
    detail = '端口: %s' % ports
    if extra:
        detail += '; ' + '; '.join('%s=%s' % (x.get('name'), x.get('detail')) for x in extra)
    return _item('debugger', st, detail,
                 '' if st == 'ok' else 'cd work/WMPFDebugger-main && npx tsx src/index.ts')


def detect_node():
    path = nodeutil.resolve_node()
    return _item('node', 'ok' if path else 'fail', path or '未找到 Node>=22',
                 '' if path else 'sportrun bootstrap（或安装 Node 22+）')


def detect_privacy():
    try:
        res = privacy.check()
    except Exception as e:
        return _item('privacy', 'warn', str(e))
    return _item('privacy', 'ok', json.dumps(res, ensure_ascii=False)[:400])


def detect_env():
    checks = []
    for name in ('check_python_deps', 'check_wechat', 'check_registry'):
        try:
            checks.append(getattr(doctor, name)())
        except Exception as e:
            checks.append({'name': name, 'status': 'warn', 'detail': str(e)})
    st = 'fail' if any(c.get('status') == 'fail' for c in checks) else (
        'warn' if any(c.get('status') == 'warn' for c in checks) else 'ok')
    detail = '; '.join('%s=%s' % (c.get('name'), c.get('detail')) for c in checks)
    hints = '; '.join(c.get('hint') for c in checks if c.get('hint'))
    return _item('env', st, detail, hints)


def _detectors(offline=False):
    return {
        'config': detect_config, 'device': detect_device, 'keys': detect_keys,
        'creds': detect_creds, 'state': detect_state, 'tasks': detect_tasks,
        'audit': detect_audit, 'db': detect_db,
        'api': lambda: detect_api(offline),
        'debugger': detect_debugger, 'node': detect_node, 'privacy': detect_privacy,
        'env': detect_env,
    }


DETECTORS = _detectors(False)


# ---------------- repair ----------------
def repair_config():
    # 损坏时先备份，不直接覆盖可能可恢复的内容
    if CFG_PATH.exists():
        try:
            from .config import read_json_file
            cfg = read_json_file(CFG_PATH)
        except Exception:
            import time
            backup = CFG_PATH.with_name(CFG_PATH.name + '.corrupt-%d' % int(time.time()))
            backup.write_bytes(CFG_PATH.read_bytes())
            cfg = {}
    else:
        cfg = {}
    changed = []
    for key, val in {'campus_default': 'shangchuan', 'pace': '6:00', 'km': 1.52,
                     'api': 'https://go.sportoa.com'}.items():
        if not cfg.get(key):
            cfg[key] = val
            changed.append(key)
    if not cfg.get('stealth'):
        cfg['stealth'] = True
        changed.append('stealth')
    CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if changed or not CFG_PATH.exists():
        CFG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
    try:
        privacy.harden_config(CFG_PATH)
    except Exception:
        pass
    from . import opsec
    issues = opsec.validate_profile(cfg)
    if issues:
        return _item('config', 'warn',
                     '已补齐非设备字段；设备配置未自动修改: %s' % '; '.join(issues),
                     'sportrun repair device')
    return _item('config', 'ok', '已补齐: %s' % ', '.join(changed) if changed else '完整')


def repair_device(dry_run=False):
    """只修复可证明安全的本地字段；不自动把账号身份改成某个硬编码机型。"""
    try:
        from . import opsec, config as config_mod
        cfg = _cfg()
        issues = opsec.validate_profile(cfg)
        if not issues:
            return _item('device', 'ok', '本地档案一致（服务端常用设备绑定无法由本地验证）')
        brand = str(cfg.get('brand') or '')
        model = str(cfg.get('model') or '')
        preset = opsec.find_profile(brand, model)
        if not preset:
            return _item('device', 'warn',
                         '设备配置不完整/不一致，且无法从 brand/model 匹配已知预设: %s' % '; '.join(issues),
                         '请核对账号真实常用设备后手动设置 brand/model/ua，或使用 opsec --fix-profile <预设名>')
        previous_ua = str(cfg.get('ua') or '')
        target_ua = preset['ua']
        if dry_run:
            return _item('device', 'warn',
                         '将仅修复 UA（brand/model 保持不变）: %s -> %s' % (previous_ua[:60], target_ua[:60]),
                         'sportrun repair device')
        backup = CFG_PATH.with_name(CFG_PATH.name + '.bak-device')
        if CFG_PATH.exists():
            backup.write_bytes(CFG_PATH.read_bytes())
        updated = dict(cfg)
        updated['ua'] = target_ua
        config_mod.save_atomic(updated, CFG_PATH)
        try:
            from . import privacy
            privacy.harden_config(CFG_PATH)
        except Exception:
            pass
        try:
            from . import runner as R
            R.reload_config()
        except Exception:
            pass
        return _item('device', 'ok',
                     '已仅修复 UA（brand/model 不变，备份 %s）' % backup.name)
    except Exception as e:
        return _item('device', 'fail', '修复失败: %s' % e, 'sportrun repair device')
def repair_keys():
    cfg = _cfg()
    if all(cfg.get(k) for k in ('datakey', 'linekey', 'schoolkey')):
        return _item('keys', 'ok', '齐全')
    try:
        from . import keys
        keys.main([])
        cfg = _cfg()
        still = [k for k in ('datakey', 'linekey', 'schoolkey') if not cfg.get(k)]
        return _item('keys', 'ok' if not still else 'warn',
                     '已重新提取' if not still else '仍缺少: %s' % ', '.join(still),
                     '' if not still else '打开一次 SportRun 后重试')
    except Exception as e:
        return _item('keys', 'warn', '提取失败: %s' % e, 'sportrun repair keys')


def repair_creds():
    cfg = _cfg()
    if cfg.get('openid') and cfg.get('userid'):
        return _item('creds', 'ok', 'openid/userid 已有')
    if not _port_open(62000):
        return _item('creds', 'warn', '缺少凭据且调试器未运行', '启动 WMPFDebugger 后重试')
    try:
        from . import credentials
        credentials.main(['--sync'])
        cfg = _cfg()
        return _item('creds', 'ok' if cfg.get('openid') else 'warn',
                     '已同步' if cfg.get('openid') else '仍未获取到',
                     '' if cfg.get('openid') else '登录微信+打开 SportRun 后重试')
    except Exception as e:
        return _item('creds', 'warn', '同步失败: %s' % e)


def repair_state():
    try:
        state = ROOT / 'work/sportrun_state.json'
        if not state.exists():
            return _item('state', 'ok', '尚无状态文件')
        json.loads(state.read_text(encoding='utf-8'))
        return _item('state', 'ok', '状态文件可解析（不会伪造今日完成标记）')
    except Exception:
        import time
        backup = state.with_name(state.name + '.corrupt-%d' % int(time.time()))
        try:
            backup.write_bytes(state.read_bytes())
            state.write_text(json.dumps({'date': '', 'accounts': {}}), encoding='utf-8')
            return _item('state', 'ok', '状态损坏，已备份到 %s 并重建空状态' % backup.name)
        except Exception as e2:
            return _item('state', 'fail', '修复失败: %s' % e2)


def repair_tasks():
    if os.name != 'nt':
        return _item('tasks', 'skipped', '非 Windows，跳过')
    script = ROOT / 'scripts/install_tasks.ps1'
    if not script.exists():
        return _item('tasks', 'warn', '缺少 scripts/install_tasks.ps1')
    try:
        out = privacy.run_text(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                                '-File', str(script)], timeout=120)
    except Exception as e:
        return _item('tasks', 'warn', '安装失败: %s' % e, '以管理员运行 scripts/install_tasks.ps1')
    ok = 'SportRunAuto' in out and 'ERROR' not in out.upper()
    return _item('tasks', 'ok' if ok else 'warn', out[-300:],
                 '' if ok else '以管理员运行 scripts/install_tasks.ps1')


def repair_privacy():
    try:
        hardened = privacy.harden_config()
        scrubbed = privacy.scrub_logs()
        return _item('privacy', 'ok', 'ACL: %s；日志处理 %s 个文件' % (hardened, len(scrubbed)))
    except Exception as e:
        return _item('privacy', 'warn', str(e))


def repair_audit(force=False):
    try:
        from . import opsec
        res = opsec.verify_audit()
        if res.get('ok'):
            return _item('audit', 'ok', '事件 %s 条，链正常' % res.get('events'))
        if not force:
            return _item('audit', 'warn', '审计链损坏（未修改）', '确认无外部修改后: sportrun repair audit --force')
        import time
        audit = ROOT / 'work/audit.jsonl'
        backup = ROOT / ('work/audit.broken-%d.jsonl' % int(time.time()))
        if audit.exists():
            backup.write_bytes(audit.read_bytes())
            audit.unlink()
        return _item('audit', 'ok', '已备份到 %s 并重建空链' % backup.name)
    except Exception as e:
        return _item('audit', 'fail', str(e))


def repair_db():
    try:
        report = db.check_consistency(fix=True, import_legacy=True)
        return _item('db', 'ok' if report.get('ok') else 'warn',
                     '账号 %s / 分组 %s / 修复 %s / 警告 %s' % (
                         report.get('accounts'), report.get('groups'),
                         len(report.get('fixed') or []), len(report.get('warnings') or [])),
                     '' if report.get('ok') else 'sportrun db check')
    except Exception as e:
        return _item('db', 'fail', str(e))


REPAIRS = {
    'config': repair_config, 'device': repair_device, 'keys': repair_keys,
    'creds': repair_creds, 'state': repair_state, 'tasks': repair_tasks,
    'privacy': repair_privacy, 'audit': repair_audit, 'db': repair_db,
}


# ---------------- runner ----------------
def _expand_targets(raw, defaults):
    out = []
    for token in raw:
        for part in str(token).split(','):
            part = part.strip()
            if not part:
                continue
            part = ALIASES.get(part, part)
            if part == 'all':
                return list(defaults)
            if part not in defaults:
                return None
            if part not in out:
                out.append(part)
    return out or list(defaults)


def _print_item(item, quiet=False):
    if quiet:
        return
    label = {'ok': 'OK', 'warn': 'WARN', 'fail': 'FAIL', 'skipped': 'SKIP'}.get(item['status'], item['status'])
    print('[%s] %-10s %s' % (label, item['target'], item['detail']))
    if item.get('hint'):
        print('       -> %s' % item['hint'])


def run_detect(targets, as_json=False, offline=False, strict=False, quiet=False):
    detectors = _detectors(True) if offline else DETECTORS
    items = []
    for target in targets:
        try:
            item = detectors[target]()
        except Exception as e:
            item = _item(target, 'fail', '检测异常: %s' % e)
        items.append(item)
        if not as_json:
            _print_item(item, quiet)
    fail = sum(1 for i in items if i['status'] == 'fail')
    warn = sum(1 for i in items if i['status'] == 'warn')
    if as_json:
        print(json.dumps({'command': 'detect', 'targets': items,
                          'summary': {'ok': sum(1 for i in items if i['status'] == 'ok'),
                                      'warn': warn,
                                      'skipped': sum(1 for i in items if i['status'] == 'skipped'),
                                      'fail': fail}},
                         ensure_ascii=False, indent=1))
    elif not quiet:
        print('检测完成：%s' % ('全部通过' if fail == 0 else '%d 项失败，可运行 sportrun repair' % fail))
    if fail:
        return 1
    if strict and warn:
        return 1
    return 0


def run_repair(targets, as_json=False, force=False, dry_run=False, offline=False, quiet=False, yes=False):
    if dry_run:
        items = []
        detectors = _detectors(True) if offline else DETECTORS
        for target in targets:
            if target == 'device':
                item = repair_device(dry_run=True)
            else:
                detector = detectors.get(target)
                item = detector() if detector else _item(target, 'warn', '无 dry-run 预览')
            items.append(item)
            if not as_json:
                _print_item(item, quiet)
        if as_json:
            print(json.dumps({'command': 'repair', 'dry_run': True, 'targets': items},
                             ensure_ascii=False, indent=1))
        return 1 if any(i['status'] == 'fail' for i in items) else 0
    items = []
    for target in targets:
        if target in DESTRUCTIVE_REPAIRS and not yes and not force:
            item = _item(target, 'warn', '有副作用，未执行；确认后加 --yes（或 --force）',
                         'sportrun repair %s --yes' % target)
        elif target in MANUAL_REPAIRS:
            item = _item(target, 'warn', '需要按检测提示手动处理（sportrun detect %s）' % target)
        else:
            fn = REPAIRS.get(target)
            if fn is None:
                item = _item(target, 'skipped', '无自动修复动作')
            else:
                try:
                    if target == 'audit':
                        item = fn(force=force)
                    else:
                        item = fn()
                except Exception as e:
                    item = _item(target, 'fail', '修复异常: %s' % e)
        items.append(item)
        if not as_json:
            _print_item(item, quiet)
    fail = sum(1 for i in items if i['status'] == 'fail')
    if as_json:
        print(json.dumps({'command': 'repair', 'targets': items,
                          'summary': {'ok': sum(1 for i in items if i['status'] == 'ok'),
                                      'warn': sum(1 for i in items if i['status'] == 'warn'),
                                      'skipped': sum(1 for i in items if i['status'] == 'skipped'),
                                      'fail': fail}}, ensure_ascii=False, indent=1))
    elif not quiet:
        print('修复完成：%s' % ('无失败' if fail == 0 else '%d 项失败，请按提示处理' % fail))
    return 0 if fail == 0 else 1


def _normalize(argv):
    argv = list(argv)
    if argv and argv[0].lstrip('-') in ('repair', 'detect') and argv[0].startswith('-'):
        argv[0] = argv[0].lstrip('-')
    if argv and argv[0] in ('repair', 'detect'):
        out = [argv[0]]
        for tok in argv[1:]:
            if tok.startswith('-') and not tok.startswith('--') and len(tok) > 2:
                name = tok[1:].split('=', 1)[0]
                if name in ('target', 'json', 'dry-run', 'force', 'yes', 'offline',
                            'strict', 'quiet', 'all'):
                    tok = '--' + tok[1:]
            out.append(tok)
        return out
    return argv


def main(argv=None):
    argv = _normalize(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0
    action = argv[0].lstrip('-')
    if action not in ('repair', 'detect'):
        print('未知动作: %s（可用 repair/detect）' % argv[0])
        return 2
    known = set(DETECT_TARGETS + REPAIR_TARGETS + list(ALIASES))
    fixed_argv = [argv[0]]
    for tok in argv[1:]:
        if tok.startswith('--') and tok[2:] in known:
            fixed_argv.extend(['--target', tok[2:]])
        else:
            fixed_argv.append(tok)
    argv = fixed_argv
    ap = argparse.ArgumentParser(prog='sportrun ' + action, add_help=False)
    ap.add_argument('targets', nargs='*')
    ap.add_argument('--target', action='append', default=[])
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--yes', action='store_true')
    ap.add_argument('--offline', action='store_true')
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--quiet', action='store_true')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('-h', '--help', action='store_true')
    try:
        args = ap.parse_args(argv[1:])
    except SystemExit:
        return 2
    if args.help:
        print(__doc__)
        return 0
    extra_targets = []
    cleaned = []
    for tok in argv[1:]:
        if tok.startswith('--') and tok[2:] in (DETECT_TARGETS + REPAIR_TARGETS + list(ALIASES)):
            extra_targets.append(tok[2:])
        else:
            cleaned.append(tok)
    if extra_targets:
        try:
            args = ap.parse_args(cleaned)
        except SystemExit:
            return 2
    raw = list(args.targets) + list(args.target) + extra_targets
    if args.all:
        raw = []
    defaults = DETECT_TARGETS if action == 'detect' else REPAIR_TARGETS
    targets = _expand_targets(raw, defaults)
    if targets is None:
        print('未知 target；检测: %s' % ' '.join(DETECT_TARGETS))
        print('修复: %s' % ' '.join(REPAIR_TARGETS))
        return 2
    if action == 'detect':
        return run_detect(targets, as_json=args.json, offline=args.offline,
                          strict=args.strict, quiet=args.quiet)
    return run_repair(targets, as_json=args.json, force=args.force,
                      dry_run=args.dry_run, offline=args.offline, quiet=args.quiet, yes=args.yes)


if __name__ == '__main__':
    sys.exit(main())