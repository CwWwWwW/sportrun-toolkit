from pathlib import Path

# ---------- privacy.py: robust subprocess text helper ----------
p = Path('src/sportrun/privacy.py')
s = p.read_text(encoding='utf-8')
s = s.replace('''def mask_text(s):''', '''def decode_bytes(data):
    """Windows 本地化工具(icacls/schtasks 等)输出可能是 GBK，统一安全解码。"""
    if data is None:
        return ''
    if isinstance(data, str):
        return data
    for enc in ('utf-8', 'mbcs', 'gbk'):
        try:
            return data.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return data.decode('utf-8', 'replace')


def run_text(cmd, timeout=30, cwd=None):
    """执行命令并安全解码输出（不抛 UnicodeDecodeError）。"""
    try:
        p = subprocess.run([str(c) for c in cmd], capture_output=True, timeout=timeout, cwd=cwd)
        return decode_bytes((p.stdout or b'') + (p.stderr or b''))
    except Exception as e:
        return 'ERROR: %s' % e


def mask_text(s):''')
s = s.replace('''        try:
            r = subprocess.run(c, capture_output=True, text=True, timeout=30)
            out.append((r.stdout or r.stderr).strip())
        except Exception as e:
            out.append(str(e))''', '''        out.append(run_text(c).strip())''')
s = s.replace('''    try:
        r = subprocess.run(['icacls', str(CONFIG)], capture_output=True, text=True, timeout=20)
        report['config']['acl'] = (r.stdout or '').strip().splitlines()[:4]
    except Exception:
        report['config']['acl'] = 'n/a' ''', '''    report['config']['acl'] = run_text(['icacls', str(CONFIG)]).strip().splitlines()[:4] or 'n/a' ''')
s = s.replace('''    try:
        subprocess.run(['powershell', '-NoProfile', '-Command', 'Set-Clipboard -Value ""'],
                       capture_output=True, timeout=20)
        return 'clipboard cleared'
    except Exception as e:
        return 'clipboard clear failed: %s' % e''', '''    return run_text(['powershell', '-NoProfile', '-Command', 'Set-Clipboard -Value ""']) and 'clipboard cleared' ''')
p.write_text(s, encoding='utf-8')
print('privacy patched')

# ---------- opsec.py: schtasks decode via privacy.run_text ----------
p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
s = s.replace('''        r = subprocess.run(['schtasks', '/Query', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=30)
        import csv, io
        for row in csv.reader(io.StringIO(r.stdout or '')):''', '''        from . import privacy
        text = privacy.run_text(['schtasks', '/Query', '/FO', 'CSV', '/NH'])
        import csv, io
        for row in csv.reader(io.StringIO(text)):''')
p.write_text(s, encoding='utf-8')
print('opsec patched')

# ---------- autoflow.py: init wizard output + preflight ordering ----------
p = Path('src/sportrun/autoflow.py')
s = p.read_text(encoding='utf-8')
s = s.replace('''            r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)],
                               capture_output=True, text=True, timeout=120)
            print('计划任务:', (r.stdout or r.stderr).strip()[:500])''', '''            print('计划任务:', privacy.run_text(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script)], timeout=120)[:500])''')
s = s.replace('''    pf = preflight()
    if pf['profile_issues']:
        print('  [警告] 设备指纹不一致: %s' % pf['profile_issues'])
    if not pf['audit'].get('ok', True):
        print('  [警告] 审计链校验失败，请运行 sportrun opsec --audit-verify')
    kind, start = state
    if kind.startswith('wait_') and not opts.now:
        remain = (start - datetime.now()).total_seconds()
        if not (opts.wait or remain <= 3600):
            print('下个窗口: %s（约 %.1f 小时后）' % (start.strftime('%m-%d %H:%M'), remain / 3600.0))
            print('查看状态: sportrun status')
            print('立即开始值守等待: sportrun --wait')
            print('日常全自动: 由计划任务在窗口前自动启动（06:58 / 09:05）')
            return 0''', '''    kind, start = state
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
    if kind.startswith('wait_') and not opts.now:''')
p.write_text(s, encoding='utf-8')
print('autoflow patched')

# ---------- bootstrap/credentials: avoid reader-thread decode crash ----------
for path in ('src/sportrun/bootstrap.py', 'src/sportrun/credentials.py'):
    q = Path(path); t = q.read_text(encoding='utf-8')
    t = t.replace('text=True', "text=True, errors='replace'")
    q.write_text(t, encoding='utf-8')
    print('patched subprocess decode:', path)
