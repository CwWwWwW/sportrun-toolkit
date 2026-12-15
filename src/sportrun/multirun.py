#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""多账号遍历：只负责选账号、等待手动切微信、循环调用现有跑步内核。

不实现独立运行内核：健康跑直接调用 runner.do_run，晨跑直接调用 morning.attempt_run。
每个账号执行前等待用户把 PC 微信手动切到目标账号；程序校验身份一致后才调用内核。
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from . import db
from . import errors
from . import runner as R
from .paths import ROOT
from .config import read_json_file

CFG_PATH = ROOT / 'config/sportrun.json'


def _load_cfg():
    try:
        return read_json_file(CFG_PATH)
    except Exception:
        return {}


def _save_cfg(cfg):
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


def _atomic_json(path, data):
    fd, tmp = tempfile.mkstemp(dir=str(Path(path).parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2))
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except Exception:
            pass


def _accounts(group=None):
    if not db.read_snapshot().get('exists'):
        return []
    return db.enumerate_accounts(group)


def _find(rows, key):
    key = (key or '').strip()
    if not key:
        return None
    for row in rows:
        if row.get('openid') == key:
            return row
    for field in ('alias', 'userid'):
        hits = [row for row in rows if row.get(field) == key]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise ValueError('账号标识有歧义(%s): %s' % (field, key))
    return None


def _select(rows):
    print('检测到 %d 个账号:' % len(rows))
    for i, row in enumerate(rows, 1):
        print('  %d) %-18s %-10s %s' % (
            i, row.get('alias') or '(无别名)', row.get('status') or 'active',
            (row.get('openid') or '')[-6:]))
    raw = _ask('遍历哪些账号（序号/别名，逗号分隔；all=全部；回车取消）', '')
    if not raw:
        return []
    if raw.lower() in ('all', '全部', '*'):
        return rows
    out = []
    for part in raw.split(','):
        part = part.strip()
        if not part:
            continue
        row = rows[int(part) - 1] if part.isdigit() and 1 <= int(part) <= len(rows) else _find(rows, part)
        if row and row not in out:
            out.append(row)
    return out


def _ask(prompt, default=''):
    try:
        return input('%s [%s]: ' % (prompt, default)).strip() or default
    except (EOFError, RuntimeError, OSError, KeyboardInterrupt):
        return default


def _set_account(row):
    # 唯一账号切换入口：config + accounts.json + DB active 一次完成
    db.switch_account(row['openid'])
    R.reload_config()
    try:
        from . import privacy
        privacy.harden_config(CFG_PATH)
    except Exception:
        pass


def _load_accounts_raw():
    try:
        apt = ROOT / 'config/accounts.json'
        return json.loads(apt.read_text(encoding='utf-8')) if apt.exists() else None
    except Exception:
        return None


def _restore(snapshot):
    """只恢复账号身份投影；设备/密钥等全局配置保留批次期间的最新值。"""
    snap_cfg = dict(snapshot.get('config') or {})
    current = _load_cfg()
    for key in ('openid', 'userid', 'schoolId'):
        if key in snap_cfg:
            current[key] = snap_cfg[key]
        else:
            current.pop(key, None)
    try:
        _save_cfg(current)
    except Exception:
        pass
    apt = ROOT / 'config/accounts.json'
    accounts = snapshot.get('accounts')
    try:
        if accounts is None:
            # 原始镜像不存在才允许删除；原本存在但读取失败时不得删除用户文件。
            if not snapshot.get('accounts_present') and apt.exists():
                apt.unlink()
        else:
            _atomic_json(apt, accounts)
    except Exception:
        pass
    try:
        R.reload_config()
    except Exception:
        pass
    try:
        openid = current.get('openid') or ''
        if openid and _find(_accounts(), openid):
            db.set_active(openid)
        elif not openid:
            db.clear_active()
        else:
            db.clear_active()
    except Exception:
        pass



def _identity():
    try:
        return R.current_wechat_identity(timeout=15)
    except Exception:
        return None


