from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for old, new in pairs:
        if old not in s:
            print('WARN missing in %s: %r' % (path, old[:80]))
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('patched', path)

# runner.py
patch('src/sportrun/runner.py', [
 ("WORK = Path(__file__).resolve().parent\n_CFG_PATH = WORK / 'sportrun_config.json'",
  "ROOT = Path(__file__).resolve().parents[2]\nWORK = ROOT / 'work'\n_CFG_PATH = ROOT / 'config/sportrun.json'"),
 ("LOG = WORK / 'sportrun_auto.log'\nSTATE = WORK / 'sportrun_state.json'",
  "WORK.mkdir(parents=True, exist_ok=True)\nLOG = WORK / 'sportrun_auto.log'\nSTATE = WORK / 'sportrun_state.json'"),
])

# api.py
patch('src/sportrun/api.py', [
 ("BASE_DIR = Path(__file__).resolve().parent\nCONFIG_PATH = BASE_DIR / 'sportrun_config.json'\nREGISTRY_PATH = BASE_DIR / 'sportrun_endpoints.json'",
  "BASE_DIR = Path(__file__).resolve().parents[2]\nCONFIG_PATH = BASE_DIR / 'config/sportrun.json'\nREGISTRY_PATH = BASE_DIR / 'data/sportrun_endpoints.json'"),
])

# verify.py
patch('src/sportrun/verify.py', [
 ("sys.path.insert(0, str(Path(__file__).resolve().parent))\nimport sportrun_auto as A\n\nOUT = Path(__file__).resolve().parent / 'verify_result.json'",
  "from . import runner as A\n\nOUT = A.WORK / 'verify_result.json'"),
])

# morning.py
patch('src/sportrun/morning.py', [
 ("sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nimport sportrun_auto as A",
  "from . import runner as A"),
])

# keys.py
patch('src/sportrun/keys.py', [
 ("BASE = Path(__file__).resolve().parent.parent\nsys.path.insert(0, str(BASE / 'tools'))\nimport srlib  # noqa\n\nAPPID = 'wx38e861eeabefe867'\nCACHE = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'\nCFG_PATH = BASE / 'sportrun_config.json'",
  "ROOT = Path(__file__).resolve().parents[2]\nfrom . import srlib  # noqa\n\nAPPID = 'wx38e861eeabefe867'\nCACHE = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'\nCFG_PATH = ROOT / 'config/sportrun.json'"),
])

# credentials.py
patch('src/sportrun/credentials.py', [
 ("BASE = Path(__file__).resolve().parent.parent\nsys.path.insert(0, str(BASE))\nimport sportrun_auto as A\n\nCFG_PATH = BASE / 'sportrun_config.json'",
  "ROOT = Path(__file__).resolve().parents[2]\nfrom . import runner as A\n\nCFG_PATH = ROOT / 'config/sportrun.json'"),
 ("node = subprocess.run(['node', str(BASE / 'tools' / 'cdp_wxlogin.js')],",
  "node = subprocess.run(['node', str(ROOT / 'tools' / 'cdp_wxlogin.js')],"),
])

# bootstrap.py
patch('src/sportrun/bootstrap.py', [
 ("BASE = Path(__file__).resolve().parent\nTOOLS = BASE / 'tools'\nWORK = BASE / 'work'\nCFG = BASE / 'sportrun_config.json'",
  "BASE = Path(__file__).resolve().parents[2]\nTOOLS = BASE / 'tools'\nWORK = BASE / 'work'\nCFG = BASE / 'config/sportrun.json'\nSRC = BASE / 'src'\nENV = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get('PYTHONPATH', ''))"),
 ("def run(cmd, cwd=None, env=None, timeout=1800, capture=True):",
  "def run(cmd, cwd=None, env=None, timeout=1800, capture=True):\n    env = env or ENV"),
 ("run([PY, tool, 'unpack', str(app), str(BASE / 'app_src_v58'), '--appid', APPID])",
  "run([PY, '-m', 'sportrun.wxapkg', 'unpack', str(app), str(BASE / 'app_src_v58'), '--appid', APPID], cwd=BASE)"),
 ("run([PY, tool, 'unpack', str(sub), str(BASE / 'app_src_module_run'), '--appid', APPID])",
  "run([PY, '-m', 'sportrun.wxapkg', 'unpack', str(sub), str(BASE / 'app_src_module_run'), '--appid', APPID], cwd=BASE)"),
 ("    tool = TOOLS / 'wxapkg_tool.py'\n    if not tool.exists():\n        log('缺少 wxapkg_tool.py'); return False",
  ""),
 ("rc = run([PY, str(TOOLS / 'refresh_credentials.py')], cwd=BASE, timeout=180)",
  "rc = run([PY, '-m', 'sportrun.credentials'], cwd=BASE, timeout=180)"),
 ("rc1 = run([PY, str(BASE / 'sportrun_api.py'), '--smoke'], cwd=BASE, timeout=300)",
  "rc1 = run([PY, '-m', 'sportrun.api', '--smoke'], cwd=BASE, timeout=300)"),
 ("rc2 = run([PY, str(BASE / 'sportrun_auto.py'), '--check'], cwd=BASE, timeout=180)",
  "rc2 = run([PY, '-m', 'sportrun.runner', '--check'], cwd=BASE, timeout=180)"),
 ("ok['keys'] = run([PY, str(TOOLS / 'refresh_keys.py')], cwd=BASE, timeout=180) == 0",
  "ok['keys'] = run([PY, '-m', 'sportrun.keys'], cwd=BASE, timeout=180) == 0"),
])
