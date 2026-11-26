#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun 晨跑混合流程（人工刷卡 + 脚本代跑）
- 时间窗 07:00-08:00（刷卡 07:00-07:45，刷卡后 30 分钟内必须启动跑步）
- 本脚本在 07:00 后轮询 getRunLine，观察服务端 swipeStatus/swipeTitle 是否已放行；
- 一旦检测到已刷卡（swipeStatus != 2 或 swipeTitle 为空），自动执行 1.5km 模拟跑。
用法:
  python sportrun_morning.py --watch     # 轮询等待刷卡并自动完成
  python sportrun_morning.py --test      # 只调用一次 startRun 记录服务端拒绝原因
  python sportrun_morning.py --now       # 假设已刷卡，立即尝试
"""
import json, os, sys, time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sportrun_auto as A


def morning_window(ts=None):
    ts = ts or time.time()
    dt = datetime.fromtimestamp(ts)
    return dt.weekday() <= 4 and 7 * 60 <= dt.hour * 60 + dt.minute < 8 * 60


def get_line_info(campus='shangchuan'):
    line = A.get_run_line(campus, 20)
    return line


def attempt_run(campus='shangchuan', pace_s_per_km=330, target_km=1.52, assume_swiped=False):
    line = get_line_info(campus)
    A.log('晨跑 getRunLine: %s %s swipeStatus=%s swipeTitle=%s' % (
        line.get('retcode'), line.get('retmsg'), line.get('swipeStatus'), line.get('swipeTitle')))
    if line.get('retcode') != '000000':
        return False
    sw = str(line.get('swipeStatus'))
    title = line.get('swipeTitle') or ''
    swiped = assume_swiped or (sw not in ('2', 'None', '') or title == '')
    A.log('晨跑刷卡状态: swipeStatus=%s swipeTitle=%r -> 视为%s' % (sw, title, '已刷卡' if swiped else '未刷卡'))
    lat = float(line['latitude']); lng = float(line['longitude'])
    duration = max(365.0, min(700.0, pace_s_per_km * target_km))
    res = A.start_run(campus, line, lat, lng, run_type=1)
    A.log('晨跑 startRun: %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') != '000000':
        A.log('晨跑 startRun 被拒，完整响应: %s' % json.dumps(res, ensure_ascii=False)[:800])
        return False
    detail = res['detailId']
    t0 = time.time()
    cards = [c for c in (res.get('lineArray') or []) if str(c.get('deviceType')) != '3']
    A.log('晨跑 startRun 成功 detailId=%s minTime=%s maxTime=%s 打卡点=%s' % (
        detail, res.get('minTime'), res.get('maxTime'), [c.get('deviceId') for c in cards]))
    plan = [(duration * (i + 1) / (len(cards) + 1.0), c) for i, c in enumerate(cards)]
    for at, c in plan:
        while time.time() - t0 < at:
            time.sleep(min(5, max(0.2, at - (time.time() - t0))))
        r = A.punch_card(detail, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
        A.log('晨跑 runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
    remain = duration - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    ma, total_m, seq_sum, times_sum = A.build_meters_array(duration, target_km * 1000.0, datetime.fromtimestamp(t0))
    end_ts = int(t0 + times_sum)
    sw_flag = 1 if swiped else 0
    try:
        sw_flag = int(sw) if sw not in ('None', '', '2') else (1 if swiped else 0)
    except Exception:
        sw_flag = 1 if swiped else 0
    res2 = A.stop_run(detail, end_ts, round(total_m / 1000.0, 2), ma, seq_sum, run_type=1, swipe_status=sw_flag)
    A.log('晨跑 stopRun: %s %s (swipeStatus=%s)' % (res2.get('retcode'), res2.get('retmsg'), sw_flag))
    A.log('晨跑 stopRun 响应: %s' % json.dumps(res2, ensure_ascii=False)[:800])
    home = A.get_home()
    A.log('晨跑后 getHome: runScore=%s' % home.get('runScore'))
    ok = res2.get('retcode') == '000000'
    if ok:
        A.mark_done('morning', {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                'ts': time.time(), 'swipeStatus': sw_flag})
    A.log('=== 晨跑 %s ===' % ('完成' if ok else '失败'))
    return ok


def main():
    mode = 'watch'
    if '--test' in sys.argv:
        mode = 'test'
    elif '--now' in sys.argv:
        mode = 'now'
    A.log('=== SportRun 晨跑混合流程 mode=%s ===' % mode)
    if mode == 'test':
        line = get_line_info('shangchuan')
        A.log('getRunLine: %s' % json.dumps({k: line.get(k) for k in ('retcode', 'retmsg', 'swipeStatus', 'swipeTitle', 'lineId')}, ensure_ascii=False))
        lat = float(line['latitude']); lng = float(line['longitude'])
        res = A.start_run('shangchuan', line, lat, lng, run_type=1)
        A.log('startRun(test): %s %s | %s' % (res.get('retcode'), res.get('retmsg'), json.dumps(res, ensure_ascii=False)[:600]))
        return 0
    st = A.today_state()
    if st.get('morning') and mode == 'watch':
        A.log('今天晨跑已完成过，跳过 watch。')
        return 0
    if mode == 'now':
        return 0 if attempt_run(assume_swiped=True) else 1
    # watch：等待进入 07:00 晨跑窗口，然后轮询刷卡状态
    while True:
        if morning_window():
            break
        time.sleep(20)
    A.log('进入晨跑窗口，开始轮询刷卡状态...')
    last = None
    while morning_window():
        line = get_line_info('shangchuan')
        key = '%s|%s' % (line.get('swipeStatus'), line.get('swipeTitle'))
        if key != last:
            A.log('getRunLine 状态变化: retcode=%s swipeStatus=%s swipeTitle=%s' % (
                line.get('retcode'), line.get('swipeStatus'), line.get('swipeTitle')))
            last = key
        swiped = (str(line.get('swipeStatus')) not in ('2', 'None', '') or (line.get('swipeTitle') or '') == '')
        if swiped and line.get('retcode') == '000000':
            A.log('检测到已刷卡/已放行，开始执行晨跑。')
            return 0 if attempt_run(assume_swiped=True) else 1
        time.sleep(30)
    A.log('晨跑窗口结束，未检测到刷卡。')
    return 2


if __name__ == '__main__':
    sys.exit(main())