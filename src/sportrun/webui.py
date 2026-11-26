#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地网页版个人配置管理界面（127.0.0.1，仅本机可访问）。

    sportrun web            # 打开 http://127.0.0.1:8765/
    sportrun web --port 9000 --no-browser

页面把可修改的配置项按"账号 / 签名凭据 / 设备与环境 / 跑步默认 / 安全隐身 / 校区坐标"分组列出，
支持直接编辑保存、切换已保存账号、套用机型档案。敏感字段只回显"已设置"，不会把完整值发给浏览器。
"""
import html, json, secrets, sys, urllib.parse, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'config/sportrun.json'
ACCOUNTS = ROOT / 'config/accounts.json'

# (key, label, kind, secret, help, options)
FIELD_GROUPS = [
    ('账号', [
        ('openid', 'openid', 'secret', True, '微信身份 ID（隐藏）；换号请用下方“添加账号/切换账号”或 sportrun creds', None),
        ('userid', 'userid', 'secret', True, '服务端用户 ID（隐藏）；换号请用下方“添加账号/切换账号”', None),
        ('schoolId', 'schoolId', 'text', False, '学校编号（立信 SH001005）', None),
        ('campus_default', '默认校区', 'select', False, '日常一键运行使用哪个校区', ['shangchuan', 'wenxiang']),
    ]),
    ('签名凭据', [
        ('api', '服务端地址', 'text', False, '默认 https://go.sportoa.com', None),
        ('datakey', 'datakey（主签名）', 'secret', True, '多数写接口签名用；小程序更新后可 sportrun keys 重新提取', None),
        ('linekey', 'linekey（跑道）', 'secret', True, 'getSchoolRunLine/校园跑签名用', None),
        ('schoolkey', 'schoolkey（校园跑）', 'secret', True, 'stopSchoolRun 等校园跑接口签名用', None),
    ]),
    ('设备与环境', [
        ('brand', '品牌', 'text', False, '必须与 UA 中的机型一致（Xiaomi/Redmi/...）', None),
        ('model', '型号', 'text', False, '例如 M2012K11AC', None),
        ('ua', 'User-Agent', 'textarea', False, '必须包含 MiniProgramEnv/android；换机型建议用“套用机型档案”', None),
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
    if kind in ('secret',):
        return '已设置（隐藏）' if raw else '未设置'
    if kind == 'checkbox':
        return '开启' if raw else '关闭'
    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False)[:80]
    text = str(raw or '')
    if key in ('openid', 'userid') and text:
        return text[:4] + '****' + text[-2:]
    return html.escape(text[:120])


def render_fields(cfg):
    out = []
    for group, fields in FIELD_GROUPS:
        out.append('<section class="card"><h2>%s</h2><table>' % html.escape(group))
        out.append('<tr><th>项目</th><th>当前值</th><th>修改</th><th>说明</th></tr>')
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
            elif kind == 'secret':
                control = '<input type="password" name="%s" placeholder="%s" autocomplete="new-password">' % (
                    key, '留空则不修改' if raw else '输入新值')
            else:
                control = '<input type="text" name="%s" value="%s">' % (key, html.escape(str(raw or '')))
            out.append('<tr><td class="k">%s</td><td class="v">%s</td><td>%s</td><td class="h">%s</td></tr>' % (
                html.escape(label), html.escape(shown), control, html.escape(help_text)))
        out.append('</table></section>')
    return '\n'.join(out)


def render_accounts(cfg):
    try:
        data = json.loads(ACCOUNTS.read_text(encoding='utf-8'))
    except Exception:
        data = {'active': '', 'accounts': {}}
    rows = []
    for name, acc in (data.get('accounts') or {}).items():
        active = ' *当前' if name == data.get('active') else ''
        rows.append('<tr><td>%s%s</td><td>%s</td><td>%s</td></tr>' % (
            html.escape(name), active, html.escape(str(acc.get('openid', ''))[:4] + '****'),
            html.escape(str(acc.get('userid', ''))[:4] + '****')))
    if not rows:
        rows.append('<tr><td colspan="3" class="muted">暂无已保存账号（当前身份来自配置中的 openid/userid）</td></tr>')
    opts = ''.join('<option value="%s">%s</option>' % (html.escape(n), html.escape(n))
                   for n in (data.get('accounts') or {}))
    return ('<section class="card"><h2>多账号管理</h2>'
            '<table><tr><th>名称</th><th>openid</th><th>userid</th></tr>%s</table>'
            '<form method="post" action="/account/add" class="row">'
            '<input name="name" placeholder="别名（如 test-a）" required>'
            '<input name="openid" placeholder="openid" required>'
            '<input name="userid" placeholder="userid" required>'
            '<button>添加并切换</button></form>'
            '<form method="post" action="/account/use" class="row">%s<button>切换选中账号</button></form>'
            '</section>') % ('\n'.join(rows), opts)


def render_page(csrf, message=''):
    cfg = load_cfg()
    presets = ''.join('<option value="%s">%s</option>' % (html.escape(p['name']), html.escape(p['name']))
                      for p in _presets())
    banner = '<div class="flash">%s</div>' % html.escape(message) if message else ''
    page = PAGE
    for key, val in (
            ('{{csrf}}', csrf),
            ('{{message}}', banner),
            ('{{fields}}', render_fields(cfg)),
            ('{{accounts}}', render_accounts(cfg)),
            ('{{presets}}', presets),
            ('{{time}}', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
            ('{{openid}}', html.escape(str(cfg.get('openid', ''))[:4] + '****')),
            ('{{userid}}', html.escape(str(cfg.get('userid', ''))[:4] + '****')),
    ):
        page = page.replace(key, val)
    return page


def _presets():
    try:
        from . import opsec
        return opsec.PROFILE_PRESETS
    except Exception:
        return []


PAGE = '''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SportRun 个人配置管理</title>
<style>
:root{--bg:#0f172a;--card:#1e293b;--line:#334155;--text:#e2e8f0;--muted:#94a3b8;--accent:#38bdf8;--ok:#22c55e}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.6 -apple-system,'Segoe UI',Microsoft YaHei,sans-serif}
header{display:flex;justify-content:space-between;align-items:center;padding:18px 28px;background:#0b1220;border-bottom:1px solid var(--line)}
header h1{font-size:20px;margin:0}header .who{color:var(--muted);font-size:13px}
main{max-width:1180px;margin:24px auto;padding:0 20px 60px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:18px}
.card h2{font-size:16px;margin:0 0 12px;color:var(--accent)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:500;font-size:12px}
td.k{width:170px;font-weight:600}td.v{width:190px;color:#cbd5e1}td.h{color:var(--muted);font-size:12px}
input[type=text],input[type=password],textarea,select{width:100%;background:#0b1220;border:1px solid var(--line);border-radius:8px;color:var(--text);padding:7px 9px}
textarea{resize:vertical;font-family:Consolas,monospace;font-size:12px}
button{background:var(--accent);border:0;border-radius:8px;color:#06202e;font-weight:600;padding:8px 14px;cursor:pointer}
button.ghost{background:#334155;color:var(--text)}.row{display:flex;gap:10px;margin-top:12px;flex-wrap:wrap}
.row input{flex:1;min-width:150px}
.flash{background:rgba(34,197,94,.15);border:1px solid var(--ok);color:#bbf7d0;padding:10px 14px;border-radius:8px;margin-bottom:16px}
.muted{color:var(--muted)}footer{color:var(--muted);font-size:12px;text-align:center;margin-top:24px}
</style></head><body>
<header><h1>SportRun 个人配置管理</h1><div class="who">当前身份：{{openid}} / {{userid}} ｜ {{time}}</div></header>
<main>{{message}}
<form method="post" action="/save">
<input type="hidden" name="csrf" value="{{csrf}}">
{{fields}}
<div class="card"><h2>快捷操作</h2><div class="row">
<button type="submit">保存全部修改</button>
<span class="muted" style="line-height:2.2">保存后自动收紧配置 ACL 并记录审计链事件</span>
</div></div>
</form>
<section class="card"><h2>套用设备机型档案</h2>
<form method="post" action="/profile" class="row"><input type="hidden" name="csrf" value="{{csrf}}">
<select name="preset">{{presets}}</select><button class="ghost">套用（brand/model/UA 一键一致）</button></form>
<p class="muted">指纹一致性比随机化更重要：固定一套真实机型档案，不要频繁更换。</p></section>
{{accounts}}
<section class="card"><h2>说明</h2>
<ul class="muted"><li>页面只监听 127.0.0.1，仅本机可访问；敏感字段不会回显完整值。</li>
<li>换账号：只填写你自己有权限的测试账号；自动获取当前微信账号用 <b>sportrun creds</b>。</li>
<li>命令行等价操作：sportrun status / sportrun account list / sportrun privacy --check。</li></ul></section>
<footer>sportrun web · 本地配置管理界面</footer>
</main></body></html>'''


class Handler(BaseHTTPRequestHandler):
    server_version = 'sportrun-web'

    def log_message(self, fmt, *args):
        sys.stderr.write('%s %s\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))

    def _send(self, code, body, ctype='text/html; charset=utf-8', extra=None):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == '/favicon.ico':
            self._send(204, b'')
            return
        if path == '/status':
            self._send(200, json.dumps({'ok': True, 'time': datetime.now().isoformat()}, ensure_ascii=False),
                       'application/json; charset=utf-8')
            return
        self._send(200, render_page(self.server.csrf))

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
            else:
                self._send(404, 'not found')
                return
        except Exception as e:
            self._send(500, '保存失败: %s' % html.escape(str(e)))
            return
        self.send_response(303)
        self.send_header('Location', '/?msg=' + urllib.parse.quote(msg))
        self.end_headers()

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
                        json.loads(val)
                    if key == 'ua' and val and 'MiniProgramEnv/android' not in val:
                        return '保存失败：UA 必须包含 MiniProgramEnv/android'
                    set_nested(cfg, key, val)
                changed.append(label)
        save_cfg(cfg)
        try:
            from . import privacy, opsec
            privacy.harden_config(CONFIG)
            opsec.audit_event('web_save', {'changed': changed})
        except Exception:
            pass
        return '已保存 %d 项配置' % len(changed)

    def _profile(self, form):
        name = form.get('preset', '')
        from . import opsec
        preset = None
        for item in opsec.PROFILE_PRESETS:
            if item['name'] == name:
                preset = item
                break
        if preset is None:
            return '未知机型档案: %s' % html.escape(name)
        cfg = load_cfg()
        cfg['brand'] = preset['brand']
        cfg['model'] = preset['model']
        cfg['ua'] = preset['ua']
        save_cfg(cfg)
        try:
            from . import privacy, opsec as _op
            privacy.harden_config(CONFIG)
            _op.audit_event('web_profile', {'profile': name})
        except Exception:
            pass
        return '已套用机型档案: %s (%s %s)' % (name, preset['brand'], preset['model'])

    def _account_add(self, form):
        from . import accounts
        name = form.get('name', '').strip()
        openid = form.get('openid', '').strip()
        userid = form.get('userid', '').strip()
        if not (name and openid and userid):
            return '账号参数不完整'
        data = accounts.load_accounts()
        data.setdefault('accounts', {})[name] = {'openid': openid, 'userid': userid, 'schoolId': load_cfg().get('schoolId', 'SH001005'), 'note': ''}
        data['active'] = name
        accounts.save_accounts(data)
        cfg = load_cfg()
        cfg['openid'] = openid
        cfg['userid'] = userid
        save_cfg(cfg)
        return '已添加并切换到账号 %s' % html.escape(name)

    def _account_use(self, form):
        from . import accounts
        name = form.get('name', '')
        if not name:
            return '请选择账号'
        return accounts.activate(name) == 0 and ('已切换到 %s' % html.escape(name)) or '切换失败'


def create_server(port=0):
    srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    srv.csrf = secrets.token_hex(16)
    return srv


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='本地网页版个人配置管理界面')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--no-browser', action='store_true')
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    srv = create_server(args.port)
    url = 'http://127.0.0.1:%d/' % srv.server_address[1]
    print('配置管理界面: %s' % url)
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
