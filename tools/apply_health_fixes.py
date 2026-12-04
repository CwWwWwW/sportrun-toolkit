from pathlib import Path

# ---------------- runner.py ----------------
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

s = s.replace('import argparse, hashlib, json, random, sys, time',
              'import argparse, hashlib, json, random, subprocess, sys, time')

helper = '''def get_wxlogin_code(timeout=60):
    """通过 WMPFDebugger CDP 获取一次性 wx.login code。

    服务端 /f/api/stopRun 的 openid 参数实际是 wx.login 的 code；
    真实 openid 会被拒绝（999999 该用户不存在）。
    """
    script = Path(__file__).resolve().parents[2] / 'tools' / 'cdp_wxlogin.js'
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


def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target):
    """计算服务端允许的跑步时长（秒）。

    注意：startRun 返回的 minTime/maxTime 单位是**分钟**。
    同时满足：3-8 分钟/km 配速、服务端 min/max 窗口。
    """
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


def clear_unfinished_run(detail_id, code=None):
    """结束遗留的未结束跑步（getRunLine/startRun 返回 000012 时使用）。"""
    if not code:
        code = get_wxlogin_code()
    if not code:
        return {'retcode': 'NO_CODE', 'retmsg': '缺少 wx.login code，无法结束遗留跑步'}
    log('尝试结束遗留跑步 detailId=%s ...' % detail_id)
    return stop_run(detail_id, int(time.time()), 0.0, [], 0,
                    remarks='结束上次跑步记录', stop_code=code)


'''
anchor = 'def start_run(campus, line, lat, lng, run_type=1):'
assert anchor in s
s = s.replace(anchor, helper + anchor, 1)

s = s.replace("""              'runEvidence': '', 'runSimilarity': ''})""",
              """              'runEvidence': '', 'runSimilarity': 0})""")

old_stop = """def stop_run(detail_id, end_time, mileage, meters_array, seq_no, run_type=1, swipe_status=0):
    base = {'openid': OPENID, 'detailId': str(detail_id), 'longitude': '', 'latitude': '',
            'endTime': str(end_time), 'mileage': str(mileage), 'runType': str(run_type)}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d.update({
        'brand': 'Xiaomi', 'model': 'M2012K11AC', 'extentStatus': 1,
        'checkType': 0, 'checkUpload': 2, 'continueCount': 0, 'positionCount': 0,
        'seqNo': int(seq_no), 'fenceSum': 0, 'remarks': '999999',
        'suspendTime': 0, 'suspendCount': 0, 'swipeStatus': int(swipe_status),
        'metersArray': json.dumps(meters_array, ensure_ascii=False),
        'shakeSum': int(random.randint(6, 16)),  # App 存的是最近 5s 的步数，而非全程总和
    })
    return post('/f/api/stopRun', d)"""
new_stop = """def stop_run(detail_id, end_time, mileage, meters_array, seq_no, run_type=1, swipe_status=0,
             remarks='999999', stop_code=None):
    \"\"\"结束跑步。openid 必须是 wx.login code（服务端用它换 openid），未传则自动获取。\"\"\"
    code = stop_code
    if not code:
        code = get_wxlogin_code()
    if not code:
        return {'retcode': 'NO_CODE', 'retmsg': '缺少 wx.login code（WMPFDebugger 未运行或小程序未打开）'}
    base = {'openid': code, 'detailId': str(detail_id), 'longitude': '', 'latitude': '',
            'endTime': str(end_time), 'mileage': str(mileage), 'runType': str(run_type)}
    d = dict(base)
    d['sign'] = md5(sort_key(base, DATAKEY))
    d.update({
        'brand': 'Xiaomi', 'model': 'M2012K11AC', 'extentStatus': 1,
        'checkType': 0, 'checkUpload': 2, 'continueCount': 0, 'positionCount': 0,
        'seqNo': int(seq_no), 'fenceSum': 0, 'remarks': remarks,
        'suspendTime': 0, 'suspendCount': 0, 'swipeStatus': int(swipe_status),
        'metersArray': json.dumps(meters_array, ensure_ascii=False),
        'shakeSum': int(random.randint(6, 16)),
    })
    return post('/f/api/stopRun', d)"""
assert old_stop in s
s = s.replace(old_stop, new_stop)

# do_run: clear 000012 from getRunLine + duration minutes
old_line_check = """    if line.get('retcode') != '000000':
        log('!! 获取跑道失败，终止'); return False
"""
new_line_check = """    if line.get('retcode') == '000012':
        log('getRunLine 提示存在未结束跑步 detailId=%s，先结束它...' % line.get('detailId'))
        clear_unfinished_run(line.get('detailId'))
        line = get_run_line(campus, apply_count)
        log('getRunLine(retry): %s %s' % (line.get('retcode'), line.get('retmsg')))
    if line.get('retcode') != '000000':
        log('!! 获取跑道失败，终止'); return False
"""
assert old_line_check in s
s = s.replace(old_line_check, new_line_check)

old_dur = """    min_time = float(res.get('minTime') or 0)
    max_time = float(res.get('maxTime') or 0)
    mileage_target = float(res.get('mileageTarget') or 1.5)
    duration = max(pace_s_per_km * target_km, min_time + 5 if min_time else 0)
    if max_time:
        duration = min(duration, max_time - 5)
    duration = max(duration, mileage_target * 180.0 + 5)  # 不慢于 3min/km"""
new_dur = """    min_time = res.get('minTime')
    max_time = res.get('maxTime')
    mileage_target = float(res.get('mileageTarget') or 1.5)
    duration = plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target)"""
assert old_dur in s
s = s.replace(old_dur, new_dur)

# retry startRun after clearing 000012 uses stop_run (auto code); keep, but log
p.write_text(s, encoding='utf-8')
print('runner patched')

# ---------------- morning.py ----------------
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
old = """    line = get_line_info()
    log_line(line)
    if line.get('retcode') != '000000':
        return 1, 'getRunLine failed: %s' % line.get('retmsg')
"""
new = """    line = get_line_info()
    log_line(line)
    if line.get('retcode') == '000012':
        A.log('存在未结束跑步 detailId=%s，先结束它...' % line.get('detailId'))
        A.clear_unfinished_run(line.get('detailId'))
        line = get_line_info()
        log_line(line)
    if line.get('retcode') != '000000':
        return 1, 'getRunLine failed: %s' % line.get('retmsg')
"""
assert old in s
s = s.replace(old, new)
old2 = """    duration = max(380.0, min(700.0, pace_s_per_km * target_km))"""
new2 = """    duration = A.plan_duration(pace_s_per_km, target_km, res.get('minTime'), res.get('maxTime'),
                               res.get('mileageTarget'))"""
assert old2 in s
s = s.replace(old2, new2)
p.write_text(s, encoding='utf-8')
print('morning patched')

# ---------------- api.py ----------------
p = Path('src/sportrun/api.py')
s = p.read_text(encoding='utf-8')
if "'runSimilarity': ''" in s:
    s = s.replace("'runEvidence': '', 'runSimilarity': ''", "'runEvidence': '', 'runSimilarity': 0")
p.write_text(s, encoding='utf-8')
print('api patched')