def _wait_switch(row):
    """等待用户手动把 PC 微信切到目标账号；返回 True/False（False=跳过）。"""
    alias = row.get('alias') or '(无别名)'
    target_tail = (row.get('openid') or '')[-6:]
    interactive = sys.stdin.isatty()
    while True:
        ident = _identity()
        if ident and ident.get('openid') == row.get('openid'):
            return 'ok'
        if not interactive:
            print('无法继续：当前终端不是交互终端，无法等待手动切换微信（可用 --accounts 只选当前账号）。')
            return 'abort'
        if not ident:
            print('无法读取当前微信身份：请登录 PC 微信、打开 SportRun 小程序，并保持 WMPFDebugger 运行。')
        else:
            print('当前微信 %s... 与目标 %s (%s) 不一致。' % ((ident.get('openid') or '')[-6:], alias, target_tail))
        print('请手动把 PC 微信切到该账号（或登录该账号），切换到目标账号后按回车继续。')
        try:
            ans = input('回车=重新检测 / s=跳过 / q=退出批次: ').strip().lower()
        except EOFError:
            return 'abort'
        if ans == 's':
            return 'skip'
        if ans == 'q':
            raise KeyboardInterrupt


def _validate(campus, pace, km):
    if campus not in getattr(R, 'CAMPUS', {}):
        return '未知校区: %s' % campus
    if not (180 <= pace <= 480) or pace % 60 >= 60:
        return '配速超出 3:00-8:00'
    if not (1.5 <= km <= 10):
        return '里程超出 1.5-10 km'
    return ''


def _batch_lock():
    # Windows 用文件锁；其它平台返回无锁句柄（CI/开发机不阻塞单批次）
    if sys.platform != 'win32':
        return object()
    handle = None
    try:
        import msvcrt
        R.WORK.mkdir(parents=True, exist_ok=True)
        handle = open(R.WORK / '.multi.lock', 'a+')
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except Exception:
        try:
            handle.close()
        except Exception:
            pass
        return None


