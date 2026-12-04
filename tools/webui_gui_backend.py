from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

s = s.replace('import html, json, secrets, sys, urllib.parse, webbrowser',
              'import contextlib, html, io, json, os, secrets, subprocess, sys, threading, time, traceback, urllib.parse, webbrowser')

backend = '''JOBS = {}
JOBS_LOCK = threading.Lock()
LAST_LIVE = {}
ACTION_FUNCS = {}
ACTION_BUTTONS = []


class _JobWriter:
    def __init__(self, job_id):
        self.job_id = job_id

    def write(self, text):
        if not text:
            return
        with JOBS_LOCK:
            job = JOBS.get(self.job_id)
            if job is not None:
                job['output'] = (job['output'] + text)[-80000:]

    def flush(self):
        pass


def _start_job(name, fn, timeout=None):
    job_id = 'job-%d-%s' % (int(time.time() * 1000), secrets.token_hex(3))
    with JOBS_LOCK:
        JOBS[job_id] = {'id': job_id, 'name': name, 'status': 'running', 'output': '',
                        'started': time.time(), 'finished': None, 'result': None}

    def runner():
        writer = _JobWriter(job_id)
        status = 'done'
        result = None
        try:
            with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                result = fn()
        except Exception:
            status = 'failed'
            writer.write('\n[异常]\n' + traceback.format_exc())
        with JOBS_LOCK:
            JOBS[job_id].update(status=status, finished=time.time(), result=result)

    threading.Thread(target=runner, daemon=True).start()
    return job_id


def _fmt(data, limit=6000):
    try:
        return json.dumps(data, ensure_ascii=False, indent=1)[:limit]
    except Exception:
        return str(data)[:limit]


def _api():
    from .api import SportRunAPI
    return SportRunAPI()


def _port_open(port):
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(('127.0.0.1', port)) == 0


def _live_status():
    global LAST_LIVE
    api = _api()
    cfg = load_cfg()
    out = {'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'ok': False}
    try:
        home = api.get_home()
        personal = api.get_personal()
        ts = api.get_time_status()
        line = api.get_run_line('shangchuan', 20)
        out.update({
            'ok': home.get('retcode') == '000000',
            'home': {k: home.get(k) for k in ('retcode', 'retmsg', 'runScore', 'runTarget',
                                              'morningRunTarget', 'dayStartRunStatus')},
            'personal': {k: personal.get(k) for k in ('retcode', 'validCount', 'morningRunCount', 'mileage')},
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'time_status': {k: ts.get(k) for k in ('retcode', 'timeStatus', 'swipeStatus',
                                                   'timeStartRunStatus1')},
            'run_line': {k: line.get(k) for k in ('retcode', 'retmsg', 'detailId', 'lineId')},
            'dangling': line.get('retcode') == '000012',
            'dangling_detail': line.get('detailId'),
            'device_model': cfg.get('model'),
            'keys_present': all(bool(cfg.get(k)) for k in ('datakey', 'linekey', 'schoolkey')),
            'openid_present': bool(cfg.get('openid')),
            'userid_present': bool(cfg.get('userid')),
        })
    except Exception as e:
        out['error'] = str(e)
    LAST_LIVE = out
    print(_fmt(out))
    return out


def _doctor_items():
    from . import doctor
    return doctor.checks()


def act_status_live():
    return _live_status()


def act_doctor():
    items = _doctor_items()
    print('%-6s %-18s %s' % ('状态', '检查项', '详情'))
    for it in items:
        print('%-6s %-18s %s' % (it.get('status', '?'), it.get('name'), it.get('detail')))
        if it.get('hint'):
            print('        -> %s' % it['hint'])
    print('结论：%s' % ('全部就绪' if all(i.get('status') != 'fail' for i in items) else '存在失败项'))
    return {'checks': items}


def act_diagnose_all():
    items = []
    try:
        items.extend(_doctor_items())
    except Exception as e:
        items.append({'name': 'doctor', 'status': 'fail', 'detail': 'doctor 执行失败: %s' % e})

    cfg = load_cfg()
    missing = [k for k in ('datakey', 'linekey', 'schoolkey', 'openid', 'userid') if not cfg.get(k)]
    items.append({'name': '凭据完整性', 'status': 'ok' if not missing else 'fail',
                  'detail': '完整' if not missing else '缺少: %s' % ', '.join(missing),
                  'hint': '点击一键修复或 sportrun bootstrap' if missing else ''})
    try:
        from . import opsec
        issues = opsec.validate_profile(cfg)
        items.append({'name': '设备指纹一致性', 'status': 'ok' if not issues else 'warn',
                      'detail': '一致' if not issues else str(issues), 'hint': '一键修复可自动套用档案' if issues else ''})
    except Exception as e:
        items.append({'name': '设备指纹一致性', 'status': 'warn', 'detail': str(e)})
    try:
        reg = json.loads((ROOT / 'data' / 'sportrun_endpoints.json').read_text(encoding='utf-8'))
        items.append({'name': '接口注册表', 'status': 'ok' if len(reg) >= 80 else 'warn',
                      'detail': '%d 个接口' % len(reg), 'hint': '' if len(reg) >= 80 else 'sportrun bootstrap'})
    except Exception as e:
        items.append({'name': '接口注册表', 'status': 'fail', 'detail': str(e), 'hint': 'sportrun bootstrap'})

    live = _live_status()
    if isinstance(live.get('home'), dict):
        rc = live['home'].get('retcode')
        items.append({'name': 'API 可用性(getHome)', 'status': 'ok' if rc == '000000' else 'fail',
                      'detail': '%s %s' % (rc, live['home'].get('retmsg')),
                      'hint': '' if rc == '000000' else '检查网络/UA/凭据'})
    if isinstance(live.get('run_line'), dict):
        rc = live['run_line'].get('retcode')
        if rc == '000012':
            items.append({'name': '未结束跑步', 'status': 'warn',
                          'detail': '存在残留 detailId=%s' % live.get('dangling_detail'),
                          'hint': '点击一键修复自动清理；若需 code 请先打开 WMPFDebugger + SportRun'})
        else:
            items.append({'name': '未结束跑步', 'status': 'ok', 'detail': '无残留'})
    if isinstance(live.get('personal'), dict):
        items.append({'name': '账号数据', 'status': 'ok',
                      'detail': '有效次数=%s 晨跑=%s 里程=%s' % (
                          live['personal'].get('validCount'), live['personal'].get('morningRunCount'),
                          live['personal'].get('mileage'))})
    debugger = {'62000': _port_open(62000), '9421': _port_open(9421)}
    items.append({'name': 'WMPFDebugger 端口', 'status': 'ok' if all(debugger.values()) else 'warn',
                  'detail': str(debugger),
                  'hint': '' if all(debugger.values()) else '运行 run_gui/start_debugger 或在部署页查看指引'})
    try:
        from . import privacy
        task_txt = privacy.run_text(['schtasks', '/Query', '/TN', 'SportRunAutoMorningRun', '/FO', 'LIST'])
        task_ok = 'Ready' in task_txt or '就绪' in task_txt
        items.append({'name': '计划任务', 'status': 'ok' if task_ok else 'warn',
                      'detail': '晨跑任务就绪' if task_ok else '未检测到计划任务',
                      'hint': '' if task_ok else '以管理员运行 scripts/install_tasks.ps1'})
    except Exception as e:
        items.append({'name': '计划任务', 'status': 'warn', 'detail': str(e)})
    try:
        from . import opsec
        aud = opsec.verify_audit()
        items.append({'name': '审计链', 'status': 'ok' if aud.get('ok') else 'fail',
                      'detail': '事件 %s 条' % aud.get('events'), 'hint': '' if aud.get('ok') else 'sportrun opsec --audit-verify'})
    except Exception as e:
        items.append({'name': '审计链', 'status': 'warn', 'detail': str(e)})

    print('=' * 72)
    print('一键诊断报告 %s' % datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    print('=' * 72)
    fails = 0
    for it in items:
        st = it.get('status', 'warn')
        if st == 'fail':
            fails += 1
        print('[%s] %-22s %s' % ({'ok': 'OK', 'warn': 'WARN', 'fail': 'FAIL'}.get(st, st), it.get('name'), it.get('detail')))
        if it.get('hint'):
            print('      -> %s' % it['hint'])
    print('=' * 72)
    print('结论：%s' % ('全部通过' if fails == 0 else '有 %d 项需要处理，可点击「一键修复」或按提示操作' % fails))
    return {'items': items, 'fails': fails, 'live': live}


def act_fix_all():
    steps = []
    cfg = load_cfg()

    def add(name, status, detail='', hint=''):
        steps.append({'name': name, 'status': status, 'detail': detail, 'hint': hint})
        print('[%s] %-22s %s' % ({'ok': 'OK', 'warn': 'WARN', 'fail': 'FAIL'}.get(status, status), name, detail))
        if hint:
            print('      -> %s' % hint)

    # 1. 默认配置
    changed = []
    for k, v in (('campus_default', 'shangchuan'), ('pace', '6:00'), ('km', 1.52)):
        if not cfg.get(k):
            cfg[k] = v
            changed.append(k)
    if changed:
        save_cfg(cfg)
        add('默认配置补齐', 'ok', '补上: %s' % ', '.join(changed))
    else:
        add('默认配置', 'ok', '完整')

    # 2. 设备指纹
    try:
        from . import opsec
        issues = opsec.validate_profile(cfg)
        if issues:
            res = opsec.apply_profile('xiaomi-m2012k11ac')
            cfg = load_cfg()
            add('设备指纹修复', 'ok', '已套用 Xiaomi M2012K11AC（%s）' % res.get('ok'))
        else:
            add('设备指纹', 'ok', 'brand/model/UA 一致')
    except Exception as e:
        add('设备指纹', 'fail', str(e), '手动运行 sportrun opsec --fix-profile')

    # 3. key
    cfg = load_cfg()
    missing = [k for k in ('datakey', 'linekey', 'schoolkey') if not cfg.get(k)]
    if missing:
        try:
            from . import keys as keys_mod
            keys_mod.main([])
            cfg = load_cfg()
            still = [k for k in ('datakey', 'linekey', 'schoolkey') if not cfg.get(k)]
            add('签名 key 修复', 'ok' if not still else 'warn',
                '已重新提取' if not still else '仍缺少: %s' % ', '.join(still),
                '' if not still else '需要先在本机微信打开一次 SportRun（下载小程序包）')
        except Exception as e:
            add('签名 key 修复', 'warn', str(e), 'sportrun keys / 打开一次小程序')
    else:
        add('签名 key', 'ok', 'datakey/linekey/schoolkey 齐全')

    # 4. 凭据 openid/userid
    cfg = load_cfg()
    if not (cfg.get('openid') and cfg.get('userid')):
        if _port_open(62000):
            try:
                from . import credentials as cred_mod
                cred_mod.main([])
                cfg = load_cfg()
                ok = bool(cfg.get('openid') and cfg.get('userid'))
                add('账号凭据修复', 'ok' if ok else 'warn', '已重新获取' if ok else '仍未获取到',
                    '' if ok else '确认微信已登录、SportRun 已打开后重试')
            except Exception as e:
                add('账号凭据修复', 'warn', str(e), 'sportrun creds（需调试器+小程序）')
        else:
            add('账号凭据', 'warn', '缺少 openid/userid，且 WMPFDebugger 未运行',
                '先打开微信+SportRun，启动 WMPFDebugger 后点此修复，或运行 sportrun creds')
    else:
        add('账号凭据', 'ok', 'openid/userid 存在')

    # 5. 残留跑步
    try:
        api = _api()
        line = api.get_run_line('shangchuan', 20)
        if line.get('retcode') == '000012':
            detail = line.get('detailId')
            code = None
            if _port_open(62000):
                from . import runner
                code = runner.get_wxlogin_code()
            if code:
                from . import runner
                rr = runner.clear_unfinished_run(detail, code)
                add('残留跑步清理', 'ok' if rr.get('retcode') == '000000' else 'warn',
                    'detailId=%s -> %s %s' % (detail, rr.get('retcode'), rr.get('retmsg')),
                    '' if rr.get('retcode') == '000000' else '重试或手动结束')
            else:
                add('残留跑步清理', 'warn', '存在残留 detailId=%s，但取不到 wx.login code' % detail,
                    '打开 WMPFDebugger + SportRun 后重新点击一键修复；或运行 sportrun run --run 自动清理')
        else:
            add('残留跑步', 'ok', '无未结束记录')
    except Exception as e:
        add('残留跑步检查', 'warn', str(e), '检查网络后重试')

    # 6. 权限与日志
    try:
        from . import privacy
        acl = privacy.harden_config(CONFIG)
        scrubbed = privacy.scrub_logs()
        add('配置权限加固', 'ok', str(acl)[:120])
        add('日志脱敏清理', 'ok', '处理 %d 个文件' % len(scrubbed))
    except Exception as e:
        add('权限/日志处理', 'warn', str(e), 'sportrun privacy --harden/--scrub')

    # 7. 任务与审计
    try:
        from . import privacy, opsec
        txt = privacy.run_text(['schtasks', '/Query', '/TN', 'SportRunAutoMorningRun', '/FO', 'LIST'])
        ok = 'Ready' in txt or '就绪' in txt
        add('计划任务', 'ok' if ok else 'warn', '晨跑任务就绪' if ok else '未检测到',
            '' if ok else '运行 scripts/install_tasks.ps1（管理员）')
        aud = opsec.verify_audit()
        add('审计链', 'ok' if aud.get('ok') else 'fail', '事件 %s 条' % aud.get('events'),
            '' if aud.get('ok') else '若确认被外部修改，可删除 work/audit.jsonl 重建')
    except Exception as e:
        add('任务/审计', 'warn', str(e))

    print('=' * 72)
    print('一键修复完成：%d 步，OK=%d WARN=%d FAIL=%d' % (
        len(steps), sum(1 for x in steps if x['status'] == 'ok'),
        sum(1 for x in steps if x['status'] == 'warn'), sum(1 for x in steps if x['status'] == 'fail')))
    print('=' * 72)
    return {'steps': steps}


def act_api_smoke():
    from . import api as api_mod
    cli = api_mod.SportRunAPI()
    ok = api_mod.smoke(cli)
    return {'ok': ok}


def act_run_check():
    from . import runner
    runner.cmd_check('shangchuan')
    return {'ok': True}


def act_run_health():
    from . import runner
    ok = runner.do_run('shangchuan', 360, 1.52, dry=False, wait=False)
    print('健康跑结果: %s' % ok)
    return {'ok': bool(ok)}


def act_morning_watch():
    from . import morning
    rc = morning.main(['--watch'])
    return {'rc': rc}


def act_keys():
    from . import keys as keys_mod
    keys_mod.main([])
    return {}


def act_creds():
    from . import credentials as cred_mod
    cred_mod.main([])
    return {}


def act_bootstrap_check():
    from . import bootstrap
    bootstrap.main(['--check'])
    return {}


def _capture_main(module_name, argv):
    import importlib
    mod = importlib.import_module('sportrun.' + module_name)
    rc = mod.main(argv)
    return {'rc': rc}


def act_privacy_check():
    return _capture_main('privacy', ['--check'])


def act_privacy_harden():
    return _capture_main('privacy', ['--harden'])


def act_privacy_scrub():
    return _capture_main('privacy', ['--scrub'])


def act_opsec_check():
    return _capture_main('opsec', ['--check'])


def act_audit_verify():
    return _capture_main('opsec', ['--audit-verify'])


def act_trace():
    return _capture_main('opsec', ['--trace'])


def act_verify_compare():
    return _capture_main('verify', ['--compare'])


def act_verify_baseline():
    return _capture_main('verify', ['--baseline'])


def act_status_refresh():
    return _live_status()


def _register_actions():
    table = [
        ('diagnose_all', '一键诊断所有已知问题', '检查环境/API/key/账号/任务/残留等全部问题', act_diagnose_all, 'diagnose'),
        ('fix_all', '一键修复', '自动修复残留跑步/设备/权限/日志/凭据/任务等已知问题', act_fix_all, 'fix'),
        ('status_live', '刷新实时数据', '读取账号状态、有效次数、时间窗、残留跑步', act_status_live, 'live'),
        ('run_check', '检查跑步时间窗', 'sportrun run --check', act_run_check, 'runcheck'),
        ('run_health', '立即开始健康跑', 'sportrun run --run（约 8 分钟，需要调试器+小程序）', act_run_health, 'health'),
        ('morning_watch', '晨跑值守', 'sportrun morning --watch（需现场刷卡）', act_morning_watch, 'morning'),
        ('api_smoke', 'API 只读自检', 'sportrun api --smoke（34 个接口）', act_api_smoke, 'smoke'),
        ('doctor', '兼容性体检', 'sportrun doctor', act_doctor, 'doctor'),
        ('keys', '重新提取签名 key', 'sportrun keys', act_keys, 'keys'),
        ('creds', '重新获取 openid/userid', 'sportrun creds（需要调试器+小程序）', act_creds, 'creds'),
        ('bootstrap_check', '环境重建检查', 'sportrun bootstrap --check', act_bootstrap_check, 'bootstrap'),
        ('verify_compare', '跑前跑后次数对比', 'sportrun verify --compare', act_verify_compare, 'verify'),
        ('verify_baseline', '记录当前基线', 'sportrun verify --baseline', act_verify_baseline, 'baseline'),
        ('privacy_check', '隐私痕迹检查', 'sportrun privacy --check', act_privacy_check, 'privacy'),
        ('privacy_harden', '配置权限加固', 'sportrun privacy --harden', act_privacy_harden, 'harden'),
        ('privacy_scrub', '日志脱敏清理', 'sportrun privacy --scrub', act_privacy_scrub, 'scrub'),
        ('opsec_check', '指纹一致性检查', 'sportrun opsec --check', act_opsec_check, 'opsec'),
        ('audit_verify', '审计链校验', 'sportrun opsec --audit-verify', act_audit_verify, 'audit'),
        ('trace', '服务端可见指纹', 'sportrun opsec --trace', act_trace, 'trace'),
    ]
    for item in table:
        ACTION_FUNCS[item[0]] = item[3]
        ACTION_BUTTONS.append(item)


_register_actions()


def ui_status():
    cfg = load_cfg()
    status = {
        'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'config': {
            'openid': cfg.get('openid', ''), 'userid': cfg.get('userid', ''),
            'brand': cfg.get('brand', ''), 'model': cfg.get('model', ''),
            'campus_default': cfg.get('campus_default', ''), 'pace': cfg.get('pace', ''),
            'km': cfg.get('km', ''), 'keys_present': all(bool(cfg.get(k)) for k in ('datakey', 'linekey', 'schoolkey')),
            'creds_present': bool(cfg.get('openid') and cfg.get('userid')),
        },
        'debugger': {'62000': _port_open(62000), '9421': _port_open(9421)},
        'audit': {},
        'last_live': LAST_LIVE,
        'jobs': [],
    }
    try:
        from . import opsec
        status['audit'] = opsec.verify_audit()
    except Exception:
        pass
    with JOBS_LOCK:
        jobs = sorted(JOBS.values(), key=lambda j: j.get('started') or 0, reverse=True)[:8]
        status['jobs'] = [{k: j.get(k) for k in ('id', 'name', 'status', 'started', 'finished')} for j in jobs]
    return status


def render_repair_buttons():
    groups = {
        '核心': ['diagnose_all', 'fix_all', 'status_live'],
        '跑步': ['run_check', 'run_health', 'morning_watch', 'verify_compare', 'verify_baseline'],
        '环境/API': ['doctor', 'api_smoke', 'bootstrap_check', 'keys', 'creds'],
        '安全/痕迹': ['privacy_check', 'privacy_harden', 'privacy_scrub', 'opsec_check', 'audit_verify', 'trace'],
    }
    by_id = {x[0]: x for x in ACTION_BUTTONS}
    out = []
    for group, ids in groups.items():
        out.append('<h3>%s</h3><div class="btn-grid">' % html.escape(group))
        for aid in ids:
            label = by_id[aid][1]
            desc = by_id[aid][2]
            cls = 'primary' if aid in ('diagnose_all', 'fix_all') else ''
            out.append('<div class="btn-item"><button class="action-btn %s" data-action="%s">%s</button>'
                       '<span class="btn-state" id="state-%s"></span><div class="btn-desc">%s</div></div>' % (
                           cls, aid, html.escape(label), aid, html.escape(desc)))
        out.append('</div>')
    return '\n'.join(out)


def render_status_grid():
    rows = [
        ('配置/凭据', 'st-config'), ('账号 openid/userid', 'st-identity'), ('签名 key', 'st-keys'),
        ('设备型号', 'st-device'), ('WMPFDebugger', 'st-debugger'), ('审计链', 'st-audit'),
        ('实时数据', 'st-live'), ('运行任务', 'st-jobs'),
    ]
    return '<table><tr><th>项目</th><th>实时状态</th></tr>' + ''.join(
        '<tr><td>%s</td><td id="%s" class="muted">加载中…</td></tr>' % (html.escape(name), sid) for name, sid in rows) + '</table>'
'''
anchor = 'class Handler(BaseHTTPRequestHandler):'
assert anchor in s
s = s.replace(anchor, backend + '\n\n' + anchor, 1)

# render_fields with filter
s = s.replace('''def render_fields(cfg):
    out = []
    for group, fields in FIELD_GROUPS:''', '''def render_fields(cfg, groups=None):
    out = []
    for group, fields in (groups or FIELD_GROUPS):''')
p.write_text(s, encoding='utf-8')
print('backend inserted')
