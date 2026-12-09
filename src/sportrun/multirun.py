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
    except (EOFError, RuntimeError, KeyboardInterrupt):
        return default


def _select(rows):
    print('检测到 %d 个账号:' % len(rows))
    for i, row in enumerate(rows, 1):
        print('  %d) %-18s %-8s %s' % (i, row.get('alias') or '(无别名)', row.get('subdb'),
                                       (row.get('openid') or '')[:10] + '...'))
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
    state = R.today_state()
    if state.get(task):
        return True
    try:
        done = db.today_done(row['openid'])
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
        return {'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                'detail': '本账号今日已完成（%s）' % (state.get(key) or {}).get('detailId')}
    try:
        if task == 'morning':
            from . import morning
            rc = morning.main(['--now'])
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
        return 2
    task = args.task
    if not task:
        task = _ask('执行任务：health=健康跑 / morning=晨跑值守', 'health')
        task = 'morning' if task.lower().startswith('m') else 'health'
    if args.accounts:
        if args.accounts.lower() in ('all', '全部', '*'):
            selected = rows
        else:
            selected = []
            for part in args.accounts.split(','):
                row = _find(rows, part)
                if row:
                    selected.append(row)
                else:
                    print('跳过未知账号: %s' % part)
    else:
        selected = _select(rows)
    if not selected:
        print('未选择账号，退出。')
        return 0
    cfg = _load_cfg()
    campus = args.campus or cfg.get('campus_default') or 'shangchuan'
    pace = 360
    try:
        mm, ss = str(args.pace or cfg.get('pace') or '6:00').split(':')
        pace = int(mm) * 60 + int(ss)
    except Exception:
        pace = 360
    km = args.km or float(cfg.get('km') or 1.52)
    print('任务: %s | 校区: %s | 配速: %ds/km | 里程: %skm' % (task, campus, pace, km))
    print('账号: %s' % ', '.join(r.get('alias') or r.get('openid') for r in selected))
    if args.dry_run:
        print('[dry-run] 不执行')
        return 0
    if not args.yes and _ask('确认开始遍历执行？', 'n') not in ('y', 'yes'):
        print('已取消。')
        return 0
    original = _load_cfg()
    results = []
    skip_switch = bool(args.yes)
    try:
        for row in selected:
            print('=' * 60)
            print('处理账号: %s (%s)' % (row.get('alias') or row.get('openid'), row.get('subdb')))
            if not _enabled(row):
                results.append({'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                                'detail': '账号已在数据库禁用（status.enabled=0）'})
                print('跳过：数据库标记为禁用')
                continue
            if _task_done(row, task):
                results.append({'account': row.get('alias') or row.get('openid'), 'status': 'skip',
                                'detail': '本账号今日已完成'})
                print('跳过：本账号今日已完成')
                continue
            ident = R.current_wechat_identity()
            if ident and ident.get('openid') != row.get('openid'):
                msg = ('当前 PC 微信登录的是 %s...，与目标账号 %s... 不一致；PC 微信无法由程序自动切换。'
                       % ((ident.get('openid') or '')[-6:], (row.get('openid') or '')[-6:]))
                if skip_switch:
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': msg})
                    print('跳过：' + msg)
                    continue
                print(msg)
                ans = _ask('手动切换 PC 微信到该账号后回车重试，或输入 s 跳过', '')
                if ans.strip().lower() == 's':
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': msg})
                    continue
                ident = R.current_wechat_identity()
                if not ident or ident.get('openid') != row.get('openid'):
                    results.append({'account': row.get('alias') or row.get('openid'),
                                    'status': 'skip', 'detail': '微信账号仍未切换，跳过'})
                    print('仍不一致，跳过。')
                    continue
            elif not ident:
                results.append({'account': row.get('alias') or row.get('openid'),
                                'status': 'skip', 'detail': '无法读取当前微信身份（调试器/登录/小程序不可用）'})
                print('跳过：无法读取当前微信身份')
                continue
            result = _run_one(row, task, campus, pace, km)
            results.append(result)
            print('结果: %s' % json.dumps(result, ensure_ascii=False))
            if result.get('status') == 'failed':
                print('该账号失败，继续下一个。')
    finally:
        if not args.no_restore:
            try:
                if original.get('openid'):
                    row = _find(rows, original['openid'])
                    if row:
                        _activate(row)
                        print('已恢复原账号: %s' % (row.get('alias') or row.get('openid')))
            except Exception as e:
                print('恢复原账号失败: %s' % e)
    print('=' * 60)
    print(json.dumps({'task': task, 'results': results}, ensure_ascii=False, indent=1))
    return 0 if all(r.get('status') in ('ok', 'skip') for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())