def _batch_unlock(handle):
    if handle is None:
        return
    try:
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    except Exception:
        pass
    try:
        handle.close()
    except Exception:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun multi', description='多账号遍历执行跑步任务（每个账号等待手动切微信）')
    ap.add_argument('mode', nargs='?', choices=['run', 'plan'], default='run')
    ap.add_argument('--task', choices=['health', 'morning'], default='health')
    ap.add_argument('--accounts', default='')
    ap.add_argument('--group', default='', help='只遍历指定逻辑分组')
    ap.add_argument('--campus', default='')
    ap.add_argument('--pace', default='')
    ap.add_argument('--km', type=float, default=0.0)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--yes', action='store_true', help='跳过批次确认；仍会等待手动切换微信')
    ap.add_argument('--no-restore', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)

    try:
        rows = _accounts(args.group or None)
    except ValueError as e:
        print('[multi] %s' % e, file=sys.stderr)
        return 2
    if not rows:
        print('数据库中没有有效账号；请先 sportrun creds sync 或 sportrun account set 录入账号。')
        return errors.EXIT_USAGE
    selected = []
    unknown = []
    if args.accounts:
        if args.accounts.lower() in ('all', '全部', '*'):
            selected = rows
        else:
            try:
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
            except ValueError as e:
                print('[multi] %s' % e, file=sys.stderr)
                return 2
        if unknown:
            print('未知账号: %s' % ', '.join(unknown))
            return 2
    elif args.group:
        selected = rows
    else:
        if args.yes:
            print('非交互模式必须指定 --accounts（all 或别名），或使用 --group')
            return 2
        selected = _select(rows)
    if not selected:
        if not sys.stdin.isatty():
            print('非交互模式必须指定 --accounts（all 或别名）')
            return 2
        print('未选择账号，退出。')
        return 0

    cfg = _load_cfg()
    campus = args.campus or cfg.get('campus_default') or 'shangchuan'
    try:
        mm, ss = str(args.pace or cfg.get('pace') or '6:00').split(':')
        if int(ss) >= 60:
            raise ValueError
        pace = int(mm) * 60 + int(ss)
        km = args.km if args.km else float(cfg.get('km') or 1.52)
    except Exception:
        print('配速/里程格式错误')
        return 2
    err = _validate(campus, pace, km)
    if err:
        print(err)
        return 2

    dry = args.mode == 'plan' or args.dry_run
    print('任务: %s | 校区: %s | 配速: %ds/km | 里程: %skm' % (args.task, campus, pace, km))
    print('账号: %s' % ', '.join(r.get('alias') or r.get('openid') for r in selected))
    if dry:
        for row in selected:
            state = '待执行：需要手动切微信到该账号；重复由服务端反馈判断'
            print('  %-18s -> %s' % (row.get('alias') or row.get('openid'), state))
        print('[plan] 不执行')
        return 0

    from . import morning
    if args.task == 'health' and not R.in_health_window():
        print('当前不在健康跑窗口（周一至五 08:30-21:00），跳过。')
        return 0
    if args.task == 'morning' and not morning.in_morning_window():
        print('当前不在晨跑窗口（周二至五 07:00-08:00），跳过。')
        return 0

    if not args.yes:
        if _ask('确认开始遍历（每个账号会等待手动切微信）？', 'n').lower() not in ('y', 'yes'):
            print('已取消。')
            return 0

    lock = _batch_lock()
    if lock is None:
        print('已有另一个多账号批次在运行，请稍后再试。')
        return errors.EXIT_LOCK
    original = {'config': _load_cfg(), 'accounts': _load_accounts_raw(),
                'accounts_present': (ROOT / 'config/accounts.json').exists()}
    activated = False
    results = []
    aborted = False
    interrupted = False
    try:
        for row in selected:
            alias = row.get('alias') or row.get('openid')
            print('=' * 60)
            print('账号: %s (%s)' % (alias, row.get('status') or 'active'))
            switched = _wait_switch(row)
            if switched == 'skip':
                results.append({'account': alias, 'status': 'skip', 'detail': '用户跳过'})
                continue
            if switched != 'ok':
                results.append({'account': alias, 'status': 'failed', 'detail': '无法切换到目标微信'})
                aborted = True
                print('无法继续：当前终端无法等待手动切换微信，批次中止。')
                break
            try:
                _set_account(row)
                activated = True
            except Exception as e:
                results.append({'account': alias, 'status': 'failed',
                                'detail': '账号上下文切换失败: %s' % e})
                aborted = True
                print('账号上下文切换失败，批次中止: %s' % e, file=sys.stderr)
                break
            try:
                if args.task == 'morning':
                    st, detail = morning.attempt_run(pace, km, campus)
                    if st == 0:
                        status, detail = 'ok', ''
                    elif detail in ('swipe_required', 'out_of_window'):
                        status = 'skip'
                    else:
                        status, detail = 'failed', detail or '晨跑失败'
                else:
                    ok = R.do_run(campus, pace, km, dry=False, wait=False)
                    last = getattr(R, 'LAST_RUN_RESULT', {}) or {}
                    if ok:
                        status, detail = 'ok', ''
                    elif last.get('start_retcode') == '000005':
                        status, detail = 'skip', '服务端提示该时段已完成（000005）'
                    elif last.get('status') == 'device_binding_rejected':
                        status = 'failed'
                        detail = ('服务端设备绑定不符（000017）: %s；'
                                  '未重试、未修改设备档案' % (last.get('retmsg') or ''))
                    elif last.get('status') == 'config_invalid':
                        status = 'failed'
                        detail = '运行配置无效: %s' % (last.get('retmsg') or '')
                    else:
                        status, detail = 'failed', str(last.get('status') or '跑步失败')
            except KeyboardInterrupt:
                raise
            except Exception as e:
                status, detail = 'failed', '运行异常: %s' % e
            results.append({'account': alias, 'status': status, 'detail': detail})
            print('结果: %s' % json.dumps(results[-1], ensure_ascii=False))
    except KeyboardInterrupt:
        print('已中断，恢复原账号...')
        aborted = True
        interrupted = True
    finally:
        if activated and not args.no_restore:
            _restore(original)
            print('已恢复原账号配置')
        _batch_unlock(lock)
    print('=' * 60)
    print(json.dumps({'task': args.task, 'results': results, 'aborted': aborted}, ensure_ascii=False, indent=1))
    if interrupted:
        return errors.EXIT_INTERRUPT
    return 0 if all(r.get('status') in ('ok', 'skip') for r in results) else 1


if __name__ == '__main__':
    sys.exit(main())