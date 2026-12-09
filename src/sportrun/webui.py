#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地网页版个人配置/账号管理界面（127.0.0.1，仅本机可访问）。

特点：
- 所有配置项与账号信息**完整显示**，不做隐藏（本机私密页面）；
- 账号切换有完整引导与风险提示，支持行内切换/添加/删除/最近记录；
- 内置 10 个真实设备机型档案，一键统 brand/model/UA；
- 保存后自动收紧配置 ACL 并写审计链。
"""
import contextlib, ctypes, html, json, os, secrets, sys, tempfile, threading, time, traceback, urllib.parse, webbrowser
from datetime import datetime
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .paths import ROOT

_REAL_STDERR = sys.stderr
CONFIG = ROOT / 'config/sportrun.json'
ACCOUNTS = ROOT / 'config/accounts.json'
AUDIT = ROOT / 'work/audit.jsonl'
LOCAL_STATE = ROOT / 'work/sportrun_state.json'

FIELD_GROUPS = [
    ('账号', [
        ('openid', 'openid', 'text', False, '微信身份 ID；完整显示。换号请用下方“账号切换”区域', None),
        ('userid', 'userid', 'text', False, '服务端用户 ID；完整显示', None),
        ('schoolId', 'schoolId', 'text', False, '学校编号（立信 SH001005）', None),
        ('campus_default', '默认校区', 'select', False, '日常一键运行使用哪个校区', ['shangchuan', 'wenxiang']),
    ]),
    ('签名凭据', [
        ('api', '服务端地址', 'text', False, '默认 https://go.sportoa.com', None),
        ('datakey', 'datakey（主签名）', 'text', False, '多数写接口签名；小程序更新后可用 sportrun keys 重新提取', None),
        ('linekey', 'linekey（跑道）', 'text', False, 'getSchoolRunLine/校园跑签名', None),
        ('schoolkey', 'schoolkey（校园跑）', 'text', False, 'stopSchoolRun 等校园跑接口签名', None),
    ]),
    ('设备与环境', [
        ('brand', '品牌', 'text', False, '必须与 UA 中的机型一致', None),
        ('model', '型号', 'text', False, '例如 M2012K11AC；建议用下方机型档案一键设置', None),
        ('ua', 'User-Agent', 'textarea', False, '必须包含 MiniProgramEnv/android', None),
        ('proxies', '代理', 'text', False, 'JSON（如 {"https":"http://127.0.0.1:7897"}），留空=直连', None),
    ]),
    ('跑步默认', [
        ('pace', '配速（min/km）', 'text', False, '例如 6:00；男生需 3:00-8:00', None),
        ('km', '单次里程（km）', 'text', False, '默认 1.52（>=1.5 才有效）', None),
    ]),
    ('安全与隐身', [
        ('stealth', '隐身模式', 'checkbox', False, '默认开启：日志脱敏/配置限权/指纹一致性/审计链', None),
    ]),
    ('校区坐标（上川路 SH00100502）', [
        ('campus.shangchuan.areaNo', '校区编号', 'text', False, '上川路校区编号', None),
        ('campus.shangchuan.latitude', '纬度', 'text', False, '起跑点纬度', None),
        ('campus.shangchuan.longitude', '经度', 'text', False, '起跑点经度', None),
    ]),
    ('校区坐标（文翔路 SH00100501）', [
        ('campus.wenxiang.areaNo', '校区编号', 'text', False, '文翔路校区编号', None),
        ('campus.wenxiang.latitude', '纬度', 'text', False, '起跑点纬度', None),
        ('campus.wenxiang.longitude', '经度', 'text', False, '起跑点经度', None),
    ]),
]


CFG_LOCK = threading.RLock()
ACCOUNTS_LOCK = threading.RLock()


def _atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.tmp-', suffix='.json')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except Exception:
            pass


def load_cfg():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except Exception as e:
        raise RuntimeError('配置文件损坏（%s）：%s；请从备份恢复或重新填写配置' % (CONFIG, e))


def save_cfg(cfg):
    with CFG_LOCK:
        _atomic_write(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2))


def load_accounts():
    try:
        return json.loads(ACCOUNTS.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {'active': '', 'accounts': {}}
    except Exception as e:
        raise RuntimeError('账号文件损坏（%s）：%s' % (ACCOUNTS, e))


def save_accounts(data):
    with ACCOUNTS_LOCK:
        _atomic_write(ACCOUNTS, json.dumps(data, ensure_ascii=False, indent=2))


def get_nested(cfg, dotted, default=''):
    cur = cfg
    for part in dotted.split('.'):
        if not isinstance(cur, dict) or part not in cur:
            return default
        cur = cur[part]
    return cur


def set_nested(cfg, dotted, value):
    parts = dotted.split('.')
    cur = cfg
    for part in parts[:-1]:
        if not isinstance(cur.get(part), dict):
            cur[part] = {}
        cur = cur[part]
    cur[parts[-1]] = value


def display_value(key, raw, kind):
    """完整显示，不做隐藏/打码。"""
    if kind == 'checkbox':
        return '开启' if raw else '关闭'
    if isinstance(raw, (dict, list)):
        return html.escape(json.dumps(raw, ensure_ascii=False))
    return html.escape(str(raw if raw not in (None, '') else '未设置'))


def render_fields(cfg, groups=None):
    out = []
    for group, fields in (groups or FIELD_GROUPS):
        out.append('<section class="card"><h2>%s</h2><table>' % html.escape(group))
        out.append('<tr><th>项目</th><th>当前值（完整显示）</th><th>修改</th><th>说明</th></tr>')
        for key, label, kind, secret, help_text, options in fields:
            raw = get_nested(cfg, key)
            shown = display_value(key, raw, kind)
            if kind == 'textarea':
                control = '<textarea name="%s" rows="3">%s</textarea>' % (key, html.escape(str(raw or '')))
            elif kind == 'checkbox':
                checked = 'checked' if raw else ''
                control = '<input type="checkbox" name="%s" value="1" %s>' % (key, checked)
            elif kind == 'select':
                opts = ''.join('<option value="%s" %s>%s</option>' % (
                    html.escape(str(o)), 'selected' if str(raw) == str(o) else '', html.escape(str(o))) for o in (options or []))
                control = '<select name="%s">%s</select>' % (key, opts)
            else:
                if isinstance(raw, (dict, list)):
                    fill = json.dumps(raw, ensure_ascii=False)
                else:
                    fill = '' if raw is None else str(raw)
                control = '<input type="text" name="%s" value="%s" placeholder="留空=不修改">' % (
                    key, html.escape(fill))
            out.append('<tr><td class="k">%s</td><td class="v full">%s</td><td>%s</td><td class="h">%s</td></tr>' % (
                html.escape(label), shown, control, html.escape(help_text)))
        out.append('</table></section>')
    return '\n'.join(out)


def render_extra(cfg):
    covered = {f[0].split('.')[0] for _, fields in FIELD_GROUPS for f in fields}
    rest = {k: v for k, v in cfg.items() if k not in covered}
    if not rest:
        return '<p class="muted">没有其他配置项。</p>'
    rows = ''.join('<tr><td>%s</td><td class="full">%s</td></tr>' % (
        html.escape(str(k)), html.escape(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)))
        for k, v in sorted(rest.items()))
    return '<table><tr><th>配置项</th><th>完整值</th></tr>%s</table>' % rows


def render_current_account():
    cfg = load_cfg()
    return ('<div class="current"><div class="big">%s</div><div class="sub">userid: %s ｜ 学校: %s ｜ 默认校区: %s</div>'
            '<div class="muted small">所有 run / verify / morning 命令都会以这个身份执行。切换后请用 sportrun status 复核。</div></div>') % (
        html.escape(str(cfg.get('openid', '未设置'))), html.escape(str(cfg.get('userid', '未设置'))),
        html.escape(str(cfg.get('schoolId', ''))), html.escape(str(cfg.get('campus_default', ''))))


def render_accounts(csrf):
    data = load_accounts()
    active = data.get('active') or ''
    rows = []
    for name, acc in (data.get('accounts') or {}).items():
        is_active = name == active
        safe_name = html.escape(name)
        rows.append(
            '<tr class="%s"><td><b>%s</b>%s</td><td class="full">%s</td><td class="full">%s</td>'
            '<td><form method="post" action="/account/use" class="inline">'
            '<input type="hidden" name="csrf" value="%s">'
            '<input type="hidden" name="name" value="%s">'
            '<button>切换</button></form></td>'
            '<td><form method="post" action="/account/delete" class="inline del-account" data-name="%s">'
            '<input type="hidden" name="csrf" value="%s">'
            '<input type="hidden" name="name" value="%s">'
            '<button class="danger">删除</button></form></td></tr>' % (
                'active' if is_active else '', safe_name, '（当前）' if is_active else '',
                html.escape(str(acc.get('openid', ''))), html.escape(str(acc.get('userid', ''))),
                csrf, safe_name, safe_name, csrf, safe_name))
    if not rows:
        rows.append('<tr><td colspan="5" class="muted">暂无已保存账号；当前身份来自上方 config 里的 openid/userid。</td></tr>')
    opts = ''.join('<option value="%s">%s</option>' % (html.escape(n), html.escape(n))
                   for n in (data.get('accounts') or {}))
    use_form = ('<form method="post" action="/account/use" class="row">'
                '<input type="hidden" name="csrf" value="%s">%s'
                '<button>切换到选中账号</button></form>') % (csrf, opts)
    table = ('<table><tr><th>名称</th><th>openid（完整）</th><th>userid（完整）</th><th>操作</th><th>删除</th></tr>%s</table>'
             % ('\n'.join(rows)))
    return table + use_form


def render_profile_table():
    try:
        from . import opsec
        presets = opsec.PROFILE_PRESETS
    except Exception:
        presets = []
    rows = ''.join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
        html.escape(p['name']), html.escape(p['brand']), html.escape(p['model']), html.escape(p['os'])) for p in presets)
    opts = ''.join('<option value="%s">%s（%s %s）</option>' % (
        html.escape(p['name']), html.escape(p['name']), html.escape(p['brand']), html.escape(p['model'])) for p in presets)
    return ('<table><tr><th>档案</th><th>品牌</th><th>型号</th><th>系统</th></tr>%s</table>'
            '<form method="post" action="/profile" class="row"><select name="preset">%s</select>'
            '<button class="ghost">套用（brand/model/UA 一键一致）</button></form>') % (rows, opts)


def render_recent():
    events = []
    try:
        if AUDIT.exists():
            for line in AUDIT.read_text(encoding='utf-8').splitlines()[-200:]:
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if str(ev.get('kind', '')).startswith(('account_', 'web_save', 'web_profile')):
                    events.append(ev)
    except Exception:
        pass
    events = events[-8:][::-1]
    if not events:
        return '<p class="muted">暂无切换/保存记录。</p>'
    rows = ''.join('<tr><td>%s</td><td>%s</td><td class="full">%s</td></tr>' % (
        html.escape(str(e.get('ts', ''))), html.escape(str(e.get('kind', ''))),
        html.escape(json.dumps(e.get('detail', {}), ensure_ascii=False)[:300])) for e in events)
    return '<table><tr><th>时间</th><th>事件</th><th>详情</th></tr>%s</table>' % rows


GUIDE = '''<ol class="guide">
<li><b>看清当前账号</b>：上方“当前生效账号”显示完整 openid / userid；所有命令都以它为身份。</li>
<li><b>方式一：切换到已保存账号</b>：在“多账号管理”表格里点对应行【切换】，或下拉选择后点【切换到选中账号】。
切换会立即改写 config/sportrun.json 的 openid/userid，并记录审计事件。</li>
<li><b>方式二：添加新账号</b>：填写“别名 + openid + userid”，点【添加并切换】；
别名仅用于本机区分（如 test-a），不会上传。</li>
<li><b>方式三：自动获取当前 PC 微信账号</b>：命令行执行 <code>sportrun creds</code>
（需要 WMPFDebugger 运行且小程序已打开），会自动换取 openid/userid。</li>
<li><b>切换后复核</b>：执行 <code>sportrun status</code>，或刷新本页看“当前生效账号”是否变化；
再跑 <code>sportrun verify --baseline</code> 确认次数属于该账号。</li>
<li><b>注意事项</b>：一个账号只能用于本人有权限的测试；切错账号会把跑步记录写到别人名下；
切回原账号：点列表里的【切换】或运行 <code>sportrun account use 别名</code>。</li>
</ol>'''


def _proxy_help():
    try:
        from .proxy_help import render as _render_proxy_help
        return _render_proxy_help()
    except Exception as e:
        return '<p class="muted">代理说明渲染失败: %s</p>' % html.escape(str(e))


def _server_view(cfg):
    try:
        from .server_view import render_server_view
        return render_server_view(cfg)
    except Exception as e:
        return '<p class="muted">服务端可见信息渲染失败: %s</p>' % html.escape(str(e))


def render_page(csrf, message=''):
    cfg = load_cfg()
    banner = '<div class="flash">%s</div>' % html.escape(message) if message else ''
    page = PAGE
    for key, val in (
            ('{{csrf}}', csrf),
            ('{{message}}', banner),
            ('{{fields_account}}', render_fields(cfg, [g for g in FIELD_GROUPS if g[0] in ('账号', '签名凭据', '设备与环境')])),
            ('{{fields_run}}', render_fields(cfg, [g for g in FIELD_GROUPS if g[0] not in ('账号', '签名凭据', '设备与环境')])),
            ('{{extra}}', render_extra(cfg)),
            ('{{current}}', render_current_account()),
            ('{{accounts}}', render_accounts(csrf)),
            ('{{profiles}}', render_profile_table()),
            ('{{recent}}', render_recent()),
            ('{{server_view}}', _server_view(cfg)),
            ('{{proxy_help}}', _proxy_help()),
            ('{{guide}}', GUIDE),
            ('{{identity}}', html.escape('%s / %s' % (cfg.get('openid', '未设置'), cfg.get('userid', '未设置')))),
            ('{{time}}', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
            ('{{repair_buttons}}', render_repair_buttons()),
            ('{{status_grid}}', render_status_grid()),
    ):
        page = page.replace(key, val)
    return page


from .gui_page import PAGE  # noqa: E402


JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_RUN_LOCK = threading.Lock()
JOB_THREADS = {}
MAX_JOBS = 50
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


def _prune_jobs():
    finished = sorted((j for j in JOBS.values() if j.get('status') != 'running'),
                      key=lambda j: j.get('finished') or 0, reverse=True)[MAX_JOBS:]
    for job in finished:
        JOBS.pop(job['id'], None)


def _start_job(name, fn, timeout=None):
    job_id = 'job-%d-%s' % (int(time.time() * 1000), secrets.token_hex(8))
    with JOBS_LOCK:
        _prune_jobs()
        JOBS[job_id] = {'id': job_id, 'name': name, 'status': 'running', 'output': '',
                        'started': time.time(), 'finished': None, 'result': None}

    def runner():
        writer = _JobWriter(job_id)
        status = 'done'
        result = None
        try:
            # 串行执行：避免 contextlib.redirect_stdout 在多线程下互相劫持
            with JOB_RUN_LOCK:
                with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
                    result = fn()
        except BaseException:
            with JOBS_LOCK:
                job = JOBS.get(job_id) or {}
                cancelled = bool(job.get('cancel_requested'))
            status = 'cancelled' if cancelled else 'failed'
            if cancelled:
                writer.write(chr(10) + '[任务已取消]' + chr(10))
            else:
                writer.write(chr(10) + '[异常]' + chr(10) + traceback.format_exc())
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job is not None:
                out = job.get('output') or ''
                if len(out) > 80000:
                    out = out[-80000:] + chr(10) + '[...输出已截断...]'
                if job.get('cancel_requested') and status == 'running':
                    status = 'cancelled'
                job.update(status=status, finished=time.time(), result=result, output=out)
        JOB_THREADS.pop(job_id, None)

    thread = threading.Thread(target=runner, daemon=True)
    JOB_THREADS[job_id] = thread
    thread.start()
    return job_id


def cancel_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job is None:
            return False
        if job.get('status') != 'running':
            return False
        job['cancel_requested'] = True
        thread = JOB_THREADS.get(job_id)
    if thread is not None and thread.ident:
        try:
            ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread.ident),
                                                      ctypes.py_object(KeyboardInterrupt))
            return True
        except Exception:
            pass
    return False


def _fmt(data, limit=6000):
    try:
        return json.dumps(data, ensure_ascii=False, indent=1)[:limit]
    except Exception:
        return str(data)[:limit]


def _local_today():
    """读取当前账号的本地今日完成标记（按 openid 隔离）。"""
    try:
        cfg = load_cfg()
        ident = cfg.get('openid') or ('user:%s' % cfg.get('userid') if cfg.get('userid') else '')
        st = json.loads(LOCAL_STATE.read_text(encoding='utf-8'))
        if st.get('date') != datetime.now().strftime('%Y-%m-%d'):
            return {}
        accounts = st.get('accounts')
        if isinstance(accounts, dict):
            entry = accounts.get(ident)
            if isinstance(entry, dict):
                return {k: entry[k] for k in ('health', 'morning') if k in entry}
            return {}
        if st.get('openid') == cfg.get('openid') and st.get('openid'):
            return {k: st[k] for k in ('health', 'morning') if k in st}
        return {}
    except Exception:
        return {}


def _api():
    from .api import SportRunAPI
    return SportRunAPI()


def _runner_defaults():
    """读取 GUI 的跑步默认参数（校区/配速/里程）。"""
    cfg = load_cfg()
    campus = cfg.get('campus_default') or 'shangchuan'
    if campus not in ('shangchuan', 'wenxiang'):
        campus = 'shangchuan'
    try:
        mm, ss = str(cfg.get('pace') or '6:00').split(':')
        pace = int(mm) * 60 + int(ss)
    except Exception:
        pace = 360
    try:
        km = float(cfg.get('km') or 1.52)
    except Exception:
        km = 1.52
    return campus, pace, km


def _fresh_runner():
    from . import runner
    runner.reload_config()
    return runner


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
        line = api.get_run_line(_runner_defaults()[0], 20)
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
        line = api.get_run_line(_runner_defaults()[0], 20)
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
    runner = _fresh_runner()
    campus, _, _ = _runner_defaults()
    runner.cmd_check(campus)
    return {'ok': True}


def act_run_health():
    runner = _fresh_runner()
    campus, pace, km = _runner_defaults()
    ok = runner.do_run(campus, pace, km, dry=False, wait=False)
    print('健康跑结果: %s' % ok)
    return {'ok': bool(ok)}


def act_morning_watch():
    _fresh_runner()
    from . import morning
    rc = morning.main(['--watch'])
    return {'rc': rc}


def act_keys():
    from . import keys as keys_mod
    keys_mod.main([])
    return {}


def act_creds():
    _fresh_runner()
    from . import credentials as cred_mod
    rc = cred_mod.main(['--sync'])
    try:
        _live_status()
    except Exception:
        pass
    return {'rc': rc}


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


def act_update_check():
    """检测更新/状态诊断：微信/WMPF/小程序/偏移/版本一览。"""
    from . import doctor
    print('版本与更新状态 %s' % datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    for name in ('check_python_deps', 'check_node', 'check_wmpfdebugger', 'check_wechat',
                 'check_offsets', 'check_miniapp', 'check_config', 'check_registry',
                 'check_tasks', 'check_audit'):
        try:
            item = getattr(doctor, name)()
            print('[%s] %-18s %s' % (item.get('status'), item.get('name'), item.get('detail')))
            if item.get('hint'):
                print('      -> %s' % item['hint'])
        except Exception as e:
            print('[WARN] %s 执行失败: %s' % (name, e))
    print('结论：以上为当前更新/兼容状态；异常项请点一键修复或按提示处理。')
    return {'ok': True}


def _register_actions():
    table = [
        ('diagnose_all', '一键诊断所有已知问题', '检查环境/API/key/账号/任务/残留等全部问题', act_diagnose_all, 'diagnose'),
        ('fix_all', '一键修复', '自动修复残留跑步/设备/权限/日志/凭据/任务等已知问题', act_fix_all, 'fix'),
        ('status_live', '刷新实时数据', '读取账号状态、有效次数、时间窗、残留跑步', act_status_live, 'live'),
        ('update_check', '检测更新/状态诊断', '微信/WMPF/小程序/偏移/版本一览', act_update_check, 'update'),
        ('run_check', '检查跑步时间窗', 'sportrun run --check', act_run_check, 'runcheck'),
        ('run_health', '立即开始健康跑', 'sportrun run --run（约 8 分钟，需要调试器+小程序）', act_run_health, 'health'),
        ('morning_watch', '晨跑值守', 'sportrun morning --watch（需现场刷卡）', act_morning_watch, 'morning'),
        ('api_smoke', 'API 只读自检', 'sportrun api --smoke（34 个接口）', act_api_smoke, 'smoke'),
        ('doctor', '兼容性体检', 'sportrun doctor', act_doctor, 'doctor'),
        ('keys', '重新提取签名 key', 'sportrun keys', act_keys, 'keys'),
        ('creds', '检测并同步当前微信凭据', '自动读取当前登录微信 openid/userid；变化时切换并录入账号', act_creds, 'creds'),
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


_AUDIT_CACHE = {'ts': 0.0, 'val': {}}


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
        'today_local': _local_today(),
        'jobs': [],
    }
    try:
        if time.time() - _AUDIT_CACHE['ts'] > 10:
            from . import opsec
            _AUDIT_CACHE['val'] = opsec.verify_audit()
            _AUDIT_CACHE['ts'] = time.time()
        status['audit'] = _AUDIT_CACHE['val']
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
    return chr(10).join(out)


def render_status_grid():
    rows = [
        ('配置/凭据', 'st-config'), ('账号 openid/userid', 'st-identity'), ('签名 key', 'st-keys'),
        ('设备型号', 'st-device'), ('WMPFDebugger', 'st-debugger'), ('审计链', 'st-audit'),
        ('实时数据', 'st-live'), ('本地今日记录', 'st-today'), ('运行任务', 'st-jobs'),
    ]
    return '<table><tr><th>项目</th><th>实时状态</th></tr>' + ''.join(
        '<tr><td>%s</td><td id="%s" class="muted">加载中…</td></tr>' % (html.escape(name), sid) for name, sid in rows) + '</table>'


class Handler(BaseHTTPRequestHandler):
    server_version = 'sportrun-web'

    def log_message(self, fmt, *args):
        try:
            if _REAL_STDERR is not None:
                _REAL_STDERR.write('%s %s\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))
        except Exception:
            pass

    def _send(self, code, body, ctype='text/html; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else body
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            pass

    def _host_ok(self):
        host = (self.headers.get('Host') or '').lower()
        port = self.server.server_address[1]
        return host in ('127.0.0.1:%d' % port, 'localhost:%d' % port)

    def do_GET(self):
        if not self._host_ok():
            self._send(403, 'Forbidden: invalid Host')
            return
        try:
            path = urllib.parse.urlparse(self.path).path
            if path == '/favicon.ico':
                self._send(204, b'')
                return
            if path == '/api/status':
                self._send(200, json.dumps(ui_status(), ensure_ascii=False), 'application/json; charset=utf-8')
                return
            if path == '/api/job':
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                job_id = (q.get('id') or [''])[0]
                with JOBS_LOCK:
                    job = dict(JOBS.get(job_id) or {})
                if job.get('result') is not None:
                    raw = json.dumps(job['result'], ensure_ascii=False)
                    if len(raw) > 20000:
                        job['result'] = {'truncated': True, 'preview': raw[:20000]}
                self._send(200, json.dumps(job, ensure_ascii=False), 'application/json; charset=utf-8')
                return
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            msg = (q.get('msg') or [''])[0]
            self._send(200, render_page(self.server.csrf, msg))
        except Exception as e:
            self._send(500, '页面读取失败: %s' % html.escape(str(e)))

    def _read_form(self):
        raw_len = self.headers.get('Content-Length') or '0'
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            raise ValueError('非法 Content-Length')
        if length < 0 or length > 1024 * 1024:
            raise ValueError('Content-Length 超出允许范围')
        raw = self.rfile.read(length).decode('utf-8', 'replace') if length else ''
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}

    def do_POST(self):
        if not self._host_ok():
            self._send(403, 'Forbidden: invalid Host')
            return
        try:
            path = urllib.parse.urlparse(self.path).path
            form = self._read_form()
        except ValueError as e:
            self._send(400, '请求格式错误: %s' % html.escape(str(e)))
            return
        except Exception as e:
            self._send(400, '请求读取失败: %s' % html.escape(str(e)))
            return
        if form.get('csrf') != self.server.csrf:
            self._send(403, 'CSRF token 无效，请刷新页面重试。')
            return
        if path == '/api/job/cancel':
            job_id = form.get('id', '')
            ok = cancel_job(job_id)
            self._send(200, json.dumps({'cancelled': bool(ok)}, ensure_ascii=False),
                       'application/json; charset=utf-8')
            return
        if path == '/api/action':
            action = form.get('action', '')
            fn = ACTION_FUNCS.get(action)
            if not fn:
                self._send(400, json.dumps({'error': 'unknown action: %s' % action}, ensure_ascii=False),
                           'application/json; charset=utf-8')
                return
            job_id = _start_job(action, fn)
            self._send(200, json.dumps({'id': job_id}, ensure_ascii=False),
                       'application/json; charset=utf-8')
            return
        try:
            if path == '/save':
                msg = self._save(form)
            elif path == '/profile':
                msg = self._profile(form)
            elif path == '/account/add':
                msg = self._account_add(form)
            elif path == '/account/use':
                msg = self._account_use(form)
            elif path == '/account/delete':
                msg = self._account_delete(form)
            else:
                self._send(404, 'not found')
                return
        except Exception as e:
            self._send(500, '操作失败: %s' % html.escape(str(e)))
            return
        self.send_response(303)
        self.send_header('Location', '/?msg=' + urllib.parse.quote(msg))
        self.end_headers()

    def _audit(self, kind, detail):
        try:
            from . import opsec
            opsec.audit_event(kind, detail)
        except Exception:
            pass

    def _save(self, form):
        cfg = load_cfg()
        changed = []
        scope = form.get('scope', '')
        account_groups = ('账号', '签名凭据', '设备与环境')
        if scope == 'account':
            groups = [g for g in FIELD_GROUPS if g[0] in account_groups]
        elif scope == 'run':
            groups = [g for g in FIELD_GROUPS if g[0] not in account_groups]
        else:
            groups = FIELD_GROUPS
        for group, fields in groups:
            for key, label, kind, secret, help_text, options in fields:
                if kind == 'checkbox':
                    old_val = bool(get_nested(cfg, key))
                    val = bool(form.get(key))
                    if val != old_val:
                        set_nested(cfg, key, val)
                        changed.append(label)
                    continue
                if key not in form:
                    continue
                val = form.get(key, '').strip()
                if not val:
                    continue  # 留空=不修改
                if key == 'km':
                    try:
                        num = float(val)
                    except ValueError:
                        return '保存失败：里程必须是数字'
                    if not (1.5 <= num <= 10):
                        return '保存失败：里程必须在 1.5-10 km 之间'
                    set_nested(cfg, key, num)
                elif key == 'pace':
                    import re as _re
                    mm = _re.fullmatch(r'(\d{1,2}):(\d{2})', val)
                    if not mm:
                        return '保存失败：配速格式应为 MM:SS'
                    sec = int(mm.group(1)) * 60 + int(mm.group(2))
                    if mm.group(2) >= '60' or not (180 <= sec <= 480):
                        return '保存失败：配速需在 3:00-8:00 之间'
                    set_nested(cfg, key, val)
                elif key == 'proxies':
                    try:
                        obj = json.loads(val)
                    except ValueError:
                        return '保存失败：代理必须是合法 JSON'
                    if not isinstance(obj, dict):
                        return '保存失败：代理必须是 JSON 对象'
                    set_nested(cfg, key, obj)
                elif key == 'ua':
                    if 'MiniProgramEnv/android' not in val:
                        return '保存失败：UA 必须包含 MiniProgramEnv/android'
                    set_nested(cfg, key, val)
                else:
                    set_nested(cfg, key, val)
                changed.append(label)
        try:
            save_cfg(cfg)
        except Exception as e:
            return '保存失败：%s' % e
        try:
            from . import privacy
            privacy.harden_config(CONFIG)
        except Exception:
            pass
        self._audit('web_save', {'changed': changed})
        return '已保存 %d 项配置' % len(changed)

    def _profile(self, form):
        name = form.get('preset', '')
        from . import opsec
        preset = next((p for p in opsec.PROFILE_PRESETS if p['name'] == name), None)
        if preset is None:
            return '未知机型档案: %s' % name
        cfg = load_cfg()
        cfg['brand'] = preset['brand']
        cfg['model'] = preset['model']
        cfg['ua'] = preset['ua']
        save_cfg(cfg)
        self._audit('web_profile', {'profile': name, 'brand': preset['brand'], 'model': preset['model']})
        return '已套用机型档案: %s（%s %s）' % (name, preset['brand'], preset['model'])

    def _account_add(self, form):
        name = form.get('name', '').strip()
        openid = form.get('openid', '').strip()
        userid = form.get('userid', '').strip()
        if not (name and openid and userid):
            return '添加失败：别名/openid/userid 不能为空'
        data = load_accounts()
        data.setdefault('accounts', {})[name] = {'openid': openid, 'userid': userid,
                                               'schoolId': load_cfg().get('schoolId', 'SH001005'), 'note': ''}
        data['active'] = name
        save_accounts(data)
        cfg = load_cfg()
        cfg['openid'] = openid
        cfg['userid'] = userid
        save_cfg(cfg)
        self._audit('account_add', {'name': name})
        return '已添加并切换到账号 %s' % name

    def _account_use(self, form):
        name = form.get('name', '')
        data = load_accounts()
        acc = (data.get('accounts') or {}).get(name)
        if not acc:
            return '切换失败：账号不存在 %s' % name
        cfg = load_cfg()
        cfg['openid'] = acc.get('openid', cfg.get('openid', ''))
        cfg['userid'] = acc.get('userid', cfg.get('userid', ''))
        if acc.get('schoolId'):
            cfg['schoolId'] = acc['schoolId']
        save_cfg(cfg)
        data['active'] = name
        save_accounts(data)
        self._audit('account_switch', {'name': name})
        return '已切换到账号 %s（请用 sportrun status 复核）' % name

    def _account_delete(self, form):
        name = form.get('name', '')
        data = load_accounts()
        if name not in (data.get('accounts') or {}):
            return '删除失败：账号不存在 %s' % name
        del data['accounts'][name]
        if data.get('active') == name:
            data['active'] = ''
        save_accounts(data)
        self._audit('account_delete', {'name': name})
        return '已删除账号 %s（当前生效身份不变，仍是 config 里的 openid/userid）' % name


def create_server(port=0):
    srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    srv.csrf = secrets.token_hex(16)
    return srv




def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='本地网页版个人配置/账号管理界面')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--no-browser', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    srv = None
    last_err = None
    for port in range(args.port, args.port + 30):
        try:
            srv = create_server(port)
            break
        except OSError as e:
            last_err = e
    if srv is None:
        print('无法监听 127.0.0.1:%s-%s：%s' % (args.port, args.port + 29, last_err))
        return 1
    url = 'http://127.0.0.1:%d/' % srv.server_address[1]
    print('配置与账号管理界面: %s' % url)
    print('按 Ctrl+C 停止')
    if not args.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('已停止')
    finally:
        try:
            srv.server_close()
        except Exception:
            pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
