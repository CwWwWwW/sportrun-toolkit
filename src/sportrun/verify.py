#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SportRun 跑步结果核对工具：跑前/跑后对比 getHome + getPersonaldata + 记录接口。"""
import argparse, json, sys, time
from datetime import datetime

from . import runner as A

OUT = A.WORK / 'verify_result.json'


def snapshot():
    home = A.get_home()
    personal = A.get_personal()
    ts = A.get_time_status()
    record = A.post('/f/api/runtermRecord', {
        'openid': A.OPENID, 'userid': A.USERID, 'runType': '1',
        'gymClassNo': '', 'name': '', 'schoolId': A.SCHOOL_ID, 'studentNo': ''})
    return {
        'time': datetime.now().isoformat(),
        'home': {k: home.get(k) for k in ('retcode', 'retmsg', 'runScore', 'runTarget', 'morningRunTarget',
                                          'sportScore', 'applyCount', 'dayStartRunStatus')},
        'personal': {k: personal.get(k) for k in ('retcode', 'retmsg', 'validCount', 'morningRunCount',
                                                  'mileage', 'runScore', 'mileagePercent', 'countPercent')},
        'timeStatus': {k: ts.get(k) for k in ('retcode', 'timeStatus', 'timeStartRunStatus1',
                                              'timeStartRunStatus5', 'swipeStatus')},
        'record': {k: record.get(k) for k in ('retcode', 'retmsg')},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun verify')
    ap.add_argument('--baseline', action='store_true', help='保存跑前基线')
    ap.add_argument('--compare', action='store_true', help='与最近基线对比')
    ap.add_argument('--watch', type=int, default=0, help='轮询间隔秒数，检测到有效次数变化即退出')
    args = ap.parse_args(argv)
    if args.baseline and args.compare:
        print('--baseline 与 --compare 不能同时使用（先保存基线，次日再对比）')
        return 2
    if args.watch and args.watch < 5:
        print('--watch 间隔至少 5 秒')
        return 2
    try:
        snap = snapshot()
    except Exception as e:
        print('读取账号状态失败: %s' % e)
        return 1
    print(json.dumps(snap, ensure_ascii=False, indent=1))
    if args.baseline:
        OUT.write_text(json.dumps({'baseline': snap}, ensure_ascii=False, indent=1), encoding='utf-8')
        print('baseline saved:', OUT)
    if args.compare and not OUT.exists():
        print('没有基线文件 %s，请先运行 sportrun verify --baseline' % OUT)
        return 1
    if args.compare and OUT.exists():
        base = json.loads(OUT.read_text(encoding='utf-8')).get('baseline', {})
        bp = (base.get('personal') or {}).get('validCount')
        cp = (snap.get('personal') or {}).get('validCount')
        bm = (base.get('personal') or {}).get('morningRunCount')
        cm = (snap.get('personal') or {}).get('morningRunCount')
        print('有效次数: %s -> %s (%+d)' % (bp, cp, (cp or 0) - (bp or 0)))
        print('晨跑次数: %s -> %s (%+d)' % (bm, cm, (cm or 0) - (bm or 0)))
    if args.watch:
        base_count = (snap.get('personal') or {}).get('validCount') or 0
        base_morning = (snap.get('personal') or {}).get('morningRunCount') or 0
        print('watching every %ss, baseline valid=%s morning=%s' % (args.watch, base_count, base_morning))
        while True:
            try:
                time.sleep(args.watch)
                s = snapshot()
            except KeyboardInterrupt:
                print('已停止 watch')
                return 130
            except Exception as e:
                print('watch 读取失败（%.0fs 后重试）: %s' % (min(args.watch, 30), e))
                continue
            v = (s.get('personal') or {}).get('validCount') or 0
            m = (s.get('personal') or {}).get('morningRunCount') or 0
            print(datetime.now().strftime('%H:%M:%S'), 'valid=%s morning=%s runScore=%s' % (
                v, m, (s.get('home') or {}).get('runScore')))
            if v != base_count or m != base_morning:
                print(json.dumps(s, ensure_ascii=False, indent=1))
                OUT.write_text(json.dumps({'baseline': snap, 'after': s}, ensure_ascii=False, indent=1), encoding='utf-8')
                return 0
    return 0


if __name__ == '__main__':
    sys.exit(main())
