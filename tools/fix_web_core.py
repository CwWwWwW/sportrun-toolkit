from pathlib import Path

p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')

# imports
s = s.replace('import contextlib, html, io, json, os, secrets, subprocess, sys, threading, time, traceback, urllib.parse, webbrowser',
              'import contextlib, html, io, json, os, secrets, subprocess, sys, tempfile, threading, time, traceback, urllib.parse, webbrowser')

# config IO: atomic + lock + explicit corrupt error
old = '''def load_cfg():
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
'''
new = '''CFG_LOCK = threading.RLock()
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
'''
assert old in s
s = s.replace(old, new)

# display_value escape dict/list
old = '''    if isinstance(raw, (dict, list)):
        return json.dumps(raw, ensure_ascii=False)
    return html.escape(str(raw if raw not in (None, '') else '未设置'))'''
new = '''    if isinstance(raw, (dict, list)):
        return html.escape(json.dumps(raw, ensure_ascii=False))
    return html.escape(str(raw if raw not in (None, '') else '未设置'))'''
assert old in s
s = s.replace(old, new)

# render_fields input value json for dict/list
old = '''            else:
                control = '<input type="text" name="%s" value="%s" placeholder="留空=不修改">' % (
                    key, html.escape(str(raw or '')))'''
new = '''            else:
                if isinstance(raw, (dict, list)):
                    fill = json.dumps(raw, ensure_ascii=False)
                else:
                    fill = '' if raw is None else str(raw)
                control = '<input type="text" name="%s" value="%s" placeholder="留空=不修改">' % (
                    key, html.escape(fill))'''
assert old in s
s = s.replace(old, new)

# accounts delete form without inline JS
old = '''            '<td><form method="post" action="/account/delete" class="inline"'
            ' onsubmit="return confirm(&#39;确认删除账号 %s？&#39;)">'
            '<input type="hidden" name="csrf" value="%s">'
            '<input type="hidden" name="name" value="%s">'
            '<button class="danger">删除</button></form></td></tr>' % (
                'active' if is_active else '', safe_name, '（当前）' if is_active else '',
                html.escape(str(acc.get('openid', ''))), html.escape(str(acc.get('userid', ''))),
                csrf, safe_name, safe_name, csrf, safe_name))'''
new = '''            '<td><form method="post" action="/account/delete" class="inline del-account" data-name="%s">'
            '<input type="hidden" name="csrf" value="%s">'
            '<input type="hidden" name="name" value="%s">'
            '<button class="danger">删除</button></form></td></tr>' % (
                'active' if is_active else '', safe_name, '（当前）' if is_active else '',
                html.escape(str(acc.get('openid', ''))), html.escape(str(acc.get('userid', ''))),
                csrf, safe_name, safe_name, csrf, safe_name))'''
assert old in s
s = s.replace(old, new)

# job runner: serialize, prune, longer id, truncation marker
old = '''JOBS = {}
JOBS_LOCK = threading.Lock()
LAST_LIVE = {}
ACTION_FUNCS = {}
ACTION_BUTTONS = []
'''
new = '''JOBS = {}
JOBS_LOCK = threading.Lock()
JOB_RUN_LOCK = threading.Lock()
MAX_JOBS = 50
LAST_LIVE = {}
ACTION_FUNCS = {}
ACTION_BUTTONS = []
'''
assert old in s
s = s.replace(old, new)

old = '''def _start_job(name, fn, timeout=None):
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
            writer.write(chr(10) + '[异常]' + chr(10) + traceback.format_exc())
        with JOBS_LOCK:
            JOBS[job_id].update(status=status, finished=time.time(), result=result)

    threading.Thread(target=runner, daemon=True).start()
    return job_id
'''
new = '''def _prune_jobs():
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
        except Exception:
            status = 'failed'
            writer.write(chr(10) + '[异常]' + chr(10) + traceback.format_exc())
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job is not None:
                out = job.get('output') or ''
                if len(out) > 80000:
                    out = out[-80000:] + chr(10) + '[...输出已截断...]'
                job.update(status=status, finished=time.time(), result=result, output=out)

    threading.Thread(target=runner, daemon=True).start()
    return job_id
'''
assert old in s
s = s.replace(old, new)

# job writer truncation marker
old = '''                job['output'] = (job['output'] + text)[-80000:]'''
new = '''                job['output'] = (job['output'] + text)[-80000:]'''
# keep but add marker when truncating in final update (already above)

# Handler: host check, safe send, content-length validation, broad errors, panel removal
old = '''    def _send(self, code, body, ctype='text/html; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else body
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)
'''
new = '''    def _send(self, code, body, ctype='text/html; charset=utf-8'):
        data = body.encode('utf-8') if isinstance(body, str) else body
        try:
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            pass

    def _host_ok(self):
        host = (self.headers.get('Host') or '').lower()
        port = self.server.server_address[1]
        return host in ('127.0.0.1:%d' % port, 'localhost:%d' % port)
'''
assert old in s
s = s.replace(old, new)

old = '''    def do_GET(self):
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
            self._send(200, json.dumps(job, ensure_ascii=False), 'application/json; charset=utf-8')
            return
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        msg = (q.get('msg') or [''])[0]
        panel = (q.get('panel') or [''])[0]
        self._send(200, render_page(self.server.csrf, msg, panel))
'''
new = '''    def do_GET(self):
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
                self._send(200, json.dumps(job, ensure_ascii=False), 'application/json; charset=utf-8')
                return
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            msg = (q.get('msg') or [''])[0]
            self._send(200, render_page(self.server.csrf, msg))
        except Exception as e:
            self._send(500, '页面读取失败: %s' % html.escape(str(e)))
'''
assert old in s
s = s.replace(old, new)

old = '''    def _read_form(self):
        length = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(length).decode('utf-8', 'replace') if length else ''
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
'''
new = '''    def _read_form(self):
        raw_len = self.headers.get('Content-Length') or '0'
        try:
            length = int(raw_len)
        except (TypeError, ValueError):
            raise ValueError('非法 Content-Length')
        if length < 0 or length > 1024 * 1024:
            raise ValueError('Content-Length 超出允许范围')
        raw = self.rfile.read(length).decode('utf-8', 'replace') if length else ''
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
'''
assert old in s
s = s.replace(old, new)

old = '''    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        form = self._read_form()
        if form.get('csrf') != self.server.csrf:'''
new = '''    def do_POST(self):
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
        if form.get('csrf') != self.server.csrf:'''
assert old in s
s = s.replace(old, new)

# remove dead initial_panel token
s = s.replace("            ('{{initial_panel}}', (\"showPanel('%s');\" % panel) if panel in ('run', 'server', 'repair') else ''),\n", "")
s = s.replace("def render_page(csrf, message='', panel=''):", "def render_page(csrf, message=''):")

p.write_text(s, encoding='utf-8')
print('webui core patched')
