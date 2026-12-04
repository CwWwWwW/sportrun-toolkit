from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

# 1) replace old PAGE with import
start = s.index("PAGE = '''")
end = s.index("'''", start + 9) + 3
s = s[:start] + "from .gui_page import PAGE  # noqa: E402" + s[end:]

# 2) render_page tokens
old_block = """            ('{{fields}}', render_fields(cfg)),"""
new_block = """            ('{{fields_account}}', render_fields(cfg, [g for g in FIELD_GROUPS if g[0] in ('账号', '签名凭据', '设备与环境')])),
            ('{{fields_run}}', render_fields(cfg, [g for g in FIELD_GROUPS if g[0] not in ('账号', '签名凭据', '设备与环境')])),"""
assert old_block in s
s = s.replace(old_block, new_block)
old_tail = """            ('{{time}}', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),"""
new_tail = """            ('{{time}}', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
            ('{{repair_buttons}}', render_repair_buttons()),
            ('{{status_grid}}', render_status_grid()),"""
assert old_tail in s
s = s.replace(old_tail, new_tail)

# 3) act_update_check before _register_actions
fn = '''def act_update_check():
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


'''
anchor = 'def _register_actions():'
assert anchor in s
s = s.replace(anchor, fn + anchor, 1)
s = s.replace("        ('status_live', '刷新实时数据', '读取账号状态、有效次数、时间窗、残留跑步', act_status_live, 'live'),",
              "        ('status_live', '刷新实时数据', '读取账号状态、有效次数、时间窗、残留跑步', act_status_live, 'live'),\n        ('update_check', '检测更新/状态诊断', '微信/WMPF/小程序/偏移/版本一览', act_update_check, 'update'),")

# 4) routes GET
old_get = """        if path == '/favicon.ico':
            self._send(204, b'')
            return
        msg ="""
new_get = """        if path == '/favicon.ico':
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
            self._send(200, json.dumps(job, ensure_ascii=False), 'application/json; charset=utf-8')
            return
        msg ="""
assert old_get in s
s = s.replace(old_get, new_get)

# 5) route POST action after csrf check
old_csrf = """        if form.get('csrf') != self.server.csrf:
            self._send(403, 'CSRF token 无效，请刷新页面重试。')
            return
"""
new_csrf = old_csrf + """        if path == '/api/action':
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
"""
assert old_csrf in s
s = s.replace(old_csrf, new_csrf, 1)

p.write_text(s, encoding='utf-8')
print('webui routes and tokens patched')
