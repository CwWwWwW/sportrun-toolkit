#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun（思博特）PC 端模拟跑步机 —— 通过直连 SportRun 后端 API 完成"健康跑"打卡。
仅用于本机环境，依赖已经获取的微信 openid/userid（从微信小程序会话中提取）。

特性：
  --check        查看当前时间窗、学期进度、校区跑道配置
  --run          立即执行一次健康跑模拟（若不在时间窗内会提示）
  --auto         等待进入当天健康跑时间窗后自动执行一次
  --campus NAME  wenxiang(文翔路, 默认) / shangchuan(上川路)
  --pace MM:SS   模拟配速（默认 6:00 /km，须在男生 3:00-8:00 区间）
  --km N         模拟里程（默认 1.52 km，须 >=1.5）
  --dry-run      只打印将要发送的数据，不真正调用 start/stop
"""
import argparse, atexit, hashlib, json, math, os, random, socket, subprocess, sys, time
from pathlib import Path
from datetime import datetime, date, timedelta

import requests

from . import privacy
from . import opsec
from . import nodeutil
from . import server_errors

# ---------------- 基础配置（凭据放在 gitignore 的 sportrun_config.json） ----------------
from .paths import ROOT
from . import config as config_mod
from . import device as device_mod

WORK = ROOT / 'work'
try:
    WORK.mkdir(parents=True, exist_ok=True)
except Exception:
    pass
LOG = WORK / 'sportrun_auto.log'
STATE = WORK / 'sportrun_state.json'
_CFG_PATH = ROOT / 'config/sportrun.json'
_DEFAULT_CAMPUS = {
    'wenxiang':  {'areaNo': 'SH00100501', 'name': '文翔路校区', 'probe': (31.048057, 121.196976)},
    'shangchuan': {'areaNo': 'SH00100502', 'name': '上川路校区', 'probe': (31.280848, 121.656922)},
}
CAMPUS = {k: dict(v) for k, v in _DEFAULT_CAMPUS.items()}
_CFG = {}
API = 'https://go.sportoa.com'
DATAKEY = ''
OPENID = ''
USERID = ''
SCHOOL_ID = ''
UA = ''
BRAND = ''
MODEL = ''
DEVICE_PROFILE = None
PROXIES = {'http': 'http://127.0.0.1:7897', 'https': 'http://127.0.0.1:7897'}
HEADERS = {'Content-Type': 'application/x-www-form-urlencoded'}


class RuntimeContextError(ValueError):
    """当前运行上下文（账号/设备）缺失或不完整。"""


def _request(method, url, **kw):
    """代理策略：配置了 proxies 就只走它（保证出口 IP 固定）；否则直连优先、失败再用本机 Clash。"""
    last = None
    cfg_proxies = _CFG.get('proxies')
    if isinstance(cfg_proxies, str):
        try:
            cfg_proxies = json.loads(cfg_proxies)
        except Exception:
            cfg_proxies = None
    candidates = [cfg_proxies] if cfg_proxies else [None, PROXIES]
    for proxies in candidates:
        try:
            if proxies:
                kw['proxies'] = proxies
            return requests.request(method, url, timeout=kw.pop('timeout', 30), **kw)
        except Exception as e:
            last = e
    raise last


def _build_campus(cfg):
    new = {k: dict(v) for k, v in _DEFAULT_CAMPUS.items()}
    try:
        for k, v in (cfg.get('campus') or {}).items():
            if k in new and isinstance(v, dict):
                if v.get('areaNo'):
                    new[k]['areaNo'] = v['areaNo']
                if v.get('latitude') is not None and v.get('longitude') is not None:
                    new[k]['probe'] = (float(v['latitude']), float(v['longitude']))
    except Exception:
        pass
    return new


def _validate_identity(cfg):
    openid = str(cfg.get('openid') or '')
    userid = str(cfg.get('userid') or '')
    text = openid + userid
    issues = []
    if not openid:
        issues.append('openid 为空')
    if not userid:
        issues.append('userid 为空')
    if '*' in text or '...' in text:
        issues.append('openid/userid 是打码或占位值')
    return issues


def reload_config(path=None, require_identity=False):
    """重新加载配置并一次性发布运行时快照。

    失败（JSON 损坏/设备配置非法/身份缺失）时不修改旧快照，异常向外抛出。
    """
    global _CFG_PATH, _CFG, API, DATAKEY, OPENID, USERID, SCHOOL_ID, UA
    global BRAND, MODEL, DEVICE_PROFILE, HEADERS, CAMPUS
    if path is not None:
        _CFG_PATH = Path(path)
    cfg = config_mod.load_strict(_CFG_PATH)
    if require_identity:
        issues = _validate_identity(cfg)
        if issues:
            raise RuntimeContextError('运行上下文不完整: ' + '; '.join(issues))
    account = None
    openid = str(cfg.get('openid') or '')
    if openid:
        try:
            from . import db
            if db.MASTER_PATH.exists():
                account = db.get_account(openid)
        except Exception:
            account = None
    if require_identity and account is not None and str(account.get('status') or 'active') != 'active':
        raise RuntimeContextError('当前账号已归档/删除，不能执行: %s' % openid)
    profile = device_mod.resolve_profile(cfg, account)
    new_campus = _build_campus(cfg)
    # 所有校验/解析完成后才发布，避免半更新状态。
    _CFG = cfg
    API = cfg.get('api') or 'https://go.sportoa.com'
    DATAKEY = cfg.get('datakey') or ''
    OPENID = cfg.get('openid') or ''
    USERID = cfg.get('userid') or ''
    SCHOOL_ID = cfg.get('schoolId') or ''
    UA = profile.user_agent
    BRAND = profile.brand
    MODEL = profile.model
    DEVICE_PROFILE = profile
    HEADERS = {'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA}
    CAMPUS = new_campus
    return cfg


def _ensure_device():
    if DEVICE_PROFILE is None:
        reload_config()
    return DEVICE_PROFILE


def _require_runtime_context():
    profile = _ensure_device()
    issues = _validate_identity(_CFG)
    if issues:
        raise RuntimeContextError('运行上下文不完整: ' + '; '.join(issues))
    return profile


try:
    reload_config()
except Exception:
    # 保留空快照，首次真实请求/do_run 会显式报错，不静默使用硬编码设备。
    pass
def load_state():
    try:
        return json.loads(STATE.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except Exception as e:
        log('状态文件损坏（%s）：%s，已尝试备份' % (STATE, e))
        try:
            STATE.replace(STATE.with_suffix('.corrupt-%d.json' % int(time.time())))
        except Exception:
            pass
        return {}


def save_state(obj):
    try:
        tmp = STATE.with_suffix('.tmp')
        tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
        os.replace(tmp, STATE)
    except Exception as e:
        log('保存状态失败: %s' % e)


def _identity_key():
    """本地每日状态按账号隔离：openid 优先，其次 userid。"""
    return OPENID or ('user:%s' % USERID if USERID else 'unknown')


def _legacy_archive(st, today):
    """旧版状态没有账号归属，备份后清空，避免切号后误判为今日已跑。"""
    try:
        arch = STATE.with_name('sportrun_state.legacy-%s.json' % today.replace('-', ''))
        if not arch.exists():
            arch.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding='utf-8')
        save_state({'date': today, 'accounts': {}})
        log('检测到旧版本地状态没有账号归属，已归档到 %s，并按当前账号重新开始。' % arch.name)
    except Exception as e:
        log('旧版本地状态归档失败: %s' % e)
    return {}


def today_state():
    """仅诊断/兼容旧状态，不得作为执行判定依据。"""
    st = load_state()
    today = date.today().isoformat()
    if st.get('date') != today:
        return {}
    accounts = st.get('accounts')
    if isinstance(accounts, dict):
        entry = accounts.get(_identity_key())
        return entry if isinstance(entry, dict) else {}
    owner = st.get('openid') or st.get('userid')
    if owner:
        return ({k: st[k] for k in ('health', 'morning') if k in st}
                if owner in (OPENID, USERID) else {})
    if st.get('health') or st.get('morning'):
        return _legacy_archive(st, today)
    return {}


def mark_done(kind, info):
    st = load_state()
    today = date.today().isoformat()
    if st.get('date') != today:
        st = {'date': today, 'accounts': {}}
    accounts = st.get('accounts')
    if not isinstance(accounts, dict):
        accounts = {}
        st['accounts'] = accounts
    entry = accounts.setdefault(_identity_key(), {})
    payload = dict(info)
    payload.setdefault('openid_tail', OPENID[-6:] if OPENID else '')
    payload.setdefault('userid_tail', USERID[-4:] if USERID else '')
    entry[kind] = payload
    st.pop('health', None)
    st.pop('morning', None)
    st.pop('openid', None)
    st.pop('userid', None)
    save_state(st)
    try:
        from . import db
        db.ensure_account(OPENID, USERID, SCHOOL_ID, source='runner', resurrect=False)
        db.add_run(OPENID, kind, today, payload.get('detailId') or '', payload.get('mileage') or 0,
                   payload.get('ts') or time.time(), {'source': 'runner'})
        db.set_daily(OPENID, today, kind, payload.get('detailId') or '', payload.get('mileage') or 0, payload.get('ts') or time.time())
    except Exception:
        pass


def log(msg):
    line = privacy.mask_text('%s %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg))
    try:
        privacy.rotate_log(LOG)
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        with LOG.open('a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


def md5(s):
    return hashlib.md5(s.encode('utf-8')).hexdigest()


def sort_key(d, key):
    items = []
    for k in sorted(d):
        v = d[k]
        if v is None or str(v) == '' or str(v) == '0':
            continue
        items.append('%s=%s' % (k, v))
    return '&'.join(items) + '&key=' + key


def post(path, data, ua=True):
    hdr = dict(HEADERS) if ua else {'Content-Type': 'application/x-www-form-urlencoded'}
    try:
        r = _request('POST', API + path, data=data, headers=hdr, timeout=30)
    except Exception as e:
        log('请求异常 %s: %s' % (path, e))
        return {'retcode': 'NET_ERR', 'retmsg': str(e)}
    if r.status_code != 200:
        log('HTTP %s %s: %s' % (r.status_code, path, r.text[:300]))
        try:
            body = r.json()
        except Exception:
            body = None
        if isinstance(body, dict) and (body.get('retcode') or body.get('code')):
            body = dict(body)
            body['http'] = r.status_code
            return body
        return {'retcode': 'HTTP_%d' % r.status_code, 'retmsg': r.text[:300], 'http': r.status_code}
    try:
        return r.json()
    except Exception:
        return {'raw': r.text[:500], 'retcode': 'PARSE_ERR'}


# ---------------- 业务 API ----------------
def get_home():
    profile = _require_runtime_context()
    base = {'userid': USERID, 'openid': OPENID, 'brand': profile.brand}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d['model'] = profile.model
    return post('/f/api/getHome', d)


def _safe_json_request(path):
    _require_runtime_context()
    try:
        r = _request('POST', API + path, headers={'User-Agent': UA}, timeout=30)
    except Exception as e:
        return {'retcode': 'NET_ERR', 'retmsg': str(e)}
    if r.status_code != 200:
        return {'retcode': 'HTTP_%d' % r.status_code, 'retmsg': r.text[:200]}
    try:
        return r.json()
    except Exception:
        return {'retcode': 'PARSE_ERR', 'raw': r.text[:300]}


def get_personal():
    return _safe_json_request('/f/api/getPersonaldata?openid=%s&userid=%s' % (OPENID, USERID))


def get_time_status():
    ts = int(time.time())
    return _safe_json_request('/f/api/getTimeStatus?mobileTime=%d&userid=%s&openid=%s&schoolId=%s&runType=1' % (
        ts, USERID, OPENID, SCHOOL_ID))


def get_run_line(campus, apply_count=20):
    _require_runtime_context()
    c = CAMPUS[campus]
    lat, lng = c['probe']
    d = {'openid': OPENID, 'longitude': str(lng), 'latitude': str(lat),
         'extendType': '0', 'applyCount': str(apply_count), 'areaNo': c['areaNo'],
         'mileage': '0', 'swipeStatus': '0'}
    return post('/f/api/getRunLine', d)


def get_wxlogin_code(timeout=60):
    """通过 WMPFDebugger CDP 获取一次性 wx.login code。"""
    script = ROOT / 'tools' / 'cdp_wxlogin.js'
    node = nodeutil.resolve_node()
    if not node:
        log('未找到 Node.js >=22（可运行 sportrun bootstrap 下载便携版）')
        return None
    if not script.exists():
        log('缺少 CDP 脚本: %s' % script)
        return None
    try:
        proc = subprocess.run([node, str(script)], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=timeout)
    except Exception as e:
        log('获取 wx.login code 异常: %s' % e)
        return None
    output = ((proc.stdout or '') + (proc.stderr or '')).strip()
    for line in output.splitlines():
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            data = json.loads(line)
        except Exception:
            continue
        if data.get('code'):
            return data['code']
        if data.get('error'):
            log('获取 wx.login code 失败: %s' % data['error'])
            return None
    log('获取 wx.login code 失败: %s' % output[-300:])
    return None


def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target=None):
    """计算服务端允许的跑步时长（秒）。minTime/maxTime 单位固定为分钟。"""
    def minutes_to_sec(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v * 60.0 if v > 0 else None

    lo = minutes_to_sec(min_time)
    hi = minutes_to_sec(max_time)
    if lo is not None and hi is not None and lo > hi:
        raise ValueError('服务端 minTime > maxTime: %s > %s' % (min_time, max_time))
    pace_lo = float(target_km) * 180.0
    pace_hi = float(target_km) * 480.0
    lower = max([x for x in (lo, pace_lo) if x is not None] or [60.0])
    upper = min([x for x in (hi, pace_hi) if x is not None] or [10 ** 6])
    duration = float(pace_s_per_km) * float(target_km)
    duration = max(duration, lower + 5)
    duration = min(duration, upper - 5)
    if duration < lower:
        duration = (lower + upper) / 2.0
    return max(60.0, duration)


def clear_unfinished_run(detail_id, code=None):
    """结束遗留的未结束跑步（getRunLine/startRun 返回 000012 时使用）。"""
    if not code:
        code = get_wxlogin_code()
    if not code:
        return {'retcode': 'NO_CODE', 'retmsg': '缺少 wx.login code，无法结束遗留跑步'}
    log('尝试结束遗留跑步 detailId=%s ...' % detail_id)
    return stop_run(detail_id, int(time.time()), 0.0, [], 0,
                    remarks='结束上次跑步记录', stop_code=code)


def start_run(campus, line, lat, lng, run_type=1):
    profile = _require_runtime_context()
    base = {'openid': OPENID, 'runType': str(run_type), 'longitude': str(lng), 'latitude': str(lat)}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d.update({'lineId': str(line.get('lineId', 0)), 'userid': USERID, 'batchNo': '',
              'areaNo': CAMPUS[campus]['areaNo'], 'brand': profile.brand, 'model': profile.model,
              'runEvidence': '', 'runSimilarity': 0})
    return post('/f/api/startRun', d)


def punch_card(detail_id, device_id, lat, lng):
    _require_runtime_context()
    base = {'openid': OPENID, 'detailId': str(detail_id), 'deviceId': str(device_id)}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d['longitude'] = str(lng)
    d['latitude'] = str(lat)
    return post('/f/api/runPunchCard', d)


def stop_run(detail_id, end_time, mileage, meters_array, seq_no, run_type=1, swipe_status=0,
             remarks='999999', stop_code=None):
    """结束跑步。openid 必须是 wx.login code（服务端用它换 openid），未传则自动获取。"""
    _require_runtime_context()
    code = stop_code
    if not code:
        ident = current_wechat_identity()
        if ident and OPENID and ident.get('openid') != OPENID:
            log('stopRun 前身份校验失败：当前微信 %s... 与配置 %s... 不一致，已中止 stop（可能残留）'
                % ((ident.get('openid') or '')[-6:], (OPENID or '')[-6:]))
            return {'retcode': 'IDENTITY_CHANGED', 'retmsg': '当前微信与配置账号不一致'}
        code = get_wxlogin_code()
    if not code:
        return {'retcode': 'NO_CODE', 'retmsg': '缺少 wx.login code（WMPFDebugger 未运行或小程序未打开）'}
    profile = _ensure_device()
    base = {'openid': code, 'detailId': str(detail_id), 'longitude': '', 'latitude': '',
            'endTime': str(end_time), 'mileage': str(mileage), 'runType': str(run_type)}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d.update({
        'brand': profile.brand, 'model': profile.model, 'extentStatus': 1,
        'checkType': 0, 'checkUpload': 2, 'continueCount': 0, 'positionCount': 0,
        'seqNo': int(seq_no), 'fenceSum': 0, 'remarks': remarks,
        'suspendTime': 0, 'suspendCount': 0, 'swipeStatus': int(swipe_status),
        'metersArray': json.dumps(meters_array, ensure_ascii=False),
        'shakeSum': int(random.randint(6, 16)),
    })
    return post('/f/api/stopRun', d)


# ---------------- 运行互斥 / 前置检查 / 异常清理 ----------------
_ACTIVE_DETAIL = None
LAST_RUN_RESULT = {}
_RUN_LOCK_FILE = WORK / '.run.lock'
try:
    import msvcrt as _msvcrt
except Exception:  # pragma: no cover - 非 Windows
    _msvcrt = None


def _port_open(port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            return sock.connect_ex(('127.0.0.1', port)) == 0
    except Exception:
        return False


def acquire_run_lock(timeout=5):
    """跨进程互斥：同一时间只允许一个跑步/晨跑流程。"""
    try:
        WORK.mkdir(parents=True, exist_ok=True)
        f = open(_RUN_LOCK_FILE, 'a+')
    except Exception:
        return None
    deadline = time.time() + timeout
    while True:
        try:
            if _msvcrt is not None:
                f.seek(0)
                _msvcrt.locking(f.fileno(), _msvcrt.LK_NBLCK, 1)
            return f
        except OSError:
            if time.time() >= deadline:
                try:
                    f.close()
                except Exception:
                    pass
                return None
            time.sleep(0.5)


def release_run_lock(handle):
    if handle is None:
        return
    try:
        if _msvcrt is not None:
            handle.seek(0)
            _msvcrt.locking(handle.fileno(), _msvcrt.LK_UNLCK, 1)
    except Exception:
        pass
    try:
        handle.close()
    except Exception:
        pass


def current_wechat_identity(timeout=60):
    """读取当前 PC 微信登录身份；统一委托 credentials.detect_current_credential。"""
    try:
        from . import credentials
        det = credentials.detect_current_credential(timeout=timeout)
        if det.get('ok'):
            return {'openid': det.get('openid', ''), 'userid': det.get('userid', ''),
                    'schoolId': det.get('schoolId', ''), 'raw': det.get('auth') or det}
        log('读取当前微信身份失败: %s' % det.get('retmsg'))
        return None
    except Exception as e:
        log('读取当前微信身份失败: %s' % e)
        return None


def stop_prereqs_ok():
    """startRun 前确认 stopRun 所需条件，并校验当前微信与配置账号一致。"""
    node = nodeutil.resolve_node()
    if not node:
        log('前置检查失败：未找到 Node.js >=22（可运行 sportrun bootstrap）')
        return False
    if not _port_open(62000):
        log('前置检查失败：WMPFDebugger CDP 端口 62000 未监听（请先启动调试器并打开 SportRun）')
        return False
    ident = current_wechat_identity()
    if not ident:
        log('前置检查失败：无法获取当前微信 openid（请确认微信已登录、SportRun 已打开）')
        return False
    if ident['openid'] != OPENID:
        log('前置检查失败：当前 PC 微信登录的是 %s...，而配置账号是 %s...；'
            'stopRun 会用当前微信的 code，继续可能把记录结束到其他账号。已中止。'
            % (ident['openid'][-6:], (OPENID or '')[-6:]))
        return False
    log('前置检查通过：Node/CDP/微信登录与配置账号一致（%s...）' % ident['openid'][-6:])
    return True


def _abort_active_run():
    """检测到 startRun 成功却未 stop 时，尽力自动结束，避免 000012 残留。"""
    global _ACTIVE_DETAIL
    detail_id = _ACTIVE_DETAIL
    if not detail_id:
        return
    _ACTIVE_DETAIL = None
    try:
        log('检测到未结束的跑步 detailId=%s，尝试自动结束...' % detail_id)
        r = stop_run(detail_id, int(time.time()), 0.0, [], 0, remarks='异常自动结束')
        log('自动结束返回: %s %s' % (r.get('retcode'), r.get('retmsg')))
    except Exception as e:
        log('自动结束失败: %s（请在手机/小程序中手动结束，或保持调试器在线后运行一键修复）' % e)


atexit.register(_abort_active_run)



# ---------------- 模拟数据 ----------------
def build_meters_array(duration_s, total_m, t0=None):
    """按 App 端逻辑生成每 30 秒一条的 metersArray。"""
    segs = max(1, int(round(duration_s / 30.0)))
    base_m = total_m / segs
    base_seq = duration_s / segs
    arr = []
    if t0 is None:
        t0 = datetime.now()
    for i in range(segs):
        m = base_m * random.uniform(0.94, 1.06)
        if i == segs - 1:
            m = max(0.0, total_m - sum(x['meters'] for x in arr))
        times = base_seq
        seq = int(round(base_seq))
        speed = m / times
        stamp = datetime.fromtimestamp(t0.timestamp() + (i + 1) * times)
        arr.append({
            'meters': round(m, 2),
            'seqNo': seq,
            'fencenum': 0,
            'times': round(times, 2),
            'shakeCount': random.randint(8, 16),   # App 每 5s 重置的步频计数
            'swingStrongCount': random.randint(1, 4),
            'speed': round(speed, 2),
            'dateTime': stamp.strftime('%Y/%m/%d %H:%M:%S'),
        })
    return arr, sum(x['meters'] for x in arr), sum(x['seqNo'] for x in arr), sum(x['times'] for x in arr)


def in_health_window(ts=None):
    ts = ts or time.time()
    dt = datetime.fromtimestamp(ts)
    return dt.weekday() <= 4 and (dt.hour * 60 + dt.minute) >= 8 * 60 + 30 and (dt.hour * 60 + dt.minute) < 21 * 60


def fmt_windows(ts):
    return '健康跑 周一至周五 08:30-21:00；晨跑 周二至周五 07:00-08:00（需现场刷卡，无法模拟）'


def _haversine(lng1, lat1, lng2, lat2):
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2 * r * math.asin(math.sqrt(h))


TEMPLATE_PATH = ROOT / 'config' / 'trajectory_template.json'


def load_trajectory_template():
    """读取真实历史轨迹模板（config/trajectory_template.json，点序 [longitude, latitude]）。"""
    try:
        data = json.loads(TEMPLATE_PATH.read_text(encoding='utf-8'))
        pts = [(float(x[0]), float(x[1])) for x in (data.get('points') or [])]
        return pts if len(pts) >= 2 else None
    except Exception:
        return None


def _fallback_points(line, start_lat, start_lng):
    pts = [(float(start_lng), float(start_lat))]
    for card in (line.get('lineArray') or []):
        try:
            pts.append((float(card.get('longitude')), float(card.get('latitude'))))
        except Exception:
            continue
    pts.append((float(start_lng), float(start_lat)))
    uniq = [pts[0]]
    for x in pts[1:]:
        if abs(x[0] - uniq[-1][0]) > 1e-9 or abs(x[1] - uniq[-1][1]) > 1e-9:
            uniq.append(x)
    if uniq[-1] != uniq[0]:
        uniq.append(uniq[0])
    if len(uniq) < 2:
        uniq.append((uniq[0][0] + 1e-5, uniq[0][1] + 1e-5))
    return uniq


def _sample_polyline(points, n):
    """按距离等分采样折线，返回 n+1 个点。"""
    if len(points) < 2:
        return list(points)
    segs = [_haversine(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1])
            for i in range(len(points) - 1)]
    total = sum(segs) or 1.0
    out = []
    for i in range(n + 1):
        target = total * i / n
        acc = 0.0
        lng, lat = points[0]
        for k, seg in enumerate(segs):
            if target <= acc + seg or k == len(segs) - 1:
                t = (target - acc) / seg if seg else 0.0
                t = max(0.0, min(1.0, t))
                lng = points[k][0] + (points[k + 1][0] - points[k][0]) * t
                lat = points[k][1] + (points[k + 1][1] - points[k][1]) * t
                break
            acc += seg
        out.append((lng, lat))
    return out


TRAJECTORY_JITTER_M = 1.0      # 每次跑步最大随机偏移（米），保持很小
TRAJECTORY_KEEP_RADIUS_M = 3.0  # 打卡点附近这个范围内的点视为“记录点”，固定不偏移


def jitter_trajectory(points, line, max_m=TRAJECTORY_JITTER_M,
                      keep_radius_m=TRAJECTORY_KEEP_RADIUS_M):
    """对模板轨迹的普通点加小幅随机偏移，打卡点附近的点保持固定。

    返回 (新点列表, 固定点数量)。偏移量很小（最大 max_m 米），模拟每次跑步的细微差异。
    """
    cps = []
    for card in (line.get('lineArray') or []):
        try:
            cps.append((float(card.get('longitude')), float(card.get('latitude'))))
        except Exception:
            continue
    points = [[float(p[0]), float(p[1])] for p in points]
    fixed = set()
    for i, (lng, lat) in enumerate(points):
        if any(_haversine(lng, lat, cp[0], cp[1]) <= keep_radius_m for cp in cps):
            fixed.add(i)
    # 每个打卡点：把最近的模板点对齐到打卡点精确坐标（保证轨迹穿过 4 个记录点）
    used = set()
    for cp in cps:
        best = None
        best_d = 1e18
        for i, p in enumerate(points):
            if i in used:
                continue
            d = _haversine(p[0], p[1], cp[0], cp[1])
            if d < best_d:
                best_d = d
                best = i
        if best is not None:
            points[best] = [cp[0], cp[1]]
            used.add(best)
            fixed.add(best)
    if not points:
        return points, 0
    lat0 = sum(p[1] for p in points) / len(points)
    m_per_deg_lat = 111320.0
    m_per_deg_lng = max(1.0, 111320.0 * math.cos(math.radians(lat0)))
    out = []
    for i, (lng, lat) in enumerate(points):
        if i in fixed:
            out.append((lng, lat))
            continue
        r = min(max_m, abs(random.gauss(0.0, max_m / 2.8)))
        theta = random.uniform(0.0, 2.0 * math.pi)
        out.append((lng + (r * math.cos(theta)) / m_per_deg_lng,
                    lat + (r * math.sin(theta)) / m_per_deg_lat))
    return out, len(fixed)


def build_runpoints(line, start_ts, duration_s, total_m, start_lat, start_lng, samples=30):
    """生成服务端轨迹文件内容（App 的 runpoints 文本格式）。

    优先使用 config/trajectory_template.json 里的**真实历史 GPS 轨迹**（同一跑道），
    没有模板时退化为"起点 + 打卡点 + 回起点"的闭环路线。
    每行：numid,longitude,latitude,flag,累计米数,本地时间（flag: 4起点/1途中/3终点）。
    """
    template = load_trajectory_template()
    if template:
        pts, fixed_n = jitter_trajectory(template, line)
        log('轨迹使用历史模板 + 轻微随机偏移: %d 个点（其中打卡点附近固定 %d 个）' % (len(pts), fixed_n))
    else:
        pts = _sample_polyline(_fallback_points(line, start_lat, start_lng), max(2, samples))
    segs = [_haversine(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1])
            for i in range(len(pts) - 1)]
    total_dist = sum(segs) or 1.0
    t0 = datetime.fromtimestamp(start_ts)
    rows = []
    acc = 0.0
    n = len(pts)
    for i, (lng, lat) in enumerate(pts):
        flag = 4 if i == 0 else (3 if i == n - 1 else 1)
        frac = acc / total_dist
        ts = t0 + timedelta(seconds=float(duration_s) * frac)
        local = '%d/%d/%d %02d:%02d:%02d' % (ts.year, ts.month, ts.day, ts.hour, ts.minute, ts.second)
        meters = round(float(total_m) * frac, 1)
        rows.append('%d,%.6f,%.6f,%d,%s,%s' % (i, lng, lat, flag, meters, local))
        if i < len(segs):
            acc += segs[i]
    return '\r\n'.join(rows)


def upload_trajectory(detail_id, runpoints_text):
    """把 runpoints 文本作为轨迹文件上传（App 走 /f/api/uploadFile，fileType=2）。"""
    _require_runtime_context()
    batch = int(time.time() * 1000)
    base = {'openid': OPENID, 'fileType': 2, 'imageType': 1, 'batchNo': batch}
    sign = md5(sort_key(base, DATAKEY))
    files = {'fileImg': ('%s.txt' % detail_id, runpoints_text.encode('utf-8'), 'text/plain')}
    data = {'openid': OPENID, 'fileType': 2, 'imageType': 1, 'schoolId': '',
            'batchNo': batch, 'sign': sign, 'detailId': str(detail_id), 'uploadImagetype': ''}
    last = {}
    for attempt in range(3):
        try:
            r = _request('POST', API + '/f/api/uploadFile', files=files, data=data,
                         headers={'User-Agent': UA}, timeout=30)
            try:
                last = r.json()
            except Exception:
                last = {'retcode': 'PARSE_ERR', 'raw': r.text[:300], 'http': r.status_code}
        except Exception as e:
            last = {'retcode': 'EXC', 'retmsg': str(e)}
        if last.get('retcode') == '000000' or attempt == 2:
            return last
        if _classify_hard_gate(last) is not None:
            return last
        time.sleep(1.5)
    return last


# ---------------- 主流程 ----------------
_HARD_GATE_CODES = ('000017', '000016', '000009')


def _classify_hard_gate(response):
    err = server_errors.classify_server_error(response)
    if err and err.code in _HARD_GATE_CODES:
        return err
    return None


def _mark_gate_response(response, gate):
    """记录统一分类；返回 ServerError 或 None。不修改设备配置、不自动重试。"""
    err = server_errors.classify_server_error(response)
    if not err:
        return None
    info = {
        'gate': gate,
        'gate_retcode': err.code,
        'retmsg': err.message,
        'classification': {'kind': err.kind, 'category': err.category,
                           'retryable': bool(err.retryable)},
        'raw_response': err.raw_response,
        'profile_unchanged': True,
    }
    LAST_RUN_RESULT.update(info)
    if err.code == '000017':
        LAST_RUN_RESULT['status'] = 'device_binding_rejected'
        log(server_errors.describe_error(err))
    elif err.code == '000016':
        LAST_RUN_RESULT['status'] = 'environment_rejected'
        log(server_errors.describe_error(err))
    elif err.code == '000009':
        LAST_RUN_RESULT['status'] = 'account_not_registered'
        log(server_errors.describe_error(err))
    return err


def _do_run_inner(campus='wenxiang', pace_s_per_km=360, target_km=1.52, dry=False, wait=False):
    global LAST_RUN_RESULT
    LAST_RUN_RESULT = {'status': 'preparing'}
    log('=== 开始 SportRun 健康跑模拟 ===')
    home = get_home()
    log('getHome: %s %s validCount=%s runScore=%s' % (
        home.get('retcode'), home.get('retmsg'), (home.get('userInfo') or {}).get('validCount'),
        home.get('runScore')))
    LAST_RUN_RESULT['get_home_retcode'] = home.get('retcode', '')
    home_err = _mark_gate_response(home, 'getHome')
    if home_err and home_err.code in ('000017', '000016', '000009'):
        log('预检失败（%s），中止，不进入 getRunLine/startRun。' % home_err.code)
        return False
    apply_count = home.get('applyCount', 20)

    line = get_run_line(campus, apply_count)
    log('getRunLine[%s]: %s %s lineId=%s start=(%s,%s) searchDiam=%s' % (
        campus, line.get('retcode'), line.get('retmsg'), line.get('lineId'),
        line.get('latitude'), line.get('longitude'), line.get('searchDiam')))
    if line.get('retcode') == '000012':
        log('getRunLine 提示存在未结束跑步 detailId=%s，先结束它...' % line.get('detailId'))
        rr = clear_unfinished_run(line.get('detailId'))
        rr_err = _classify_hard_gate(rr)
        if rr_err is not None:
            _mark_gate_response(rr, 'cleanupStopRun')
            LAST_RUN_RESULT['residual_cleanup_retcode'] = rr_err.code
            log('清理残留跑步时被拒绝（%s），中止且不重试' % rr_err.code)
            return False
        line = get_run_line(campus, apply_count)
        log('getRunLine(retry): %s %s' % (line.get('retcode'), line.get('retmsg')))
    if line.get('retcode') != '000000':
        line_err = _mark_gate_response(line, 'getRunLine')
        LAST_RUN_RESULT['get_run_line_retcode'] = line.get('retcode', '')
        LAST_RUN_RESULT['retmsg'] = line.get('retmsg', '')
        if not (line_err and line_err.code in ('000017', '000016', '000009')):
            LAST_RUN_RESULT['status'] = 'get_run_line_failed'
        log('!! 获取跑道失败，终止'); return False

    start_lat = float(line['latitude']); start_lng = float(line['longitude'])
    if dry:
        log('[dry-run] 将 startRun @ (%s,%s) lineId=%s areaNo=%s' % (
            start_lat, start_lng, line['lineId'], CAMPUS[campus]['areaNo']))
        log('[dry-run] 打卡点: %s' % [(x['deviceId'], x['latitude'], x['longitude']) for x in line.get('lineArray', [])])
        return True

    if not in_health_window():
        msg = '当前不在健康跑时间窗（%s）。' % fmt_windows(time.time())
        log(msg)
        if not wait:
            return False
        while not in_health_window():
            time.sleep(60)
        log('已进入健康跑时间窗，继续执行')

    if not stop_prereqs_ok():
        log('停止条件预检不满足，未启动 startRun（避免产生无法结束的残留记录）')
        LAST_RUN_RESULT = {'status': 'preflight_failed'}
        return False

    res = start_run(campus, line, start_lat, start_lng)
    log('startRun: %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') == '000012':
        did = res.get('detailId')
        log('存在未结束的跑步记录 detailId=%s，尝试强制结束...' % did)
        if did:
            try:
                rr = stop_run(did, int(time.time()), 0.0, [], 0)
                log('强制结束返回: %s %s' % (rr.get('retcode'), rr.get('retmsg')))
                if rr.get('retcode') != '000000':
                    LAST_RUN_RESULT = {'status': 'residual', 'detailId': did,
                                       'stop_retcode': rr.get('retcode')}
                    rr_err = _classify_hard_gate(rr)
                    if rr_err is not None:
                        _mark_gate_response(rr, 'cleanupStopRun')
                        LAST_RUN_RESULT['residual_cleanup_retcode'] = rr_err.code
                        log('强制结束被设备/环境拒绝（%s），中止且不重试' % rr_err.code)
                    return False
            except Exception as e:
                log('强制结束异常: %s' % e)
            res = start_run(campus, line, start_lat, start_lng)
            log('startRun(retry): %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') == '000010':
        log('服务器时间窗拒绝，终止')
        LAST_RUN_RESULT = {'status': 'window_rejected', 'start_retcode': '000010',
                           'retmsg': res.get('retmsg', '')}
        return False
    if res.get('retcode') != '000000':
        log('startRun 失败，响应: %s' % json.dumps(res, ensure_ascii=False)[:800])
        LAST_RUN_RESULT = {'status': 'start_failed', 'start_retcode': res.get('retcode'),
                           'retmsg': res.get('retmsg', '')}
        _mark_gate_response(res, 'startRun')
        return False

    global _ACTIVE_DETAIL
    detail_id = res['detailId']
    _ACTIVE_DETAIL = detail_id
    LAST_RUN_RESULT = {'status': 'started', 'detailId': detail_id,
                       'start_retcode': res.get('retcode')}
    start_ts = time.time()
    min_time = res.get('minTime')
    max_time = res.get('maxTime')
    mileage_target = float(res.get('mileageTarget') or 1.5)
    target_km = max(float(target_km), mileage_target)
    duration = plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target)
    log('detailId=%s minTime=%s maxTime=%s mileageTarget=%s 计划时长=%.0fs' % (
        detail_id, res.get('minTime'), res.get('maxTime'), res.get('mileageTarget'), duration))

    cards = [c for c in (res.get('lineArray') or []) if str(c.get('deviceType')) != '3']
    log('打卡点 %d 个: %s' % (len(cards), [c.get('deviceId') for c in cards]))

    # 在模拟时长内依次"跑到"各打卡点并调用 runPunchCard
    plan = []
    n = max(1, len(cards))
    for i, c in enumerate(cards):
        at = duration * (i + 1) / (n + 1.0)
        plan.append((at, c))
    punched = set()
    punch_fail = []
    punch_rejected = None
    t_run0 = time.time()
    for at, c in plan:
        wait_s = at - (time.time() - t_run0)
        if wait_s > 0:
            time.sleep(min(wait_s, 60))
            while time.time() - t_run0 < at:
                time.sleep(min(5, max(0.2, at - (time.time() - t_run0))))
        r = punch_card(detail_id, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
        log('runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
        if r.get('retcode') != '000000':
            _err = server_errors.classify_server_error(r)
            if _err and _err.code in ('000017', '000016', '000009'):
                punch_rejected = _err
                LAST_RUN_RESULT.update({
                    'status': 'device_binding_rejected' if _err.code == '000017' else 'environment_rejected',
                    'gate': 'runPunchCard', 'punch_retcode': _err.code,
                    'gate_retcode': _err.code, 'retmsg': _err.message,
                    'classification': {'kind': _err.kind, 'category': _err.category,
                                       'retryable': False},
                    'raw_response': _err.raw_response, 'profile_unchanged': True,
                })
                log('runPunchCard 设备/环境/身份被拒（%s），中止剩余打卡' % _err.code)
                break
            else:
                time.sleep(2)
                r = punch_card(detail_id, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
                log('runPunchCard[%s] retry -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
                retry_err = _classify_hard_gate(r)
                if retry_err is not None:
                    punch_rejected = retry_err
                    LAST_RUN_RESULT.update({
                        'status': 'device_binding_rejected' if retry_err.code == '000017' else 'environment_rejected',
                        'gate': 'runPunchCardRetry', 'punch_retcode': retry_err.code,
                        'gate_retcode': retry_err.code, 'retmsg': retry_err.message,
                        'classification': {'kind': retry_err.kind, 'category': retry_err.category,
                                           'retryable': False},
                        'raw_response': retry_err.raw_response, 'profile_unchanged': True,
                    })
                    log('runPunchCard 重试被设备/环境拒绝（%s），中止剩余打卡' % retry_err.code)
                    break
        if r.get('retcode') == '000000':
            punched.add(str(c.get('deviceId')))
        else:
            punch_fail.append(str(c.get('deviceId')))

    # 补足剩余时间
    remain = duration - (time.time() - t_run0)
    if remain > 0:
        time.sleep(remain)

    ma, total_m, seq_sum, times_sum = build_meters_array(duration, target_km * 1000.0, datetime.fromtimestamp(start_ts))
    mileage = round(total_m / 1000.0, 2)
    log('模拟轨迹: 总距离 %.1fm 里程=%.2fkm 时长=%.0fs 平均配速 %.2f min/km seqNo=%d' % (
        total_m, mileage, times_sum, (times_sum / 60.0) / (total_m / 1000.0), seq_sum))
    end_ts = int(start_ts + times_sum)
    res2 = stop_run(detail_id, end_ts, mileage, ma, seq_sum)
    LAST_RUN_RESULT.update({'status': 'stopped' if res2.get('retcode') == '000000' else 'stop_failed',
                            'stop_retcode': res2.get('retcode'), 'detailId': detail_id,
                            'mileage': mileage})
    stop_err = None
    if res2.get('retcode') != '000000':
        stop_err = _mark_gate_response(res2, 'stopRun')
    if res2.get('retcode') == '000000':
        _ACTIVE_DETAIL = None
    if punch_rejected is not None:
        LAST_RUN_RESULT.update({
            'status': 'device_binding_rejected' if punch_rejected.code == '000017' else 'environment_rejected',
            'gate': 'runPunchCard', 'punch_retcode': punch_rejected.code,
            'gate_retcode': punch_rejected.code, 'retmsg': punch_rejected.message,
            'classification': {'kind': punch_rejected.kind, 'category': punch_rejected.category,
                               'retryable': False},
            'raw_response': punch_rejected.raw_response, 'profile_unchanged': True,
        })
        _ACTIVE_DETAIL = None
        log('打卡阶段设备被拒，不继续验证/不标记完成')
        return False
    if stop_err is not None and stop_err.code in ('000017', '000016', '000009'):
        _ACTIVE_DETAIL = None
        log('stopRun 阶段设备/环境被拒，不继续验证/不标记完成')
        return False
    log('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))
    log('stopRun 响应: %s' % json.dumps(res2, ensure_ascii=False)[:1000])
    trajectory = {}
    upload_err = None
    if res2.get('retcode') == '000000':
        try:
            rp = build_runpoints(line, start_ts, times_sum, total_m, start_lat, start_lng)
            trajectory = upload_trajectory(detail_id, rp)
            log('轨迹上传: %s %s' % (trajectory.get('retcode'), trajectory.get('retmsg')))
            upload_err = _classify_hard_gate(trajectory)
            if upload_err is not None:
                _mark_gate_response(trajectory, 'uploadFile')
                LAST_RUN_RESULT['upload_retcode'] = upload_err.code
                log('轨迹上传被设备/环境拒绝（%s），不标记本地完成' % upload_err.code)
        except Exception as e:
            log('轨迹上传异常: %s' % e)

    # 校验结果
    home2 = get_home()
    log('getHome(after): %s %s runScore=%s' % (home2.get('retcode'), home2.get('retmsg'), home2.get('runScore')))
    post_home_err = _mark_gate_response(home2, 'getHomeAfter')
    if post_home_err is not None and post_home_err.code in _HARD_GATE_CODES:
        LAST_RUN_RESULT['post_home_retcode'] = post_home_err.code
        log('跑后 getHome 返回设备/环境/身份拒绝（%s），不标记本地完成' % post_home_err.code)
    try:
        personal = get_personal()
        log('getPersonaldata(after): %s' % json.dumps(personal, ensure_ascii=False)[:500])
    except Exception as e:
        log('getPersonaldata 失败: %s' % e)
    ok = res2.get('retcode') == '000000' and upload_err is None and not (
        post_home_err is not None and post_home_err.code in _HARD_GATE_CODES)
    artifact = {'date': date.today().isoformat(), 'time': datetime.now().isoformat(),
                'campus': campus, 'detailId': detail_id, 'start_ts': start_ts,
                'openid': OPENID, 'userid': USERID,
                'duration': duration, 'mileage': mileage, 'stop_resp': res2,
                'trajectory_resp': trajectory, 'punch_fail': punch_fail,
                'run_resp': {k: res.get(k) for k in ('retcode', 'retmsg', 'detailId', 'minTime', 'maxTime', 'mileageTarget', 'polygonStatus') if k in res}}
    try:
        art_path = WORK / ('sportrun_run_%s_%s_%s.json' % (
            date.today().isoformat(), (OPENID or 'unknown')[-6:], str(detail_id)[-6:]))
        art_path.write_text(json.dumps(artifact, ensure_ascii=False, indent=1), encoding='utf-8')
        try:
            from . import db
            db.add_artifact(art_path, detail_id, OPENID, 'direct')
        except Exception:
            pass
    except Exception:
        pass
    if ok:
        mark_done('health', {'detailId': detail_id, 'mileage': mileage, 'ts': time.time()})
    log('=== 完成 ===' if ok else '=== 失败 ===')
    try:
        opsec.audit_event('run_health' if ok else 'run_health_failed', {'campus': campus, 'ok': ok, 'detailId': detail_id, 'mileage': mileage, 'duration': round(time.time() - t_run0)})
    except Exception:
        pass
    return ok


def _record_run_feedback(task='health'):
    """只把真实 business retcode 写入 server_feedback；传输/本地异常不伪造服务端反馈。"""
    candidates = [
        ('getHome', LAST_RUN_RESULT.get('get_home_retcode')),
        ('getHomeAfter', LAST_RUN_RESULT.get('post_home_retcode')),
        ('getRunLine', LAST_RUN_RESULT.get('get_run_line_retcode')),
        ('startRun', LAST_RUN_RESULT.get('start_retcode')),
        ('punchCard', LAST_RUN_RESULT.get('punch_retcode')),
        ('uploadFile', LAST_RUN_RESULT.get('upload_retcode')),
        ('cleanupStopRun', LAST_RUN_RESULT.get('residual_cleanup_retcode')),
        ('stopRun', LAST_RUN_RESULT.get('stop_retcode')),
    ]
    chosen = None
    for gate, code in candidates:
        if not code:
            continue
        err = server_errors.classify_server_error({'retcode': str(code),
                                                   'retmsg': LAST_RUN_RESULT.get('retmsg', '')})
        if err and err.kind == 'business':
            chosen = (gate, err)
            break
    if not chosen:
        return
    gate, err = chosen
    try:
        from . import db
        raw = dict(LAST_RUN_RESULT)
        raw['feedback_gate'] = gate
        raw['classification'] = {'kind': err.kind, 'category': err.category,
                                 'retryable': bool(err.retryable)}
        raw['request_device'] = {'brand': BRAND, 'model': MODEL}
        raw['profile_unchanged'] = True
        db.record_server_feedback(OPENID, task, err.code, err.message,
                                  LAST_RUN_RESULT.get('detailId', ''),
                                  attempt_ts=time.time(), raw=raw)
    except Exception:
        pass



def do_run(campus='wenxiang', pace_s_per_km=360, target_km=1.52, dry=False, wait=False):
    global LAST_RUN_RESULT
    LAST_RUN_RESULT = {'status': 'preparing'}
    try:
        reload_config(require_identity=True)
    except Exception as e:
        LAST_RUN_RESULT = {'status': 'config_invalid', 'retmsg': str(e),
                           'classification': {'kind': 'config', 'category': 'invalid_runtime_context'},
                           'profile_unchanged': True}
        log('运行前配置校验失败，未发起任何请求: %s' % e)
        return False
    LAST_RUN_RESULT = {'status': 'waiting_lock'}
    lock = acquire_run_lock()
    if lock is None:
        log('已有另一个跑步/晨跑流程正在运行，跳过本次（避免并发踩踏）')
        return False
    try:
        return _do_run_inner(campus, pace_s_per_km, target_km, dry, wait)
    except BaseException:
        LAST_RUN_RESULT.update({'status': 'exception'})
        _abort_active_run()
        raise
    finally:
        _record_run_feedback()
        _abort_active_run()
        release_run_lock(lock)


def cmd_check(campus, mask=False):
    print('=' * 60)
    if mask:
        print('SportRun 账号:', privacy.mask_text(OPENID), privacy.mask_text(USERID))
    else:
        print('SportRun 账号:', OPENID, USERID)
    try:
        _require_runtime_context()
    except Exception as e:
        print('运行上下文无效，未发起请求: %s' % e)
        return False
    h = get_home()
    err = server_errors.classify_server_error(h)
    try:
        opsec.audit_event('check', {'campus': campus, 'runScore': h.get('runScore'), 'retcode': h.get('retcode'),
                                   'classification': err.category if err else 'ok'})
    except Exception:
        pass
    print('getHome:', h.get('retcode'), h.get('retmsg'))
    if err and err.code == '000017':
        print(server_errors.describe_error(err))
        print('提示: 检查该账号真实常用设备与 config/sportrun.json 的 brand/model/ua；不会自动切换设备档案。')
        try:
            from . import db
            db.record_server_feedback(OPENID, 'check', err.code, err.message,
                                      raw={'classification': {'kind': err.kind,
                                                              'category': err.category,
                                                              'retryable': bool(err.retryable)},
                                           'raw_response': err.raw_response,
                                           'profile_unchanged': True})
        except Exception:
            pass
        return False
    for k in ['realName', 'studentNo', 'schoolId', 'runTarget', 'morningRunTarget', 'runScore',
              'sportScore', 'applyCount', 'dayStartRunStatus', 'runType', 'checkType']:
        if k in h:
            print('  %s = %s' % (k, h[k]))
    print('学期目标 / 规则:')
    print('  ', (h.get('schoolTarget') or '').replace('\n', ' | ')[:400])
    ts = get_time_status()
    print('getTimeStatus:', ts.get('retcode'), ts.get('retmsg1'), 'timeStatus=', ts.get('timeStatus'))
    print('  timeList:', json.dumps(ts.get('timeList'), ensure_ascii=False))
    print('  swipeStatus:', ts.get('swipeStatus'), 'timeStartRunStatus1:', ts.get('timeStartRunStatus1'),
          'timeStartRunStatus5:', ts.get('timeStartRunStatus5'))
    print('  当前是否在健康跑时间窗:', in_health_window())
    p = get_personal()
    print('getPersonaldata:', json.dumps(p, ensure_ascii=False)[:300])
    line = get_run_line(campus)
    print('getRunLine[%s]: %s %s' % (campus, line.get('retcode'), line.get('retmsg')))
    if line.get('retcode') == '000000':
        print('  lineId=%s start=(%s,%s) 打卡点=%s' % (
            line.get('lineId'), line.get('latitude'), line.get('longitude'),
            [(c.get('deviceId'), c.get('latitude'), c.get('longitude')) for c in line.get('lineArray', [])]))
    print('=' * 60)
    return (h.get('retcode') in ('000000', '000012')
            and ts.get('retcode') == '000000')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun run')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--run', action='store_true')
    ap.add_argument('--auto', action='store_true')
    ap.add_argument('--campus', default='shangchuan', choices=list(CAMPUS.keys()))
    ap.add_argument('--pace', default='6:00', help='min/km, 例如 6:00')
    ap.add_argument('--km', type=float, default=1.52)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--mask', action='store_true', help='打码显示 run --check 的账号 openid/userid（默认完整）')
    args = ap.parse_args(argv)
    try:
        mm, ss = args.pace.split(':')
        pace_s = int(mm) * 60 + int(ss)
        if not (180 <= pace_s <= 480) or int(ss) >= 60:
            raise ValueError
    except Exception:
        print('配速格式错误，应为 3:00-8:00 之间的 MM:SS')
        return 2
    if not (1.5 <= args.km <= 10):
        print('里程超出范围 1.5-10 km')
        return 2
    if args.check or not (args.run or args.auto):
        return 0 if cmd_check(args.campus, mask=args.mask) else 1
    if args.run:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=False) else 1
    if args.auto:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=True) else 1
    return 0


if __name__ == '__main__':
    sys.exit(main())