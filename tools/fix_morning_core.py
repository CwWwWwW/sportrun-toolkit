from pathlib import Path

p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')

# campus config helper + window Tue-Fri
s = s.replace("CAMPUS = 'shangchuan'", "CAMPUS = 'shangchuan'\n\n\ndef default_campus():\n    try:\n        return A._CFG.get('campus_default') or CAMPUS\n    except Exception:\n        return CAMPUS")
s = s.replace("    return datetime.now().weekday() <= 4 and 420 <= minute_of_day() < 480",
              "    return 1 <= datetime.now().weekday() <= 4 and 420 <= minute_of_day() < 480")

# line info accepts campus
s = s.replace("def get_line_info(campus=CAMPUS):\n    return A.get_run_line(campus, 20)",
              "def get_line_info(campus=None):\n    return A.get_run_line(campus or default_campus(), 20)")

# attempt_run inner: add config-aware defaults, preflight, active detail, cleanup
old = "def attempt_run(pace_s_per_km=330, target_km=1.52):"
new = "def _attempt_run_inner(pace_s_per_km=None, target_km=None, campus=None):"
assert old in s
s = s.replace(old, new)
old = """    \"\"\"返回 (状态, 详情)：0=成功，1=startRun 被拒，2=startRun 成功但后续失败。\"\"\"
    line = get_line_info()
    log_line(line)"""
new = """    \"\"\"返回 (状态, 详情)：0=成功，1=startRun 被拒，2=startRun 成功但后续失败。\"\"\"
    campus = campus or default_campus()
    cfg = A._CFG or {}
    if pace_s_per_km is None:
        try:
            mm, ss = str(cfg.get('pace') or '5:30').split(':')
            pace_s_per_km = int(mm) * 60 + int(ss)
        except Exception:
            pace_s_per_km = 330
    if target_km is None:
        try:
            target_km = float(cfg.get('km') or 1.52)
        except Exception:
            target_km = 1.52
    line = get_line_info(campus)
    log_line(line)"""
assert old in s
s = s.replace(old, new)
s = s.replace("        line = get_line_info()\n        log_line(line)", "        line = get_line_info(campus)\n        log_line(line)")
s = s.replace("    res = A.start_run(CAMPUS, line, lat, lng, run_type=1)",
              "    if not A.stop_prereqs_ok():\n        return 1, '停止前置检查失败，未启动（避免残留跑步）'\n    res = A.start_run(campus, line, lat, lng, run_type=1)")
s = s.replace("        res = A.start_run(CAMPUS, line, lat, lng, run_type=1)\n        A.log('晨跑 startRun(retry)", "        res = A.start_run(campus, line, lat, lng, run_type=1)\n        A.log('晨跑 startRun(retry)")
old = "    detail = res['detailId']\n    t0 = time.time()"
new = "    detail = res['detailId']\n    A._ACTIVE_DETAIL = detail\n    t0 = time.time()"
assert old in s
s = s.replace(old, new)
old = "    ok = res2.get('retcode') == '000000'"
new = "    ok = res2.get('retcode') == '000000'\n    if ok:\n        A._ACTIVE_DETAIL = None"
assert old in s
s = s.replace(old, new)
# remove overwriting save_state
old = """    if ok:
        A.mark_done('morning', {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                'ts': time.time(), 'swipeStatus': sw_flag})
        A.save_state({'date': A.date.today().isoformat(),
                      'morning': {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                  'ts': time.time(), 'swipeStatus': sw_flag}})
"""
new = """    if ok:
        A.mark_done('morning', {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                'ts': time.time(), 'swipeStatus': sw_flag})
"""
assert old in s
s = s.replace(old, new)

# add wrapper before MORNING_USAGE
old = "MORNING_USAGE = '''"
new = """def attempt_run(pace_s_per_km=None, target_km=None, campus=None):
    lock = A.acquire_run_lock()
    if lock is None:
        A.log('已有另一个跑步/晨跑流程运行中，跳过本次晨跑')
        return 1, '已有跑步流程运行中'
    try:
        return _attempt_run_inner(pace_s_per_km, target_km, campus)
    except BaseException:
        A._abort_active_run()
        raise
    finally:
        A._abort_active_run()
        A.release_run_lock(lock)


MORNING_USAGE = '''"""
assert old in s
s = s.replace(old, new, 1)

# test mode: no startRun
old = """    if mode == 'test':
        line = get_line_info()
        log_line(line)
        if line.get('retcode') == '000000':
            res = A.start_run(CAMPUS, line, float(line['latitude']), float(line['longitude']), run_type=1)
            A.log('startRun(test): %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                                  json.dumps(res, ensure_ascii=False)[:600]))
        return 0"""
new = """    if mode == 'test':
        A.log('只读探测：getRunLine/getTimeStatus（不会 startRun）')
        line = get_line_info()
        log_line(line)
        try:
            ts = A.get_time_status()
            A.log('getTimeStatus: %s timeStatus=%s swipeStatus=%s' % (
                ts.get('retcode'), ts.get('timeStatus'), ts.get('swipeStatus')))
        except Exception as e:
            A.log('getTimeStatus 失败: %s' % e)
        return 0 if line.get('retcode') in ('000000', '000012') else 1"""
assert old in s
s = s.replace(old, new)

# watch retry loop: remove misjudged swipe signal, sleep 60s/poll heartbeat
old = """    status, detail = attempt_run()
    while status == 1 and in_morning_window() and minute_of_day() < 465:
        # 未刷卡被拒：轮询 getRunLine 观察放行信号，每 60 秒尝试一次
        deadline = time.time() + 60
        while time.time() < deadline and in_morning_window():
            line = get_line_info()
            log_line(line)
            sw = str(line.get('swipeStatus'))
            title = line.get('swipeTitle') or ''
            if sw not in ('2', 'None', '', 'null') or title == '':
                A.log('检测到可能已放行（swipeStatus=%s, swipeTitle=%r），重试 startRun' % (sw, title))
                _ = True
                break
            time.sleep(10)
        status, detail = attempt_run()
        if status == 0:
            break
        if status == 2:
            break"""
new = """    status, detail = attempt_run()
    while status == 1 and in_morning_window() and minute_of_day() < 465:
        # 未刷卡被拒：每 60 秒重试一次，期间每 10 秒打一次心跳（避免无 sleep 紧密重试）
        deadline = time.time() + 60
        while time.time() < deadline and in_morning_window():
            line = get_line_info()
            log_line(line)
            time.sleep(10)
        status, detail = attempt_run()
        if status == 0:
            break
        if status == 2:
            break"""
assert old in s
s = s.replace(old, new)

# usage text test mode
s = s.replace("sportrun morning --test     只做一次 getRunLine + startRun 探测（不跑步）",
              "sportrun morning --test     只读探测 getRunLine/getTimeStatus（不会创建记录）")
p.write_text(s, encoding='utf-8')
print('morning patched')
