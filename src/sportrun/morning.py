#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun 晨跑混合流程（人工刷卡 + 脚本代跑）
窗口 07:00-08:00，刷卡 07:00-07:45、刷卡后 30 分钟内必须启动。
策略：
  1) 进入 07:00 后立即尝试 startRun 一次（验证服务端是否强制刷卡）；
  2) 若被拒绝（未刷卡），轮询 getRunLine 的 swipeStatus/swipeTitle，检测到刷卡放行后立即执行；
  3) 若一直检测不到，07:05 起每 60 秒重试一次 startRun（用户刷卡后服务端放行即可成功）；
  4) 成功启动后按 1.5km/约 5:30 配速完成 4 个打卡点并 stopRun；失败则记录原始返回码。
用法：python sportrun_morning.py --watch | --test | --now
"""
import json, sys, time
from datetime import datetime

from . import runner as A

CAMPUS = 'shangchuan'


def minute_of_day(ts=None):
    d = datetime.fromtimestamp(ts or time.time())
    return d.hour * 60 + d.minute


def in_morning_window():
    return datetime.now().weekday() <= 4 and 420 <= minute_of_day() < 480


def get_line_info(campus=CAMPUS):
    return A.get_run_line(campus, 20)


def log_line(line):
    A.log('晨跑 getRunLine: retcode=%s retmsg=%s swipeStatus=%s swipeTitle=%s lineId=%s' % (
        line.get('retcode'), line.get('retmsg'), line.get('swipeStatus'),
        line.get('swipeTitle'), line.get('lineId')))


def attempt_run(pace_s_per_km=330, target_km=1.52):
    """返回 (状态, 详情)：0=成功；1=startRun 被拒；2=startRun 成功但后续失败。"""
    line = get_line_info()
    log_line(line)
    if line.get('retcode') == '000012':
        A.log('存在未结束跑步 detailId=%s，先结束它...' % line.get('detailId'))
        A.clear_unfinished_run(line.get('detailId'))
        line = get_line_info()
        log_line(line)
    if line.get('retcode') != '000000':
        return 1, 'getRunLine failed: %s' % line.get('retmsg')
    sw = str(line.get('swipeStatus'))
    lat = float(line['latitude']); lng = float(line['longitude'])
    res = A.start_run(CAMPUS, line, lat, lng, run_type=1)
    A.log('晨跑 startRun: %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                        json.dumps(res, ensure_ascii=False)[:500]))
    if res.get('retcode') == '000012':
        A.log('startRun 提示存在未结束跑步 detailId=%s，先结束并重试...' % res.get('detailId'))
        A.clear_unfinished_run(res.get('detailId'))
        res = A.start_run(CAMPUS, line, lat, lng, run_type=1)
        A.log('晨跑 startRun(retry): %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') != '000000':
        return 1, 'startRun rejected: %s %s' % (res.get('retcode'), res.get('retmsg'))
    detail = res['detailId']
    t0 = time.time()
    A.log('晨跑启动成功 detailId=%s minTime=%s maxTime=%s mileageTarget=%s swipeStatus=%s' % (
        detail, res.get('minTime'), res.get('maxTime'), res.get('mileageTarget'), sw))
    duration = A.plan_duration(pace_s_per_km, target_km, res.get('minTime'), res.get('maxTime'),
                               res.get('mileageTarget'))
    cards = [c for c in (res.get('lineArray') or []) if str(c.get('deviceType')) != '3']
    plan = [(duration * (i + 1) / (len(cards) + 1.0), c) for i, c in enumerate(cards)]
    for at, c in plan:
        while time.time() - t0 < at:
            time.sleep(min(5, max(0.2, at - (time.time() - t0))))
        r = A.punch_card(detail, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
        A.log('晨跑 runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
    remain = duration - (time.time() - t0)
    if remain > 0:
        time.sleep(remain)
    ma, total_m, seq_sum, times_sum = A.build_meters_array(duration, target_km * 1000.0,
                                                           datetime.fromtimestamp(t0))
    end_ts = int(t0 + times_sum)
    try:
        sw_flag = int(sw) if sw not in ('None', '', 'null') else 1
    except Exception:
        sw_flag = 1
    res2 = A.stop_run(detail, end_ts, round(total_m / 1000.0, 2), ma, seq_sum,
                      run_type=1, swipe_status=sw_flag)
    A.log('晨跑 stopRun: %s %s (swipeStatus=%s) | %s' % (
        res2.get('retcode'), res2.get('retmsg'), sw_flag, json.dumps(res2, ensure_ascii=False)[:600]))
    home = A.get_home()
    A.log('晨跑后 getHome: runScore=%s retmsg=%s' % (home.get('runScore'), home.get('retmsg')))
    ok = res2.get('retcode') == '000000'
    if ok:
        try:
            rp = A.build_runpoints(line, t0, times_sum, total_m, lat, lng)
            tr = A.upload_trajectory(detail, rp)
            A.log('晨跑轨迹上传: %s %s' % (tr.get('retcode'), tr.get('retmsg')))
        except Exception as e:
            A.log('晨跑轨迹上传异常: %s' % e)
    if ok:
        A.mark_done('morning', {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                'ts': time.time(), 'swipeStatus': sw_flag})
        A.save_state({'date': A.date.today().isoformat(),
                      'morning': {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                  'ts': time.time(), 'swipeStatus': sw_flag}})
    return 0 if ok else 2, ('stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg')))


MORNING_USAGE = '''晨跑混合流程用法:
  sportrun morning --watch    进入晨跑值守（默认；07:00 起自动尝试，需用户先刷卡）
  sportrun morning --test     只做一次 getRunLine + startRun 探测（不跑步）
  sportrun morning --now      立即尝试一次晨跑流程（仍受服务端时间窗限制）
  sportrun morning --help     显示本帮助
说明：晨跑必须用户本人在田径场入口刷校园卡，软件无法伪造刷卡记录。'''


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if any(a in ('-h', '--help', 'help') for a in args):
        print(MORNING_USAGE)
        return 0
    allowed = {'--watch', '--test', '--now'}
    unknown = [a for a in args if a not in allowed]
    if unknown:
        print('未知参数: %s' % ' '.join(unknown))
        print(MORNING_USAGE)
        return 2
    mode = 'watch'
    if '--test' in args:
        mode = 'test'
    elif '--now' in args:
        mode = 'now'
    A.log('=== SportRun 晨跑混合流程 mode=%s ===' % mode)
    if mode == 'test':
        line = get_line_info()
        log_line(line)
        if line.get('retcode') == '000000':
            res = A.start_run(CAMPUS, line, float(line['latitude']), float(line['longitude']), run_type=1)
            A.log('startRun(test): %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                                  json.dumps(res, ensure_ascii=False)[:600]))
        return 0
    st = A.today_state()
    if mode == 'watch' and st.get('morning'):
        A.log('今天晨跑已完成过（detailId=%s），跳过。' % (st.get('morning') or {}).get('detailId'))
        return 0
    if mode == 'now':
        return 0 if attempt_run()[0] == 0 else 1

    # watch 模式
    A.log('等待进入 07:00 晨跑窗口...')
    while not in_morning_window():
        time.sleep(20)
    A.log('进入晨跑窗口，立即尝试一次 startRun（验证服务端是否强制刷卡）')
    status, detail = attempt_run()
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
            break
    A.log('=== 晨跑结束 status=%s detail=%s ===' % (status, detail))
    try:
        from . import opsec
        opsec.audit_event('run_morning' if status == 0 else 'run_morning_failed', {'status': status, 'detail': str(detail)[:200]})
    except Exception:
        pass
    return 0 if status == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
