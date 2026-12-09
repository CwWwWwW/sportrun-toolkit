#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多账号集中处理：检测账号、切号、按指定/全部账号遍历执行跑步任务。

用法:
  sportrun multi                       交互选择任务与账号
  sportrun multi --accounts all        全部账号
  sportrun multi --accounts a,b        指定账号（别名/openid）
  sportrun multi --task morning|health 指定任务（默认 health）
  sportrun multi --dry-run             只打印计划，不执行
  sportrun multi --no-restore          执行后不恢复原账号（默认恢复）
  sportrun multi --yes                 跳过确认（脚本/计划任务用）
"""
import argparse
import json
import sys
from pathlib import Path

from . import db
from . import runner as R
from .paths import ROOT

CFG_PATH = ROOT / 'config/sportrun.json'


def _load_cfg():
    try:
        return json.loads(CFG_PATH.read_text(encoding='utf-8'))
    except Exception:
        return {}


def _save_cfg(cfg):
    import os
    import tempfile
    CFG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(CFG_PATH.parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(cfg, ensure_ascii=False, indent=2))
        os.replace(tmp, CFG_PATH)
    finally:
        try:
            os.unlink(tmp)
        except Exception:
            pass


def _accounts():
    rows = db.list_accounts('master')
    if not rows:
        db.startup_check()
        rows = db.list_accounts('master')
    return rows


def _find(rows, key):
    key = (key or '').strip()
    if not key:
        return None
    for row in rows:
        if key in (row.get('openid'), row.get('alias'), row.get('userid')):
            return row
    return None


def _activate(row):
    cfg = _load_cfg()
    cfg['openid'] = row.get('openid') or cfg.get('openid', '')
    cfg['userid'] = row.get('userid') or cfg.get('userid', '')
    if row.get('school_id'):
        cfg['schoolId'] = row['school_id']
    _save_cfg(cfg)
    db.set_active(row.get('openid'))
    try:
        apt = ROOT / 'config/accounts.json'
        if apt.exists():
            data = json.loads(apt.read_text(encoding='utf-8'))
            for name, acc in (data.get('accounts') or {}).items():
                if acc.get('openid') == row.get('openid'):
                    data['active'] = name
                    break
            _atomic_json(apt, data)
    except Exception:
        pass
    try:
        _load_cfg()
        R.reload_config()
        from . import opsec
        opsec.audit_event('multi_switch', {'alias': row.get('alias'), 'openid_tail': (row.get('openid') or '')[-6:]})
    except Exception:
        pass
    return row


def _ask(prompt, default='n'):
    try:
        return input('%s [%s]: ' % (prompt, default)).strip().lower() or default
    except (EOFError, RuntimeError, OSError, KeyboardInterrupt):
        return default


def _select(rows):
    print('检测到 %d 个账号:' % len(rows))
    for i, row in enumerate(rows, 1):
        print('  %d) %-18s %-8s %s' % (i, row.get('alias') or '(无别名)', row.get('subdb'),
                                       (row.get('openid') or '')[-6:] + '...'))
    raw = _ask('要遍历执行的账号（序号/别名，逗号分隔；all=全部；回车取消）', '')
    if not raw:
        return []
    if raw.lower() in ('all', '全部', '*'):
        return rows
    out = []
    for part in raw.split(','):
        part = part.strip()
        if not part:
            continue
        row = None
        if part.isdigit() and 1 <= int(part) <= len(rows):
            row = rows[int(part) - 1]
        else:
            row = _find(rows, part)
        if row and row not in out:
            out.append(row)
    return out


def _task_done(row, task):
    openid = row.get('openid') or ''
    try:
        raw = R.load_state()
        accounts = raw.get('accounts') if isinstance(raw.get('accounts'), dict) else {}
        entry = accounts.get(openid) if openid else {}
        if isinstance(entry, dict) and entry.get(task):
            return True
    except Exception:
        pass
    try:
        done = db.today_done(openid)
        if task in done and done[task].get('detailId'):
            return True
        shown = db.show_account(row['openid'])
        st = shown.get('status') or {}
        from datetime import date
        return bool(st.get('today_%s_date' % task) == date.today().isoformat()
                    and st.get('today_%s' % task))
    except Exception:
        return False


def _enabled(row):
    try:
        if 'enabled' in row:
            return str(row.get('enabled')) not in ('0', 'False', 'false')
        shown = db.show_account(row['openid'])
        return (shown.get('status') or {}).get('enabled', '1') not in ('0', 'false', 'False')
    except Exception:
        return True


def _need_switch(rows, yes):
    """返回当前微信身份；与目标不一致时交互提示手动切微信，或跳过。"""
    ident = R.current_wechat_identity()
    if ident:
        return ident
    print('[警告] 无法读取当前 PC 微信身份（需登录微信+打开 SportRun+WMPFDebugger 在线）。')
    return None


def _run_one(row, task, campus, pace, km):
    _activate(row)
    state = R.today_state()
    key = 'health' if task == 'health' else 'morning'
    if state.get(key):
        try:
            db.set_status(row['openid'], 'last_skip_reason', 'done_today')
        except Exception:
            pass
        return {'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                'detail': '本账号今日已完成（%s）' % (state.get(key) or {}).get('detailId')}
    try:
        if task == 'morning':
            from . import morning
            mstatus, mdetail = morning.attempt_run(pace, km, campus)
            if mstatus == 0:
                rc, err = 0, ''
            elif mdetail in ('swipe_required', 'out_of_window'):
                try:
                    db.set_status(row['openid'], 'last_skip_reason', mdetail)
                except Exception:
                    pass
                return {'account': row.get('alias') or row.get('openid'),
                        'status': 'skip', 'detail': mdetail}
            else:
                rc, err = 1, mdetail
        else:
            rc = 0 if R.do_run(campus, pace, km, dry=False, wait=False) else 1
            err = ''
    except Exception as e:
        rc, err = 1, str(e)
    try:
        db.set_status(row['openid'], 'last_task', task)
        db.set_status(row['openid'], 'last_task_rc', str(rc))
        db.set_status(row['openid'], 'last_task_time', R.datetime.now().isoformat(timespec='seconds'))
    except Exception:
        pass
    return {'account': row.get('alias') or row.get('openid'), 'status': 'ok' if rc == 0 else 'failed',
            'rc': rc, 'error': err}



def _atomic_json(path, data):
    import os
    import tempfile
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2))
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except Exception:
            pass


def _batch_lock():
    import msvcrt
    lock_path = R.WORK / '.multi.lock'
    try:
        R.WORK.mkdir(parents=True, exist_ok=True)
        f = open(lock_path, 'a+')
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except Exception:
        try:
            f.close()
        except Exception:
            pass
        return None


def _batch_unlock(handle):
    import msvcrt
    if handle is None:
        return
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except Exception:
        pass
    try:
        handle.close()
    except Exception:
        pass


def _restore_original(original):
    if not original.get('openid'):
        return False, '无原账号快照'
    try:
        cfg = _load_cfg()
        cfg['openid'] = original.get('openid', '')
        cfg['userid'] = original.get('userid', '')
        if original.get('schoolId'):
            cfg['schoolId'] = original['schoolId']
        _save_cfg(cfg)
        R.reload_config()
        try:
            from . import privacy
            privacy.harden_config(CFG_PATH)
        except Exception:
            pass
        rows = _accounts()
        row = _find(rows, original['openid'])
        if row:
            db.set_active(original['openid'])
            try:
                apt = ROOT / 'config/accounts.json'
                data = json.loads(apt.read_text(encoding='utf-8'))
                for name, acc in (data.get('accounts') or {}).items():
                    if acc.get('openid') == original['openid']:
                        data['active'] = name
                        break
                _atomic_json(apt, data)
            except Exception:
                pass
            return True, '已按快照恢复原账号'
        return False, '原账号不在数据库，已按快照恢复 config'
    except Exception as e:
        return False, '恢复原账号失败: %s' % e


def _validate(campus, pace, km):
    if campus not in getattr(R, 'CAMPUS', {}):
        return '未知校区: %s' % campus
    if not (180 <= pace <= 480) or pace % 60 >= 60:
        return '配速超出 3:00-8:00'
    if not (1.5 <= km <= 10):
        return '里程超出 1.5-10 km'
    return ''


def _task_precheck(task, campus):
    if task == 'morning':
        from . import morning
        if not morning.in_morning_window():
            return 'out_of_window', '当前不在晨跑窗口（周二至五 07:00-08:00）'
        return '', ''
    if not R.in_health_window():
        return 'out_of_window', '当前不在健康跑窗口（周一至五 08:30-21:00）'
    return '', ''


def _classify_failure(last, rc):
    st = (last or {}).get('status', '')
    start = (last or {}).get('start_retcode')
    stop = (last or {}).get('stop_retcode')
    if start == '000005':
        return 'limit', '服务端提示该时段已完成（000005）'
    if start == '000010' or st == 'window_rejected':
        return 'out_of_window', '服务端时间窗拒绝'
    if st in ('preflight_failed', 'exception'):
        return 'abort', '前置检查/运行异常，批次中止'
    if st == 'stop_failed' or (st and stop and stop != '000000'):
        return 'residual', 'stopRun 失败，存在残留风险，批次中止'
    if start and start != '000000':
        return 'failed', 'startRun 被拒: %s' % start
    return ('ok' if rc == 0 else 'failed'), ''

def main(argv=None):
    ap = argparse.ArgumentParser(description='多账号遍历执行跑步任务')
    ap.add_argument('--task', choices=['health', 'morning'], default='')
    ap.add_argument('--accounts', default='', help='all 或别名/openid 逗号分隔')
    ap.add_argument('--campus', default='')
    ap.add_argument('--pace', default='')
    ap.add_argument('--km', type=float, default=0.0)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--yes', action='store_true')
    ap.add_argument('--no-restore', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    rows = _accounts()
    if not rows:
        print('数据库中没有账号；请先 sportrun creds 或 sportrun account set 录入账号。')
        return 3
    task = args.task
    if not task:
        if args.yes:
            print('非交互模式必须指定 --task health|morning')
            return 2
        task = _ask('执行任务：health=健康跑 / morning=晨跑值守', 'health')
        task = 'morning' if task.lower().startswith('m') else 'health'
    selected = []
    unknown = []
    if args.accounts:
        if args.accounts.lower() in ('all', '全部', '*'):
            selected = rows
        else:
            for part in args.accounts.split(','):
                part = part.strip()
                if not part:
                    continue
                row = _find(rows, part)
                if row:
                    if row not in selected:
                        selected.append(row)
                else:
                    unknown.append(part)
        if unknown:
            print('未知账号: %s' % ', '.join(unknown))
            return 2
    else:
        if args.yes:
            print('非交互模式必须指定 --accounts（或 all）')
            return 2
        selected = _select(rows)
    if not selected:
        print('未选择账号，退出。')
        return 0
    cfg = _load_cfg()
    campus = args.campus or cfg.get('campus_default') or 'shangchuan'
    try:
        mm, ss = str(args.pace or cfg.get('pace') or '6:00').split(':')
        pace = int(mm) * 60 + int(ss)
    except Exception:
        print('配速格式错误，应为 MM:SS')
        return 2
    try:
        km = args.km if args.km else float(cfg.get('km') or 1.52)
    except (TypeError, ValueError):
        print('里程配置无效，应为数字 1.5-10')
        return 2
    err = _validate(campus, pace, km)
    if err:
        print(err)
        return 2
    print('任务: %s | 校区: %s | 配速: %ds/km | 里程: %skm' % (task, campus, pace, km))
    print('账号: %s' % ', '.join(r.get('alias') or r.get('openid') for r in selected))
    skip_kind, skip_msg = _task_precheck(task, campus)
    if skip_kind:
        print('跳过：%s' % skip_msg)
        if args.dry_run:
            return 0
        return 0
    if args.dry_run:
        for row in selected:
            state = db.today_done(row['openid'])
            if state.get(task):
                print('  %-18s -> skip: 今日已完成' % (row.get('alias') or row.get('openid')))
            elif not _enabled(row):
                print('  %-18s -> skip: 数据库禁用' % (row.get('alias') or row.get('openid')))
            else:
                print('  %-18s -> 待执行（需当前微信身份匹配）' % (row.get('alias') or row.get('openid')))
        print('[dry-run] 不执行')
        return 0
    if not args.yes and _ask('确认开始遍历执行？', 'n') not in ('y', 'yes'):
        print('已取消。')
        return 0
    batch_lock = _batch_lock()
    if batch_lock is None:
        print('已有另一个 multirun/跑步批次在运行')
        return 4
    original = _load_cfg()
    original_snapshot = dict(original)
    activated = False
    results = []
    aborted = False
    env_unavailable = False
    try:
        for row in selected:
            print('=' * 60)
            print('处理账号: %s (%s)' % (row.get('alias') or row.get('openid'), row.get('subdb')))
            if not _enabled(row):
                results.append({'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                                'detail': '数据库禁用'})
                continue
            if _task_done(row, task):
                results.append({'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                                'detail': '本账号今日已完成'})
                print('跳过：本账号今日已完成')
                continue
            ident = R.current_wechat_identity()
            if not ident:
                env_unavailable = True
                results.append({'account': row.get('alias') or row.get('openid'),
                                'status': 'skip', 'detail': '无法读取当前微信身份'})
                print('跳过：无法读取当前微信身份（调试器/登录/小程序不可用）')
                continue
            if ident.get('openid') != row.get('openid'):
                msg = ('当前微信 %s... 与目标 %s... 不一致；程序无法自动切换 PC 微信'
                       % ((ident.get('openid') or '')[-6:], (row.get('openid') or '')[-6:]))
                if args.yes:
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': msg})
                    print('跳过：' + msg)
                    continue
                print(msg)
                ans = _ask('手动切换微信到该账号后回车重试，或输入 s 跳过', '')
                if ans.strip().lower() == 's':
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': msg})
                    continue
                ident = R.current_wechat_identity()
                if not ident or ident.get('openid') != row.get('openid'):
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': '微信账号仍未切换'})
                    print('仍不一致，跳过。')
                    continue
            activated = True
            result = _run_one(row, task, campus, pace, km)
            if result.get('status') == 'failed':
                kind, detail = _classify_failure(getattr(R, 'LAST_RUN_RESULT', {}), 1)
                result['status'] = kind if kind != 'ok' else 'failed'
                result['detail'] = detail or result.get('detail', '')
                if kind in ('limit',):
                    result['status'] = 'skip'
                try:
                    from datetime import date as _date
                    db.set_daily(row['openid'], _date.today().isoformat(), task,
                                 status=('limit' if kind == 'limit' else kind),
                                 error_code=str((getattr(R, 'LAST_RUN_RESULT', {}) or {}).get('start_retcode') or
                                                (getattr(R, 'LAST_RUN_RESULT', {}) or {}).get('stop_retcode') or ''),
                                 error_msg=detail[:200], verified_via='client')
                except Exception:
                    pass
                if kind in ('out_of_window', 'abort', 'residual'):
                    aborted = True
                    results.append(result)
                    print('结果: %s（批次中止）' % json.dumps(result, ensure_ascii=False))
                    break
            results.append(result)
            print('结果: %s' % json.dumps(result, ensure_ascii=False))
    except KeyboardInterrupt:
        print('已中断，正在恢复原账号...')
        aborted = True
    finally:
        if activated and not args.no_restore:
            try:
                ok, msg = _restore_original(original_snapshot)
                print(msg)
                if not ok:
                    print('[警告] 原账号未完全恢复，建议 sportrun db check')
            except Exception as e:
                print('[警告] 恢复原账号异常: %s' % e)
        _batch_unlock(batch_lock)
    print('=' * 60)
    print(json.dumps({'task': task, 'results': results, 'aborted': aborted}, ensure_ascii=False, indent=1))
    for r in results:
        if r.get('status') == 'limit':
            print('说明：%s' % r.get('detail', ''))
    if aborted:
        return 1
    has_ok = any(r.get('status') == 'ok' for r in results)
    if env_unavailable and not has_ok:
        return 5
    return 0 if all(r.get('status') in ('ok', 'skip') for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())