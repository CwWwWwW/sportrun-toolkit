from pathlib import Path

p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

# imports + nodeutil
s = s.replace("import argparse, hashlib, json, math, random, subprocess, sys, time",
              "import argparse, atexit, hashlib, json, math, os, random, socket, subprocess, sys, time")
s = s.replace("from . import privacy\nfrom . import opsec", "from . import privacy\nfrom . import opsec\nfrom . import nodeutil")

# reload config support (after STATE definitions)
old = """LOG = WORK / 'sportrun_auto.log'
STATE = WORK / 'sportrun_state.json'


def load_state():
    try:
        return json.loads(STATE.read_text(encoding='utf-8'))
    except Exception:
        return {}


def save_state(obj):
    try:
        STATE.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding='utf-8')
    except Exception:
        pass
"""
new = """LOG = WORK / 'sportrun_auto.log'
STATE = WORK / 'sportrun_state.json'


def reload_config():
    \"\"\"长驻进程（GUI）切换账号/设备后重新加载配置快照。\"\"\"
    global _CFG, API, DATAKEY, OPENID, USERID, SCHOOL_ID, UA, PROXIES, HEADERS
    try:
        _CFG = json.loads(_CFG_PATH.read_text(encoding='utf-8'))
    except Exception:
        _CFG = {}
    API = _CFG.get('api', 'https://go.sportoa.com')
    DATAKEY = _CFG.get('datakey', '')
    OPENID = _CFG.get('openid', '')
    USERID = _CFG.get('userid', '')
    SCHOOL_ID = _CFG.get('schoolId', 'SH001005')
    UA = _CFG.get('ua') or UA
    HEADERS = {'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': UA}
    try:
        for _k, _v in (_CFG.get('campus') or {}).items():
            if _k in CAMPUS:
                CAMPUS[_k]['areaNo'] = _v.get('areaNo', CAMPUS[_k]['areaNo'])
                CAMPUS[_k]['probe'] = (float(_v.get('latitude', CAMPUS[_k]['probe'][0])),
                                       float(_v.get('longitude', CAMPUS[_k]['probe'][1])))
    except Exception:
        pass
    return _CFG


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
"""
assert old in s
s = s.replace(old, new)

# log rotation guarded
old = """def log(msg):
    line = privacy.mask_text('%s %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg))
    privacy.rotate_log(LOG)
    print(line, flush=True)
"""
new = """def log(msg):
    line = privacy.mask_text('%s %s' % (datetime.now().strftime('%Y-%m-%d %H:%M:%S'), msg))
    try:
        privacy.rotate_log(LOG)
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        pass
"""
assert old in s
s = s.replace(old, new)

# get_personal/get_time_status safe
old = """def get_personal():
    r = _request('POST', API + '/f/api/getPersonaldata?openid=%s&userid=%s' % (OPENID, USERID),
                       headers={'User-Agent': UA}, timeout=30)
    return r.json()


def get_time_status():
    ts = int(time.time())
    url = '/f/api/getTimeStatus?mobileTime=%d&userid=%s&openid=%s&schoolId=%s&runType=1' % (
        ts, USERID, OPENID, SCHOOL_ID)
    r = _request('POST', API + url, headers={'User-Agent': UA}, timeout=30)
    return r.json()
"""
new = """def _safe_json_request(path):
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
    url = '/f/api/getTimeStatus?mobileTime=%d&userid=%s&openid=%s&schoolId=%s&runType=1' % (
        ts, USERID, OPENID, SCHOOL_ID)
    return _safe_json_request(url)
"""
assert old in s
s = s.replace(old, new)

# plan_duration: explicit minutes + window intersection
old = """def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target):
    \"\"\"计算服务端允许的跑步时长（秒）。

    注意：startRun 返回的 minTime/maxTime 单位是 **分钟**。
    同时满足：3-8 分钟/km 配速、服务端 min/max 窗口。
    \"\"\"
    def to_seconds(v):
        try:
            v = float(v)
        except Exception:
            return 0.0
        if not v:
            return 0.0
        return v * 60.0 if v <= 30 else v

    lo = to_seconds(min_time)
    hi = to_seconds(max_time)
    duration = float(pace_s_per_km) * float(target_km)
    if lo:
        duration = max(duration, lo + 5)
    if hi:
        duration = min(duration, hi - 5)
    if mileage_target:
        duration = max(duration, float(mileage_target) * 180.0 + 5)   # 不慢于 3min/km
        duration = min(duration, float(mileage_target) * 480.0 - 5)   # 不慢于 8min/km 上限
    return max(60.0, duration)
"""
new = """def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target=None):
    \"\"\"计算服务端允许的跑步时长（秒）。

    服务端 startRun 的 minTime/maxTime 单位固定为 **分钟**（服务端契约）。
    同时满足：3-8 分钟/km 配速窗口与服务端 min/max 窗口；冲突时取交集并给出可执行时长。
    \"\"\"
    def minutes_to_sec(v):
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None
        return v * 60.0 if v > 0 else None

    lo = minutes_to_sec(min_time)
    hi = minutes_to_sec(max_time)
    pace_lo = float(target_km) * 180.0
    pace_hi = float(target_km) * 480.0
    lower = max([x for x in (lo, pace_lo) if x is not None] or [60.0])
    upper = min([x for x in (hi, pace_hi) if x is not None] or [10 ** 6])
    if lo is not None and hi is not None and lo > hi:
        raise ValueError('服务端 minTime > maxTime: %s > %s' % (min_time, max_time))
    duration = float(pace_s_per_km) * float(target_km)
    duration = max(duration, lower + 5)
    duration = min(duration, upper - 5)
    if duration < lower:  # 窗口太窄，取可用中值
        duration = (lower + upper) / 2.0
    return max(60.0, duration)
"""
assert old in s
s = s.replace(old, new)

# get_wxlogin_code: resolve node + encoding + parse error
old = """    script = ROOT / 'tools' / 'cdp_wxlogin.js'
    try:
        proc = subprocess.run(['node', str(script)], capture_output=True, text=True, timeout=timeout)
    except Exception as e:
        log('获取 wx.login code 异常: %s' % e)
        return None
    output = (proc.stdout or '') + (proc.stderr or '')
    for line in output.splitlines():
        line = line.strip()
        if line.startswith('{') and '"code"' in line:
            try:
                code = json.loads(line).get('code')
                if code:
                    return code
            except Exception:
                pass
    log('获取 wx.login code 失败（WMPFDebugger 未运行/小程序未打开）: %s' % output[-300:])
    return None
"""
new = """    script = ROOT / 'tools' / 'cdp_wxlogin.js'
    node = nodeutil.resolve_node()
    if not node:
        log('未找到 Node.js >=22（可用 sportrun bootstrap 下载便携版）')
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
"""
assert old in s
s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('runner part1 patched')
