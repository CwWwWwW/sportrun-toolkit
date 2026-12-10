#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sportrun 一键自动模式：一个命令完成日常全部操作。

日常只需要：
    sportrun

逻辑（全自动、无需参数）：
    1. 读取 config/sportrun.json 的默认校区/配速/里程；
    2. 判断当前时间窗：
       - 晨跑窗口（周二至周五 07:00-08:00）→ 立即进入晨跑流程；
       - 健康跑窗口（周一至周五 08:30-21:00）→ 立即执行健康跑；
       - 其他时间 → 自动等待下一个窗口（Ctrl+C 可退出）；
    3. 自动应用全部隐身措施：日志脱敏、配置 ACL、设备指纹一致性校验、审计链；
    4. 跑完自动核对结果并写审计事件。

其他入口（首次使用/排障用）：
    sportrun init     首次配置向导（只问 1-2 个问题）
    sportrun status   查看当前状态/下个窗口/次数
    sportrun guide    完整使用引导
"""
import argparse, json, sys, time
from datetime import datetime, timedelta

from . import runner as R
from . import privacy, opsec
from . import config as cfgmod

MORNING_WINDOW = ((7, 0), (8, 0))
HEALTH_WINDOW = ((8, 30), (21, 0))


def _hm(dt):
    return (dt.hour, dt.minute)


def _at(day, hm):
    return datetime(day.year, day.month, day.day, hm[0], hm[1], 0, 0)


def window_state(dt=None):
    """返回 (kind, start_dt)。kind: morning_now / health_now / wait_morning / wait_health。"""
    dt = dt or datetime.now()
    wd = dt.weekday()
    if 1 <= wd <= 4 and MORNING_WINDOW[0] <= _hm(dt) < MORNING_WINDOW[1]:
        return 'morning_now', dt
    if wd <= 4 and HEALTH_WINDOW[0] <= _hm(dt) < HEALTH_WINDOW[1]:
        return 'health_now', dt
    cands = []
    for i in range(0, 9):
        day = (dt + timedelta(days=i)).date()
        wd2 = day.weekday()
        if 1 <= wd2 <= 4:
            s = _at(day, MORNING_WINDOW[0])
            if s > dt:
                cands.append(('wait_morning', s))
        if wd2 <= 4:
            s = _at(day, HEALTH_WINDOW[0])
            if s > dt:
                cands.append(('wait_health', s))
    if not cands:
        return 'wait_health', dt + timedelta(days=1)
    cands.sort(key=lambda x: x[1])
    return cands[0]


def parse_pace(text):
    try:
        mm, ss = str(text).split(':')
        return int(mm) * 60 + int(ss)
    except Exception:
        return 360


def preflight():
    """隐身/一致性措施：配置限权、指纹校验（可自动修复）、审计链校验。"""
    cfg = cfgmod.load()
    actions = []
    try:
        actions.append(('acl', privacy.harden_config()))
    except Exception as e:
        actions.append(('acl', 'failed: %s' % e))
    issues = opsec.validate_profile(cfg)
    if issues:
        try:
            res = opsec.apply_profile()
            actions.append(('profile_fix', res))
            cfg = cfgmod.load()
            issues = opsec.validate_profile(cfg)
        except Exception as e:
            actions.append(('profile_fix', 'failed: %s' % e))
    return {'config': cfg, 'privacy_actions': actions, 'profile_issues': issues, 'audit': opsec.verify_audit()}


def _banner(state, cfg, mask=False):
    ident_ok = all(bool(cfg.get(k)) for k in ('datakey', 'linekey', 'openid', 'userid'))
    print('=' * 62)
    print('SportRun 自动模式（交互界面内输入 auto；也可一次运行 sportrun auto）')
    if mask:
        print('  账号: %s / %s' % (privacy.mask_text(str(cfg.get('openid', ''))),
                                   privacy.mask_text(str(cfg.get('userid', '')))))
    else:
        print('  账号: %s / %s' % (cfg.get('openid', ''), cfg.get('userid', '')))
    print('  凭据: %s | 校区: %s | 配速: %s/km | 里程: %s km' % (
        'OK' if ident_ok else '缺少',
        cfg.get('campus_default', 'shangchuan'), cfg.get('pace', '6:00'), cfg.get('km', 1.52)))
    kind, start = state
    label = {'morning_now': '晨跑窗口（立即执行）',
             'health_now': '健康跑窗口（立即执行）',
             'wait_morning': '等待晨跑窗口 %s' % start.strftime('%m-%d %H:%M'),
             'wait_health': '等待健康跑窗口 %s' % start.strftime('%m-%d %H:%M')}[kind]
    print('  当前: %s' % label)
    print('  隐身: 日志脱敏 / 配置限权 / 指纹一致性 / 审计链 已自动启用')
    print('=' * 62)
    return ident_ok


def wait_until(target, chunk=300):
    while True:
        remain = (target - datetime.now()).total_seconds()
        if remain <= 0:
            return True
        print('  距离目标时间还有 %d 分钟（Ctrl+C 可退出）...' % max(1, int(remain // 60)))
        time.sleep(min(chunk, remain))


def run_auto(opts):
    cfg = cfgmod.load()
    campus = opts.campus or cfg.get('campus_default') or 'shangchuan'
    pace_s = parse_pace(opts.pace or cfg.get('pace') or '6:00')
    try:
        km = float(opts.km if opts.km is not None else (cfg.get('km') or 1.52))
    except (TypeError, ValueError):
        print('里程配置无效（应为数字，>=1.5）: %r' % (opts.km if opts.km is not None else cfg.get('km')))
        return 2
    if not (1.5 <= km <= 10):
        print('里程超出范围 1.5-10 km: %s' % km)
        return 2
    state = window_state()
    banner_ok = _banner(state, cfg, mask=True) if getattr(opts, 'mask', False) else _banner(state, cfg)
    if not banner_ok:
        print('请先完成初始化: sportrun init')
        return 2
    if opts.dry_run:
        print(json.dumps({'plan': state[0], 'start': state[1].isoformat(), 'campus': campus,
                          'pace_s_per_km': pace_s, 'km': km, 'dry_run': True}, ensure_ascii=False, indent=1))
        return 0
    kind, start = state
    if kind.startswith('wait_') and not opts.now:
        remain = (start - datetime.now()).total_seconds()
        if not (opts.wait or remain <= 3600):
            print('下个窗口: %s（约 %.1f 小时后）' % (start.strftime('%m-%d %H:%M'), remain / 3600.0))
            print('查看状态: sportrun status')
            print('立即开始值守等待: sportrun --wait')
            print('日常全自动: 由计划任务在窗口前自动启动（06:58 / 09:05）')
            return 0
    pf = preflight()
    if pf['profile_issues']:
        print('  [警告] 设备指纹不一致: %s' % pf['profile_issues'])
    if not pf['audit'].get('ok', True):
        print('  [警告] 审计链校验失败，请运行 sportrun opsec --audit-verify')
    if kind.startswith('wait_') and not opts.now:
        print('等待到 %s ...（Ctrl+C 可退出）' % start.strftime('%Y-%m-%d %H:%M'))
        try:
            wait_until(start)
        except KeyboardInterrupt:
            print('已取消等待。')
            return 130
        kind, start = window_state()
    if kind == 'wait_morning':
        kind = 'morning_now'
    elif kind == 'wait_health':
        kind = 'health_now'
    t0 = time.time()
    if kind == 'morning_now':
        from . import morning
        rc = morning.main(['--now' if opts.now else '--watch'])
    else:
        try:
            ok = R.do_run(campus, pace_s, km, dry=False, wait=(not opts.now))
        except Exception as e:
            print('健康跑执行异常: %s' % e)
            ok = False
        rc = 0 if ok else 1
    try:
        opsec.audit_event('auto', {'kind': kind, 'campus': campus, 'rc': rc,
                                   'elapsed': round(time.time() - t0)})
    except Exception:
        pass
    try:
        privacy.scrub_logs()
    except Exception:
        pass
    print('本次自动流程结束: %s (rc=%s, 用时 %.0fs)' % (kind, rc, time.time() - t0))
    print('查看状态: sportrun status    查看结果: sportrun verify --compare')
    return rc


def status(opts):
    cfg = cfgmod.load()
    kind, start = window_state()
    info = {
        'time': datetime.now().isoformat(timespec='seconds'),
        'window': kind,
        'next_window': start.isoformat(timespec='minutes'),
        'config': {
            'openid': privacy.mask_text(str(cfg.get('openid', ''))) if getattr(opts, 'mask', False) else cfg.get('openid', ''),
            'userid': privacy.mask_text(str(cfg.get('userid', ''))) if getattr(opts, 'mask', False) else cfg.get('userid', ''),
            'keys_present': all(bool(cfg.get(k)) for k in ('datakey', 'linekey')),
            'campus_default': cfg.get('campus_default'),
            'pace': cfg.get('pace'),
            'km': cfg.get('km'),
        },
        'profile_issues': opsec.validate_profile(cfg),
        'audit': opsec.verify_audit(),
    }
    if not getattr(opts, 'offline', False):
        try:
            home = R.get_home()
            info['home'] = {k: home.get(k) for k in ('retcode', 'runScore', 'runTarget',
                                                     'morningRunTarget', 'dayStartRunStatus')}
            personal = R.get_personal()
            info['personal'] = {k: personal.get(k) for k in ('retcode', 'validCount',
                                                             'morningRunCount', 'mileage')}
        except Exception as e:
            info['online_error'] = str(e)
    print(json.dumps(info, ensure_ascii=False, indent=1))
    return 0


GUIDE = '''==================== SportRun 一键工具使用引导 ====================

一、首次使用（只做一次）
  1. 安装依赖:      python -m pip install -e .
  2. 进入界面:      sportrun
  3. 配置向导:      init
     （会检查凭据是否齐全；缺 key 用 sportrun bootstrap，缺 openid 用 sportrun creds）
  3. 自检:          sportrun status
     （看到 凭据 OK / 校区正确 / 审计链 ok 即可）

二、日常使用
      sportrun          进入交互界面（之后命令不带 sportrun 前缀）
      auto              自动判断现在该干什么；也可直接 sportrun auto
  它会自动判断现在该干什么：
    - 周二至周五 07:00-08:00  晨跑流程（若还没刷卡会等你刷，检测到放行立刻开跑）
    - 周一至周五 08:30-21:00  健康跑，自动完成 1.5km 并提交
    - 其他时间                自动等到下一个窗口，再执行
  全程自动：日志脱敏、配置限权、指纹一致性校验、审计链记录、跑完自动核对。

三、晨跑日需要你配合的一件事
  07:00-07:30 到上川路校区田径场入口，用校园卡在值班教师手持机上刷一次卡；
  刷卡后 30 分钟内脚本会自动完成 1.5km 晨跑。你只刷卡，不用跑、不用操作电脑。

四、查看状态 / 结果
      status              当前窗口、账号进度、审计链状态
      verify --compare    对比跑前跑后有效次数（+1 表示成功）
      api --smoke         接口自检（排障用）

五、常见问题
  - 显示"缺少凭据":     bootstrap   （一键重建环境/key/凭据）
  - 提示 000016 环境异常: opsec --check  检查 UA 是否为 android
  - 提示 000012 有未结束跑步: 等 10 分钟后重试，脚本会自动处理残留记录
  - 晨跑 startRun 被拒:  确认 07:00-07:45 已刷卡；脚本会每分钟重试到 07:45
  - 想看服务端能看到什么: opsec --trace

六、隐身 / 安全（默认全开，无需参数）
  - 日志自动脱敏（openid/userid/sign/key 打码）、2MB 轮转、可 privacy --scrub
  - 配置 ACL 仅当前用户可读；privacy --harden
  - 设备指纹一致性：opsec --check；一键统一: opsec --fix-profile
  - 审计链: opsec --audit-verify（防篡改的测试记录）
  - 清理痕迹/卸载: opsec --purge；scripts/uninstall.ps1

七、边界（必须知道）
  服务端请求日志、微信登录记录、跑步记录、校园卡刷卡记录由对方/学校持有，
  客户端无法也不应删除或混淆；本工具做的是本机痕迹最小化 + 请求一致 + 如实报告。
===================================================================
'''

def guide():
    print(GUIDE)
    return 0


def init_wizard(opts):
    print('===== SportRun 初始化向导（只需回答 1-2 个问题）=====')
    cfg = cfgmod.load()
    missing = [k for k in ('datakey', 'linekey', 'openid', 'userid') if not cfg.get(k)]
    if missing:
        print('当前缺少: %s' % ', '.join(missing))
        print('请先运行以下之一，再回来执行 sportrun init:')
        print('  sportrun bootstrap   # 一键重建（推荐）')
        print('  sportrun keys        # 只补签名 key')
        print('  sportrun creds       # 只补 openid/userid')
        return 1
    default_campus = cfg.get('campus_default') or 'shangchuan'
    if opts.yes:
        campus = opts.campus or default_campus
        pace = opts.pace or cfg.get('pace') or '6:00'
        km = opts.km if opts.km is not None else (cfg.get('km') or 1.52)
    else:
        try:
            campus = input('校区 [默认 %s，可选 shangchuan/wenxiang]: ' % default_campus).strip() or default_campus
            pace = input('配速 [默认 %s]: ' % (cfg.get('pace') or '6:00')).strip() or (cfg.get('pace') or '6:00')
            km = input('里程 [默认 %s]: ' % (cfg.get('km') or 1.52)).strip() or (cfg.get('km') or 1.52)
        except (EOFError, OSError, RuntimeError):
            campus, pace, km = default_campus, cfg.get('pace') or '6:00', cfg.get('km') or 1.52
    if campus not in getattr(R, 'CAMPUS', {}):
        print('未知校区: %s' % campus)
        return 2
    try:
        pm, ps = str(pace).split(':')
        pace_s = int(pm) * 60 + int(ps)
        if int(ps) >= 60 or not (180 <= pace_s <= 480):
            raise ValueError
    except Exception:
        print('配速无效，应为 3:00-8:00 之间的 MM:SS')
        return 2
    cfg['campus_default'] = campus
    cfg['pace'] = pace
    try:
        km_val = float(km)
    except (TypeError, ValueError):
        print('里程无效: %r' % (km,))
        return 2
    if not (1.5 <= km_val <= 10):
        print('里程超出范围 1.5-10 km: %s' % km_val)
        return 2
    cfg['km'] = km_val
    cfg['stealth'] = True
    cfgmod.save(cfg)
    print('已保存配置: %s' % cfgmod.CONFIG_PATH)
    print('配置加固:', privacy.harden_config())
    issues = opsec.validate_profile(cfg)
    if issues:
        print('指纹不一致，自动统一: %s' % opsec.apply_profile())
    print('审计链:', opsec.verify_audit())
    if opts.install_tasks:
        script = cfgmod.ROOT / 'scripts/install_tasks.ps1'
        if script.exists():
            print('计划任务:', privacy.run_text(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)], timeout=120)[:500])
    print()
    print('初始化完成。以后启动 sportrun 进入界面，输入 auto 即可自动执行；也可一次运行 sportrun auto。')
    print('完整说明: sportrun guide（界面内直接输入 guide）')
    return 0


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    sub = raw[0] if raw and raw[0] in ('auto', 'init', 'status', 'guide') else 'auto'
    ap = argparse.ArgumentParser(prog='sportrun ' + sub, description='sportrun 自动模式 / 初始化 / 状态 / 引导')
    ap.add_argument('command', nargs='?', default='auto', choices=['auto', 'init', 'status', 'guide'])
    ap.add_argument('--campus', default=None)
    ap.add_argument('--pace', default=None)
    ap.add_argument('--km', type=float, default=None)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--now', action='store_true', help='不等待，立即尝试当前窗口')
    ap.add_argument('--wait', action='store_true', help='窗口还远也开始值守等待（默认只在 1 小时内自动等待）')
    ap.add_argument('--yes', action='store_true', help='init 时全部用默认值，不交互')
    ap.add_argument('--install-tasks', action='store_true', help='init 时安装计划任务')
    ap.add_argument('--offline', action='store_true', help='status 不联网')
    ap.add_argument('--mask', action='store_true', help='打码显示 status/auto 的账号 openid/userid（默认完整）')
    args = ap.parse_args(raw)
    if args.command == 'guide':
        return guide()
    if args.command == 'init':
        return init_wizard(args)
    if args.command == 'status':
        return status(args)
    return run_auto(args)


if __name__ == '__main__':
    sys.exit(main())