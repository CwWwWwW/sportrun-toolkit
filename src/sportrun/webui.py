#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地网页版个人配置/账号管理界面（127.0.0.1，仅本机可访问）。

特点：
- 所有配置项与账号信息**完整显示**，不做隐藏（本机私密页面）；
- 账号切换有完整引导与风险提示，支持行内切换/添加/删除/最近记录；
- 内置 10 个真实设备机型档案，一键统 brand/model/UA；
- 保存后自动收紧配置 ACL 并写审计链。
"""
import html, json, secrets, sys, urllib.parse, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'config/sportrun.json'
ACCOUNTS = ROOT / 'config/accounts.json'
AUDIT = ROOT / 'work/audit.jsonl'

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


def load_cfg():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except Exception:
        return {}


def save_cfg(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')


def load_accounts():
    try:
        return json.loads(ACCOUNTS.read_text(encoding='utf-8'))
    except Exception:
        return {'active': '', 'accounts': {}}


def save_accounts(data):
    ACCOUNTS.parent.mkdir(parents=True, exist_ok=True)
    ACCOUNTS.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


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
        return json.dumps(raw, ensure_ascii=False)
    return html.escape(str(raw if raw not in (None, '') else '未设置'))


def render_fields(cfg):
    out = []
    for group, fields in FIELD_GROUPS:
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
                control = '<input type="text" name="%s" value="%s" placeholder="留空=不修改">' % (
                    key, html.escape(str(raw or '')))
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
            '<td><form method="post" action="/account/delete" class="inline"'
            ' onsubmit="return confirm(&#39;确认删除账号 %s？&#39;)">'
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
            ('{{fields}}', render_fields(cfg)),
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
    ):
        page = page.replace(key, val)
    return page


PAGE = '''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SportRun 个人配置与账号管理</title>
<style>
:root{--bg:#0f172a;--card:#1e293b;--line:#334155;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--ok:#22c55e;--warn:#f59e0b;--danger:#ef4444}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,'Segoe UI',Microsoft YaHei,sans-serif}
header{display:flex;justify-content:space-between;align-items:center;padding:18px 28px;background:#0b1220;border-bottom:1px solid var(--line)}
header h1{font-size:20px;margin:0}header .who{color:var(--muted);font-size:13px;text-align:right}
main{max-width:1220px;margin:24px auto;padding:0 20px 60px}
.notice{background:rgba(245,158,11,.12);border:1px solid var(--warn);color:#fde68a;padding:12px 16px;border-radius:10px;margin-bottom:16px}
.flash{background:rgba(34,197,94,.15);border:1px solid var(--ok);color:#bbf7d0;padding:10px 14px;border-radius:8px;margin-bottom:16px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:18px}
.card h2{font-size:16px;margin:0 0 12px;color:var(--accent)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:12px}td.k{width:160px;font-weight:600}td.v{width:240px;color:#cbd5e1}
td.full{font-family:Consolas,monospace;font-size:12px;word-break:break-all}td.h{color:var(--muted);font-size:12px}
input[type=text],input[type=password],textarea,select{width:100%;background:#0b1220;border:1px solid var(--line);border-radius:8px;color:var(--text);padding:7px 9px}
textarea{resize:vertical;font-family:Consolas,monospace;font-size:12px}
button{background:var(--accent);border:0;border-radius:8px;color:#06202e;font-weight:600;padding:8px 14px;cursor:pointer}
button.ghost{background:#334155;color:var(--text)}button.danger{background:var(--danger);color:#fff}
.row{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}.row input{flex:1;min-width:150px}
.inline{display:inline;margin:0}.inline button{padding:4px 10px;font-size:12px}
.current{background:#0b1220;border:1px solid var(--line);border-radius:10px;padding:14px}.current .big{font-size:20px;color:#7dd3fc;font-family:Consolas,monospace;word-break:break-all}
.current .sub{color:var(--muted);margin-top:6px}.small{font-size:12px}
.guide{color:#cbd5e1}.guide li{margin:8px 0}code{background:#0b1220;padding:1px 6px;border-radius:4px;color:#7dd3fc}
.muted{color:var(--muted)}h3{margin:18px 0 8px;font-size:14px;color:#bae6fd}pre.code{background:#0b1220;border:1px solid var(--line);border-radius:8px;padding:12px;overflow:auto;font-size:12px;color:#cbd5e1}footer{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}
</style></head><body>
<header><div><h1>SportRun 个人配置与账号管理</h1><div class="muted small">本页完整显示所有配置与凭据，仅限本机访问</div></div>
<div class="who">当前身份<br><b>{{identity}}</b><br>{{time}}</div></header>
<main>
<div class="notice"><b>完整显示提示</b>：本页包含 openid / userid / datakey / linekey / schoolkey 的完整值，用于本机管理；
请勿截图、投屏或录屏外发。页面只监听 127.0.0.1。</div>
{{message}}
<section class="card"><h2>当前生效账号（所有命令使用此身份）</h2>{{current}}</section>
<section class="card"><h2>账号切换指南（按顺序看）</h2>{{guide}}</section>
<section class="card"><h2>多账号管理</h2>{{accounts}}
<form method="post" action="/account/add" class="row">
<input type="hidden" name="csrf" value="{{csrf}}">
<input name="name" placeholder="别名（本机区分用，如 test-a）" required>
<input name="openid" placeholder="openid（完整）" required>
<input name="userid" placeholder="userid（完整）" required>
<button>添加并切换</button></form>
<p class="muted">添加=保存到本机账号列表并立即切换；列表保存在 config/accounts.json（已 gitignore）。</p></section>
<form method="post" action="/save">
<input type="hidden" name="csrf" value="{{csrf}}">
{{fields}}
<div class="card"><h2>保存</h2><div class="row"><button type="submit">保存全部修改</button>
<span class="muted" style="line-height:2.2">保存后自动收紧配置 ACL 并记录审计链事件</span></div></div>
</form>
<section class="card"><h2>代理（proxies）有什么用</h2>{{proxy_help}}</section>
<section class="card"><h2>设备机型档案（共 10 个，一键一致）</h2>{{profiles}}
<p class="muted">选择档案后点“套用”，会同时设置 brand / model / UA；不要频繁更换，固定一套更真实。</p></section>
<section class="card"><h2>其他配置项（未隐藏）</h2>{{extra}}</section>
<section class="card"><h2>最近切换/保存记录（审计链）</h2>{{recent}}
<p class="muted">完整审计链可用 <code>sportrun opsec --audit-verify</code> 校验是否被篡改。</p></section>
<section class="card"><h2>服务端能看到什么（真实出站复现 + 本次将发送字段）</h2>{{server_view}}</section>
<footer>sportrun web · 本地配置与账号管理界面</footer>
</main></body></html>'''


class Handler(BaseHTTPRequestHandler):
    server_version = 'sportrun-web'

    def log_message(self, fmt, *args):
        sys.stderr.write('%s %s\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))

    def _send(self, code, body, ctype='text/html; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == '/favicon.ico':
            self._send(204, b'')
            return
        msg = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('msg', [''])[0]
        self._send(200, render_page(self.server.csrf, msg))

    def _read_form(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length).decode('utf-8', 'replace') if length else ''
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        form = self._read_form()
        if form.get('csrf') != self.server.csrf:
            self._send(403, 'CSRF token 无效，请刷新页面重试。')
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
        for group, fields in FIELD_GROUPS:
            for key, label, kind, secret, help_text, options in fields:
                if key not in form and kind != 'checkbox':
                    continue
                if kind == 'secret':
                    val = form.get(key, '')
                    if not val:
                        continue
                    set_nested(cfg, key, val)
                elif kind == 'checkbox':
                    set_nested(cfg, key, bool(form.get(key)))
                elif key == 'km':
                    set_nested(cfg, key, float(form.get(key) or 0))
                else:
                    val = form.get(key, '').strip()
                    if key == 'proxies' and val:
                        val = json.loads(val)
                    if key == 'ua' and val and 'MiniProgramEnv/android' not in val:
                        return '保存失败：UA 必须包含 MiniProgramEnv/android'
                    set_nested(cfg, key, val)
                changed.append(label)
        save_cfg(cfg)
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
    srv = create_server(args.port)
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
    return 0


if __name__ == '__main__':
    sys.exit(main())
