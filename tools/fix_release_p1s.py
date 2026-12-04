from pathlib import Path

# bootstrap pin path + no main fallback
p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
old = """def _load_wmpfdbg_pin():
    \"\"\"读取源码锁定的 WMPFDebugger commit（供应链固定版本）。\"\"\"
    pin_path = Path(__file__).resolve().parents[2] / 'tools' / 'WMPFDEBUGGER_PIN.json'
    try:
        data = json.loads(pin_path.read_text(encoding='utf-8'))
        url = data.get('archive_url') or (
            'https://codeload.github.com/%s/zip/%s' % (data['repo'], data['ref']))
        return url, data.get('ref', '')
    except Exception:
        return ('https://codeload.github.com/evi0s/WMPFDebugger/zip/refs/heads/main', 'main')
"""
new = """def _load_wmpfdbg_pin():
    \"\"\"读取锁定的 WMPFDebugger commit（供应链固定版本；失败不回落 main）。\"\"\"
    pin_path = BASE / 'tools' / 'WMPFDEBUGGER_PIN.json'
    try:
        data = json.loads(pin_path.read_text(encoding='utf-8'))
        url = data.get('archive_url') or (
            'https://codeload.github.com/%s/zip/%s' % (data['repo'], data['ref']))
        return url, data.get('ref', '')
    except Exception as e:
        log('无法读取 WMPFDebugger 固定版本文件: %s (%s)' % (pin_path, e))
        log('为安全起见不会回退到 main 分支；请恢复 tools/WMPFDEBUGGER_PIN.json 后再重建。')
        return None, ''
"""
assert old in s
s = s.replace(old, new)

# frozen-aware python deps
old = """def ensure_python_deps(do):
    missing = []
    if not py_ok('Crypto'):
        missing.append('pycryptodome')
    if not py_ok('requests'):
        missing.append('requests')
    if not py_ok('pefile'):
        missing.append('pefile')
    if not py_ok('capstone'):
        missing.append('capstone')
    if not missing:
        log('Python 依赖齐全')
        return True
    log('缺少 Python 依赖: %s' % ', '.join(missing))
    if not do:
        return False
    return run([PY, '-m', 'pip', 'install', '--disable-pip-version-check'] + missing) == 0
"""
new = """def _frozen():
    return bool(getattr(sys, 'frozen', False))


def ensure_python_deps(do):
    missing = []
    for mod, pkg in (('Crypto', 'pycryptodome'), ('requests', 'requests')):
        if not py_ok(mod):
            missing.append(pkg)
    if missing:
        log('缺少 Python 运行依赖: %s' % ', '.join(missing))
        if not do:
            return False
        if _frozen():
            log('绿色版无法用 pip 安装依赖；请改用源码版: pip install -e ".[tools]"')
            return False
        return run([PY, '-m', 'pip', 'install', '--disable-pip-version-check'] + missing) == 0
    if _frozen():
        log('Python 运行依赖齐全（绿色版内置）')
        log('提示：pefile/capstone 仅源码版重建偏移时使用，绿色版跳过')
        return True
    tools_missing = [pkg for mod, pkg in (('pefile', 'pefile'), ('capstone', 'capstone')) if not py_ok(mod)]
    if not tools_missing:
        log('Python 依赖齐全')
        return True
    log('缺少可选工具依赖: %s' % ', '.join(tools_missing))
    if not do:
        return False
    return run([PY, '-m', 'pip', 'install', '--disable-pip-version-check'] + tools_missing) == 0
"""
assert old in s
s = s.replace(old, new)

# guard downloader when pin unavailable
old = """        zip_path = WORK / 'WMPFDebugger.zip'
        if not download(WMPFDBG_URL, zip_path):"""
new = """        if not WMPFDBG_URL:
            log('WMPFDebugger 固定版本未知（缺少 pin 文件），已中止下载，避免拉取未固定代码。')
            return None
        zip_path = WORK / 'WMPFDebugger.zip'
        if not download(WMPFDBG_URL, zip_path):"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('bootstrap patched')

# doctor frozen-aware deps
p = Path('src/sportrun/doctor.py')
s = p.read_text(encoding='utf-8')
old = """def check_python_deps():
    missing = []
    for mod, pkg in (('Crypto', 'pycryptodome'), ('requests', 'requests'), ('pefile', 'pefile'), ('capstone', 'capstone')):
        try:
            __import__(mod)
        except Exception:
            missing.append(pkg)
    return {'name': 'python-deps', 'status': 'ok' if not missing else 'fail',
            'detail': '齐全' if not missing else '缺少: %s' % ', '.join(missing),
            'hint': 'sportrun bootstrap' if missing else ''}
"""
new = """def _frozen():
    return bool(getattr(sys, 'frozen', False))


def check_python_deps():
    mods = [('Crypto', 'pycryptodome'), ('requests', 'requests')]
    if not _frozen():
        mods += [('pefile', 'pefile'), ('capstone', 'capstone')]
    missing = []
    for mod, pkg in mods:
        try:
            __import__(mod)
        except Exception:
            missing.append(pkg)
    detail = '齐全' if not missing else '缺少: %s' % ', '.join(missing)
    if _frozen() and not missing:
        detail = '运行依赖齐全（绿色版内置；pefile/capstone 仅源码重建需要）'
    return {'name': 'python-deps', 'status': 'ok' if not missing else 'fail',
            'detail': detail,
            'hint': '' if not missing else ('改用源码版安装依赖' if _frozen() else 'sportrun bootstrap')}
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('doctor patched')

# launcher: single browser open, forward --no-browser
p = Path('src/sportrun/launcher.py')
s = p.read_text(encoding='utf-8')
s = s.replace("import socket, sys, traceback, webbrowser", "import socket, sys, traceback")
old = """    from . import webui
    port = _free_port()
    args = ['--port', str(port)]
    if '--no-browser' not in argv:
        try:
            webbrowser.open('http://127.0.0.1:%d/' % port)
        except Exception:
            pass
    return webui.main(args)"""
new = """    from . import webui
    port = _free_port()
    args = ['--port', str(port)]
    if '--no-browser' in argv:
        args.append('--no-browser')
    return webui.main(args)"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('launcher patched')
