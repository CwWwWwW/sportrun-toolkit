from pathlib import Path

p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')

# ---- lock, preflight, active-run cleanup after stop_run ----
anchor = "\n\n# ---------------- 模拟数据 ----------------"
insert = '''

# ---------------- 运行互斥 / 前置检查 / 异常清理 ----------------
_ACTIVE_DETAIL = None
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


def stop_prereqs_ok():
    """startRun 前确认 stopRun 所需条件（Node/CDP/wx.login）可用，避免残留跑。"""
    node = nodeutil.resolve_node()
    if not node:
        log('前置检查失败：未找到 Node.js >=22（可运行 sportrun bootstrap）')
        return False
    if not _port_open(62000):
        log('前置检查失败：WMPFDebugger CDP 端口 62000 未监听（请先启动调试器并打开 SportRun）')
        return False
    code = get_wxlogin_code(timeout=25)
    if not code:
        log('前置检查失败：无法获取 wx.login code（请确认小程序已打开、调试器在线）')
        return False
    log('前置检查通过：Node/CDP/wx.login 均可用')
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

'''
idx = s.index(anchor)
s = s[:idx] + insert + s[idx:]

# upload_trajectory with retry + proxy-aware request
i = s.index('def upload_trajectory(')
j = s.index('# ---------------- 主流程 ----------------', i)
new = '''def upload_trajectory(detail_id, runpoints_text):
    """把 runpoints 文本作为轨迹文件上传（App 走 /f/api/uploadFile，fileType=2）。"""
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
        time.sleep(1.5)
    return last


'''
s = s[:i] + new + s[j:]

# build_meters_array clamp last segment
s = s.replace("        if i == segs - 1:\n            m = total_m - sum(x['meters'] for x in arr)",
              "        if i == segs - 1:\n            m = max(0.0, total_m - sum(x['meters'] for x in arr))")

# do_run split + wrapper
s = s.replace("def do_run(campus='wenxiang', pace_s_per_km=360, target_km=1.52, dry=False, wait=False):",
              "def _do_run_inner(campus='wenxiang', pace_s_per_km=360, target_km=1.52, dry=False, wait=False):")
# insert preflight before start_run
old = """    res = start_run(campus, line, start_lat, start_lng)
    log('startRun: %s %s' % (res.get('retcode'), res.get('retmsg')))"""
new = """    if not stop_prereqs_ok():
        log('停止条件预检不满足，未启动 startRun（避免产生无法结束的残留记录）')
        return False

    res = start_run(campus, line, start_lat, start_lng)
    log('startRun: %s %s' % (res.get('retcode'), res.get('retmsg')))"""
assert old in s
s = s.replace(old, new)
# active detail set
old = """    detail_id = res['detailId']
    start_ts = time.time()"""
new = """    global _ACTIVE_DETAIL
    detail_id = res['detailId']
    _ACTIVE_DETAIL = detail_id
    start_ts = time.time()"""
assert old in s
s = s.replace(old, new, 1)
# target km use server mileage target
old = """    mileage_target = float(res.get('mileageTarget') or 1.5)
    duration = plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target)"""
new = """    mileage_target = float(res.get('mileageTarget') or 1.5)
    target_km = max(float(target_km), mileage_target)
    duration = plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target)"""
assert old in s
s = s.replace(old, new)
# punch tracking
old = """    punched = set()
    t_run0 = time.time()"""
new = """    punched = set()
    punch_fail = []
    t_run0 = time.time()"""
assert old in s
s = s.replace(old, new)
old = """        r = punch_card(detail_id, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
        log('runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
        if r.get('retcode') == '000000':
            punched.add(str(c.get('deviceId')))"""
new = """        r = punch_card(detail_id, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
        log('runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
        if r.get('retcode') != '000000':
            time.sleep(2)
            r = punch_card(detail_id, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
            log('runPunchCard[%s] retry -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
        if r.get('retcode') == '000000':
            punched.add(str(c.get('deviceId')))
        else:
            punch_fail.append(str(c.get('deviceId')))"""
assert old in s
s = s.replace(old, new)
# clear active after stop
old = """    res2 = stop_run(detail_id, end_ts, mileage, ma, seq_sum)
    log('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))"""
new = """    res2 = stop_run(detail_id, end_ts, mileage, ma, seq_sum)
    if res2.get('retcode') == '000000':
        _ACTIVE_DETAIL = None
    log('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))"""
assert old in s
s = s.replace(old, new)
# artifact punch_fail
old = """                'duration': duration, 'mileage': mileage, 'stop_resp': res2,
                'trajectory_resp': trajectory,"""
new = """                'duration': duration, 'mileage': mileage, 'stop_resp': res2,
                'trajectory_resp': trajectory, 'punch_fail': punch_fail,"""
assert old in s
s = s.replace(old, new)
# wrapper before cmd_check
old = """def cmd_check(campus):"""
new = """def do_run(campus='wenxiang', pace_s_per_km=360, target_km=1.52, dry=False, wait=False):
    lock = acquire_run_lock()
    if lock is None:
        log('已有另一个跑步/晨跑流程正在运行，跳过本次（避免并发踩踏）')
        return False
    try:
        return _do_run_inner(campus, pace_s_per_km, target_km, dry, wait)
    except BaseException:
        _abort_active_run()
        raise
    finally:
        _abort_active_run()
        release_run_lock(lock)


def cmd_check(campus):"""
assert old in s
s = s.replace(old, new, 1)

# main: pace/km validation and dry-run decoupling
old = """    args = ap.parse_args(argv)
    try:
        mm, ss = args.pace.split(':')
        pace_s = int(mm) * 60 + int(ss)
    except Exception:
        pace_s = 360
    if args.check or not (args.run or args.auto):
        cmd_check(args.campus)
        return 0
    if args.run:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=False) else 1
    if args.auto:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=True) else 1
    return 0"""
new = """    args = ap.parse_args(argv)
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
        return 0 if cmd_check(args.campus) else 1
    if args.run:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=False) else 1
    if args.auto:
        return 0 if do_run(args.campus, pace_s, args.km, args.dry_run, wait=True) else 1
    return 0"""
assert old in s
s = s.replace(old, new)

p.write_text(s, encoding='utf-8')
print('runner part2 patched')
