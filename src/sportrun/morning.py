#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun 晨跑混合流程（人工刷卡 + 脚本代跑）。

窗口 07:00-08:00，刷卡 07:00-07:45、刷卡后 30 分钟内必须启动。
策略：
  1) 进入 07:00 后立即尝试 startRun 一次（验证服务端是否强制刷卡）；
  2) 若被拒绝（未刷卡），每 60 秒重试一次（期间 10 秒心跳日志，不会紧密重试）；
  3) 成功后按配置配速/里程完成 4 个打卡点并 stopRun；
  4) 若 startRun 成功后异常退出，尽力自动 stopRun，避免残留记录。
用法：python -m sportrun.morning --watch | --test | --now
"""
import json
import sys
import time
from datetime import datetime

from . import runner as A
from . import server_errors

HARD_GATE_CODES = ('000017', '000016', '000009')

CAMPUS = 'shangchuan'


def default_campus():
    try:
        return A._CFG.get('campus_default') or CAMPUS
    except Exception:
        return CAMPUS


def minute_of_day(ts=None):
    d = datetime.fromtimestamp(ts or time.time())
    return d.hour * 60 + d.minute


def in_morning_window():
    # 服务端晨跑为周二至周五（周一无晨跑）
    return 1 <= datetime.now().weekday() <= 4 and 420 <= minute_of_day() < 480


def get_line_info(campus=None):
    return A.get_run_line(campus or default_campus(), 20)


def log_line(line):
    A.log('晨跑 getRunLine: retcode=%s retmsg=%s swipeStatus=%s swipeTitle=%s lineId=%s' % (
        line.get('retcode'), line.get('retmsg'), line.get('swipeStatus'),
        line.get('swipeTitle'), line.get('lineId')))


def _config_pace_km():
    cfg = A._CFG or {}
    try:
        mm, ss = str(cfg.get('pace') or '5:30').split(':')
        pace = int(mm) * 60 + int(ss)
    except Exception:
        pace = 330
    try:
        km = float(cfg.get('km') or 1.52)
    except Exception:
        km = 1.52
    return pace, km


def _attempt_run_inner(pace_s_per_km=None, target_km=None, campus=None):
    """返回 (状态, 详情)：0=成功，1=startRun 被拒，2=startRun 成功但后续失败。"""
    campus = campus or default_campus()
    if pace_s_per_km is None or target_km is None:
        cfg_pace, cfg_km = _config_pace_km()
        pace_s_per_km = pace_s_per_km if pace_s_per_km is not None else cfg_pace
        target_km = target_km if target_km is not None else cfg_km
    line = get_line_info(campus)
    log_line(line)
    try:
        ts = A.get_time_status()
        A.LAST_RUN_RESULT = {'status': 'precheck', 'swipeStatus': ts.get('swipeStatus')}
        if str(ts.get('swipeStatus')) == '2':
            A.log('晨跑预检：尚未刷卡（swipeStatus=2），不启动 startRun')
            return 1, 'swipe_required'
    except Exception as e:
        A.log('晨跑预检读取刷卡状态失败: %s' % e)
    if line.get('retcode') == '000012':
        A.log('存在未结束跑步 detailId=%s，先结束它...' % line.get('detailId'))
        rr = A.clear_unfinished_run(line.get('detailId'))
        if rr.get('retcode') != '000000':
            err = server_errors.classify_server_error(rr)
            if err and err.code in HARD_GATE_CODES:
                A.LAST_RUN_RESULT.update({
                    'status': ('device_binding_rejected' if err.code == '000017'
                               else 'account_not_registered' if err.code == '000009'
                               else 'environment_rejected'),
                    'gate': 'cleanupStopRun', 'residual_cleanup_retcode': err.code,
                    'retmsg': err.message,
                    'classification': {'kind': err.kind, 'category': err.category,
                                       'retryable': False},
                    'raw_response': err.raw_response, 'profile_unchanged': True})
                A.log(server_errors.describe_error(err))
                return 3, 'device_or_env_rejected: %s %s' % (err.code, err.message)
            A.LAST_RUN_RESULT = {'status': 'residual', 'error': 'clear_unfinished_run failed: %s' % rr.get('retcode')}
            return 1, 'residual'
        line = get_line_info(campus)
        log_line(line)
    if line.get('retcode') != '000000':
        err = server_errors.classify_server_error(line)
        if err and err.code in ('000017', '000016', '000009'):
            A.LAST_RUN_RESULT = {'status': ('device_binding_rejected' if err.code == '000017' else 'account_not_registered' if err.code == '000009' else 'environment_rejected'),
                                 'get_run_line_retcode': err.code, 'retmsg': err.message,
                                 'classification': {'kind': err.kind, 'category': err.category,
                                                    'retryable': False}}
            A.log(server_errors.describe_error(err))
            return 3, 'device_or_env_rejected: %s %s' % (err.code, err.message)
        return 1, 'getRunLine failed: %s' % line.get('retmsg')
    lat = float(line['latitude'])
    lng = float(line['longitude'])
    if not A.stop_prereqs_ok():
        return 1, '停止前置检查失败，未启动（避免残留跑步）'
    res = A.start_run(campus, line, lat, lng, run_type=1)
    A.log('晨跑 startRun: %s %s | %s' % (res.get('retcode'), res.get('retmsg'),
                                        json.dumps(res, ensure_ascii=False)[:500]))
    if res.get('retcode') == '000012':
        A.log('startRun 提示存在未结束跑步 detailId=%s，先结束并重试...' % res.get('detailId'))
        rr = A.clear_unfinished_run(res.get('detailId'))
        rr_err = server_errors.classify_server_error(rr)
        if rr_err and rr_err.code in HARD_GATE_CODES:
            A.LAST_RUN_RESULT.update({
                'status': ('device_binding_rejected' if rr_err.code == '000017'
                           else 'account_not_registered' if rr_err.code == '000009'
                           else 'environment_rejected'),
                'gate': 'cleanupStopRun', 'residual_cleanup_retcode': rr_err.code,
                'retmsg': rr_err.message,
                'classification': {'kind': rr_err.kind, 'category': rr_err.category,
                                   'retryable': False},
                'raw_response': rr_err.raw_response, 'profile_unchanged': True})
            A.log(server_errors.describe_error(rr_err))
            return 3, 'device_or_env_rejected: %s %s' % (rr_err.code, rr_err.message)
        res = A.start_run(campus, line, lat, lng, run_type=1)
        A.log('晨跑 startRun(retry): %s %s' % (res.get('retcode'), res.get('retmsg')))
    if res.get('retcode') != '000000':
        A.LAST_RUN_RESULT = {'status': 'start_failed', 'start_retcode': res.get('retcode'),
                             'retmsg': res.get('retmsg', '')}
        err = server_errors.classify_server_error(res)
        if err and err.code in ('000017', '000016', '000009'):
            A.LAST_RUN_RESULT.update({
                'status': ('device_binding_rejected' if err.code == '000017'
                           else 'account_not_registered' if err.code == '000009'
                           else 'environment_rejected'),
                'gate': 'startRun', 'start_retcode': err.code,
                'classification': {'kind': err.kind, 'category': err.category,
                                   'retryable': False}})
            A.log(server_errors.describe_error(err))
            return 3, 'device_or_env_rejected: %s %s' % (err.code, err.message)
        return 1, 'startRun rejected: %s %s' % (res.get('retcode'), res.get('retmsg'))
    detail = res['detailId']
    A._ACTIVE_DETAIL = detail
    A.LAST_RUN_RESULT = {'status': 'started', 'detailId': detail, 'start_retcode': res.get('retcode')}
    t0 = time.time()
    sw = str(line.get('swipeStatus'))
    A.log('晨跑启动成功 detailId=%s minTime=%s maxTime=%s mileageTarget=%s swipeStatus=%s' % (
        detail, res.get('minTime'), res.get('maxTime'), res.get('mileageTarget'), sw))
    try:
        duration = A.plan_duration(pace_s_per_km, target_km, res.get('minTime'), res.get('maxTime'),
                                   res.get('mileageTarget'))
        cards = [c for c in (res.get('lineArray') or []) if str(c.get('deviceType')) != '3']
        plan = [(duration * (i + 1) / (len(cards) + 1.0), c) for i, c in enumerate(cards)]
        punch_fail = []
        punch_rejected = None
        for at, c in plan:
            while time.time() - t0 < at:
                time.sleep(min(5, max(0.2, at - (time.time() - t0))))
            r = A.punch_card(detail, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
            A.log('晨跑 runPunchCard[%s] -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
            if r.get('retcode') != '000000':
                _err = server_errors.classify_server_error(r)
                if _err and _err.code in ('000017', '000016', '000009'):
                    punch_rejected = _err
                    A.LAST_RUN_RESULT.update({
                        'status': ('device_binding_rejected' if _err.code == '000017' else 'account_not_registered' if _err.code == '000009' else 'environment_rejected'),
                        'gate': 'runPunchCard', 'punch_retcode': _err.code,
                        'retmsg': _err.message,
                        'classification': {'kind': _err.kind, 'category': _err.category,
                                           'retryable': False},
                        'raw_response': _err.raw_response, 'profile_unchanged': True})
                    A.log('晨跑 runPunchCard 设备/环境被拒（%s），中止剩余打卡' % _err.code)
                    break
                time.sleep(2)
                r = A.punch_card(detail, c.get('deviceId'), c.get('latitude'), c.get('longitude'))
                A.log('晨跑 runPunchCard[%s] retry -> %s %s' % (c.get('deviceId'), r.get('retcode'), r.get('retmsg')))
                retry_err = server_errors.classify_server_error(r)
                if retry_err and retry_err.code in HARD_GATE_CODES:
                    punch_rejected = retry_err
                    A.LAST_RUN_RESULT.update({
                        'status': ('device_binding_rejected' if retry_err.code == '000017' else 'account_not_registered' if retry_err.code == '000009' else 'environment_rejected'),
                        'gate': 'runPunchCardRetry', 'punch_retcode': retry_err.code,
                        'retmsg': retry_err.message,
                        'classification': {'kind': retry_err.kind, 'category': retry_err.category,
                                           'retryable': False},
                        'raw_response': retry_err.raw_response, 'profile_unchanged': True})
                    A.log('晨跑 runPunchCard 重试被设备/环境拒绝（%s），中止剩余打卡' % retry_err.code)
                    break
            if r.get('retcode') != '000000':
                punch_fail.append(str(c.get('deviceId')))
        remain = duration - (time.time() - t0)
        if remain > 0:
            time.sleep(remain)
        ma, total_m, seq_sum, times_sum = A.build_meters_array(
            duration, target_km * 1000.0, datetime.fromtimestamp(t0))
        end_ts = int(t0 + times_sum)
        try:
            sw_flag = int(sw) if sw not in ('None', '', 'null') else 1
        except Exception:
            sw_flag = 1
        res2 = A.stop_run(detail, end_ts, round(total_m / 1000.0, 2), ma, seq_sum,
                          run_type=1, swipe_status=sw_flag)
        if res2.get('retcode') == '000000':
            A._ACTIVE_DETAIL = None
        A.log('晨跑 stopRun: %s %s (swipeStatus=%s) | %s' % (
            res2.get('retcode'), res2.get('retmsg'), sw_flag,
            json.dumps(res2, ensure_ascii=False)[:600]))
        A.LAST_RUN_RESULT.update({'stop_retcode': res2.get('retcode', ''),
                                  'retmsg': res2.get('retmsg', '')})
        if res2.get('retcode') != '000000':
            A.LAST_RUN_RESULT['status'] = 'stop_failed'
        stop_err = server_errors.classify_server_error(res2)
        if punch_rejected is not None:
            # 清理 stopRun 无论成功失败都不再自动重试；避免 finally 再发一次 stopRun。
            A._ACTIVE_DETAIL = None
            A.LAST_RUN_RESULT.update({
                'status': ('device_binding_rejected' if punch_rejected.code == '000017' else 'account_not_registered' if punch_rejected.code == '000009' else 'environment_rejected'),
                'gate': 'runPunchCard', 'punch_retcode': punch_rejected.code,
                'retmsg': punch_rejected.message,
                'classification': {'kind': punch_rejected.kind, 'category': punch_rejected.category,
                                   'retryable': False},
                'raw_response': punch_rejected.raw_response, 'profile_unchanged': True})
            return 3, 'device_or_env_rejected: %s %s' % (punch_rejected.code, punch_rejected.message)
        if stop_err is not None and stop_err.code in ('000017', '000016', '000009'):
            A._ACTIVE_DETAIL = None
            A.LAST_RUN_RESULT.update({
                'status': ('device_binding_rejected' if stop_err.code == '000017' else 'account_not_registered' if stop_err.code == '000009' else 'environment_rejected'),
                'stop_retcode': stop_err.code, 'retmsg': stop_err.message,
                'classification': {'kind': stop_err.kind, 'category': stop_err.category,
                                   'retryable': False},
                'raw_response': stop_err.raw_response, 'profile_unchanged': True})
            return 3, 'device_or_env_rejected: %s %s' % (stop_err.code, stop_err.message)
        home = A.get_home()
        A.log('晨跑后 getHome: runScore=%s retmsg=%s' % (home.get('runScore'), home.get('retmsg')))
        post_home_err = server_errors.classify_server_error(home)
        if post_home_err and post_home_err.code in HARD_GATE_CODES:
            A.LAST_RUN_RESULT.update({
                'status': ('device_binding_rejected' if post_home_err.code == '000017'
                           else 'account_not_registered' if post_home_err.code == '000009'
                           else 'environment_rejected'),
                'gate': 'getHomeAfter', 'post_home_retcode': post_home_err.code,
                'retmsg': post_home_err.message,
                'classification': {'kind': post_home_err.kind, 'category': post_home_err.category,
                                   'retryable': False},
                'raw_response': post_home_err.raw_response, 'profile_unchanged': True})
            A.log('晨跑后 getHome 被设备/环境拒绝（%s），不标记完成' % post_home_err.code)
        ok = res2.get('retcode') == '000000' and not (
            post_home_err and post_home_err.code in HARD_GATE_CODES)
        upload_err = None
        if ok:
            try:
                rp = A.build_runpoints(line, t0, times_sum, total_m, lat, lng)
                tr = A.upload_trajectory(detail, rp)
                A.log('晨跑轨迹上传: %s %s' % (tr.get('retcode'), tr.get('retmsg')))
                upload_err = server_errors.classify_server_error(tr)
                if upload_err and upload_err.code in HARD_GATE_CODES:
                    A.LAST_RUN_RESULT.update({
                        'status': ('device_binding_rejected' if upload_err.code == '000017'
                                   else 'account_not_registered' if upload_err.code == '000009'
                                   else 'environment_rejected'),
                        'gate': 'uploadFile', 'upload_retcode': upload_err.code,
                        'retmsg': upload_err.message,
                        'classification': {'kind': upload_err.kind, 'category': upload_err.category,
                                           'retryable': False},
                        'raw_response': upload_err.raw_response, 'profile_unchanged': True})
                    A.log('晨跑轨迹上传被设备/环境拒绝（%s），不标记完成' % upload_err.code)
                    ok = False
            except Exception as e:
                A.log('晨跑轨迹上传异常: %s' % e)
        if ok:
            A.mark_done('morning', {'detailId': detail, 'mileage': round(total_m / 1000.0, 2),
                                    'ts': time.time(), 'swipeStatus': sw_flag})
        if punch_fail:
            A.log('警告：打卡失败点 %s（记录可能无效）' % punch_fail)
        hard_after = upload_err if (upload_err is not None and upload_err.code in HARD_GATE_CODES) else None
        if hard_after is None and post_home_err and post_home_err.code in HARD_GATE_CODES:
            hard_after = post_home_err
        if hard_after is not None:
            return 3, 'device_or_env_rejected: %s %s' % (hard_after.code, hard_after.message)
        return (0 if ok else 2), 'stopRun: %s %s' % (res2.get('retcode'), res2.get('retmsg'))
    finally:
        if A._ACTIVE_DETAIL:
            A._abort_active_run()


def attempt_run(pace_s_per_km=None, target_km=None, campus=None):
    try:
        A.reload_config(require_identity=True)
    except Exception as e:
        A.log('晨跑运行上下文无效，未发起请求: %s' % e)
        return 3, 'config_invalid: %s' % e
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
        try:
            A._record_run_feedback(task='morning')
        except Exception:
            pass
        A._abort_active_run()
        A.release_run_lock(lock)


MORNING_USAGE = '''晨跑混合流程用法:
  sportrun morning --watch    进入晨跑值守（默认；07:00 起每 60 秒尝试，需用户先刷卡）
  sportrun morning --test     只读探测 getRunLine/getTimeStatus（不会创建记录）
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
        print('错误: 未知参数: %s' % ' '.join(unknown), file=sys.stderr)
        print(MORNING_USAGE, file=sys.stderr)
        return 2
    mode = 'watch'
    if '--test' in args:
        mode = 'test'
    elif '--now' in args:
        mode = 'now'
    A.log('=== SportRun 晨跑混合流程 mode=%s ===' % mode)
    if mode == 'test':
        A.log('只读探测：getRunLine/getTimeStatus（不会 startRun）')
        try:
            A.reload_config(require_identity=True)
            line = get_line_info()
        except Exception as e:
            A.log('配置/设备上下文无效，未发起请求: %s' % e)
            return 1
        log_line(line)
        try:
            ts = A.get_time_status()
            A.log('getTimeStatus: %s timeStatus=%s swipeStatus=%s' % (
                ts.get('retcode'), ts.get('timeStatus'), ts.get('swipeStatus')))
        except Exception as e:
            A.log('getTimeStatus 失败: %s' % e)
        return 0 if line.get('retcode') in ('000000', '000012') else 1
    if mode == 'now':
        if not in_morning_window():
            A.log('当前不在晨跑窗口（周二至五 07:00-08:00），跳过')
            return 0
        status, detail = attempt_run()
        if status == 1 and detail == 'swipe_required':
            A.log('未检测到刷卡，跳过（不启动 startRun）')
            return 0
        return 0 if status == 0 else 1
    A.log('等待进入 07:00 晨跑窗口...')
    while not in_morning_window():
        time.sleep(20)
    A.log('进入晨跑窗口，立即尝试一次 startRun（验证服务端是否强制刷卡）')
    status, detail = attempt_run()
    while status == 1 and in_morning_window() and minute_of_day() < 465:
        deadline = time.time() + 60
        while time.time() < deadline and in_morning_window():
            log_line(get_line_info())
            time.sleep(10)
        status, detail = attempt_run()
        if status == 0:
            break
        if status == 2:
            break
    A.log('=== 晨跑结束 status=%s detail=%s ===' % (status, detail))
    try:
        from . import opsec
        opsec.audit_event('run_morning' if status == 0 else 'run_morning_failed',
                          {'status': status, 'detail': str(detail)[:200]})
    except Exception:
        pass
    return 0 if status == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
