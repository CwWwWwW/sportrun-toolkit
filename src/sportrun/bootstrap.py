#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SportRun 工具链一键重建（bootstrap）
目标：在一台"什么都没有"的机器上，自动重建本项目所需的全部东西：
  1. Python 依赖（pycryptodome/requests/pefile/capstone）
  2. Node.js（缺失时自动下载便携版）
  3. WMPFDebugger（Frida + CDP 调试器，缺失时自动下载 + npm install）
  4. 从本机微信缓存的小程序包中提取 datakey/linekey/schoolkey（无需账号）
  5. 为当前微信 WMPF 版本生成 Frida 偏移配置（flue_universal.py）
  6. 启动调试器 → 引导用户点开 SportRun → CDP 调 wx.login → 换 openid/userid
  7. 解包源码、重建 83 接口注册表、生成文档、跑 smoke 自检
需要用户配合的只有"点击"类动作：登录微信、打开 SportRun 小程序、按提示回车。
用法：
  python bootstrap.py --check   # 只检查当前缺什么，不改动
  python bootstrap.py           # 交互式一键重建
"""
import argparse, hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path

from . import proxy_bridge
from .paths import ROOT as BASE
TOOLS = BASE / 'tools'
WORK = BASE / 'work'
CFG = BASE / 'config/sportrun.json'
SRC = BASE / 'src'
ENV = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get('PYTHONPATH', ''),
           PIP_NO_CACHE_DIR='1', PYTHONDONTWRITEBYTECODE='1',
           NPM_CONFIG_UPDATE_NOTIFIER='false', NPM_CONFIG_FUND='false', NPM_CONFIG_AUDIT='false')
APPID = 'wx38e861eeabefe867'
PY = sys.executable or 'python'
GH_DEPS = ['pycryptodome', 'requests', 'pefile', 'capstone']
def log(msg):
    print('[bootstrap] %s' % msg, flush=True)


def _load_wmpfdbg_pin():
    """读取锁定的 WMPFDebugger commit（供应链固定版本；失败不回落 main）。"""
    pin_path = BASE / 'tools' / 'WMPFDEBUGGER_PIN.json'
    try:
        data = json.loads(pin_path.read_text(encoding='utf-8'))
        url = data.get('archive_url') or (
            'https://codeload.github.com/%s/zip/%s' % (data['repo'], data['ref']))
        return url, data.get('ref', ''), (data.get('sha256') or '').lower()
    except Exception as e:
        log('无法读取 WMPFDebugger 固定版本文件: %s (%s)' % (pin_path, e))
        log('为安全起见不会回退到 main 分支；请恢复 tools/WMPFDEBUGGER_PIN.json 后再重建。')
        return None, '', ''


WMPFDBG_URL, WMPFDBG_REF, WMPFDBG_SHA = _load_wmpfdbg_pin()


def ask(msg, default='y'):
    try:
        v = input('%s [%s]: ' % (msg, default)).strip().lower()
        return v or default
    except EOFError:
        return default


def run(cmd, cwd=None, env=None, timeout=1800, capture=True):
    env = env or ENV
    log('运行: %s' % (' '.join(str(c) for c in cmd)))
    kw = dict(cwd=str(cwd) if cwd else None, text=True, errors='replace', timeout=timeout,
              env=env, stdout=subprocess.PIPE if capture else None,
              stderr=subprocess.STDOUT if capture else None)
    try:
        p = subprocess.run([str(c) for c in cmd], **kw)
        if capture and p.stdout:
            print(p.stdout[-1500:])
        return p.returncode
    except Exception as e:
        log('命令失败: %s' % e)
        return -1



def _run_py_module(module_name, argv=None, cwd=None, timeout=300):
    """frozen 下不能 re-run sportrun.exe，改为进程内调用模块 main。"""
    if _frozen():
        import importlib
        import inspect
        try:
            mod = importlib.import_module('sportrun.' + module_name)
            fn = getattr(mod, 'main')
            try:
                accepts = 'argv' in inspect.signature(fn).parameters
            except Exception:
                accepts = False
            rc = fn(argv or []) if accepts else fn()
            return int(rc or 0)
        except SystemExit as e:
            return int(e.code or 0)
        except Exception as e:
            log('模块 %s 执行失败: %s' % (module_name, e))
            return 1
    return run([PY, '-m', 'sportrun.' + module_name] + list(argv or []), cwd=cwd or BASE, timeout=timeout)


def _run_tool_script(script, args=None, timeout=600):
    """frozen 下用 runpy 执行随包 tools 脚本；源码模式走子进程。"""
    script = Path(script)
    args = list(args or [])
    if not script.exists():
        log('缺少工具脚本: %s' % script)
        return 1
    if _frozen():
        import runpy
        old = sys.argv
        try:
            sys.argv = [str(script)] + args
            runpy.run_path(str(script), run_name='__main__')
            return 0
        except SystemExit as e:
            return int(e.code or 0)
        except Exception as e:
            log('工具脚本 %s 执行失败: %s' % (script.name, e))
            return 1
        finally:
            sys.argv = old
    return run([PY, str(script)] + args, cwd=BASE, timeout=timeout)


def py_ok(module):
    try:
        __import__(module)
        return True
    except Exception:
        return False


def _frozen():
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


def node_version(path):
    try:
        out = subprocess.run([str(path), '--version'], capture_output=True, text=True, errors='replace', timeout=20).stdout.strip()
        m = re.match(r'v(\d+)\.', out)
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


def find_node():
    p = shutil.which('node')
    if p and node_version(p) >= 22:
        return Path(p)
    portable = sorted(WORK.glob('node-v*-win-x64/node.exe')) if WORK.exists() else []
    for p in portable:
        if node_version(p) >= 22:
            return p
    return None


def _project_proxy_candidates():
    try:
        from . import config as config_mod
        cfg = config_mod.load_strict()
    except Exception:
        cfg = {}
    return proxy_bridge.request_proxy_candidates(cfg)


def _urllib_opener(proxies):
    proxy_url = next((v for v in (proxies or {}).values() if v), '')
    return urllib.request.build_opener(
        urllib.request.ProxyHandler(proxies if proxy_url else {})
    ), proxy_url


def _read_url(url, timeout=60):
    last = None
    for proxies in _project_proxy_candidates():
        try:
            opener, _proxy_url = _urllib_opener(proxies)
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with opener.open(req, timeout=timeout) as response:
                return response.read()
        except Exception as exc:
            last = exc
    raise last


def download(url, out, timeout=600):
    """通过统一转发接口下载；显式配置固定出口，自动模式优先 Clash。"""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for proxies in _project_proxy_candidates():
        proxy_url = next((v for v in (proxies or {}).values() if v), '')
        label = proxy_bridge.redact_proxy_url(proxy_url) if proxy_url else 'direct'
        try:
            opener, _proxy_url = _urllib_opener(proxies)
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with opener.open(req, timeout=timeout) as r, open(out, 'wb') as f:
                shutil.copyfileobj(r, f)
            log('下载成功: %s (%d bytes)' % (url, out.stat().st_size))
            return True
        except Exception as e:
            log('下载失败(%s): %s' % (label, e))
    return False




def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _audit(kind, detail):
    try:
        from . import opsec
        opsec.audit_event(kind, detail)
    except Exception:
        pass


def _verify_node_checksum(version, name, zip_path):
    """用官方 SHASUMS256.txt 校验 Node 安装包；校验失败返回 False。"""
    url = 'https://nodejs.org/dist/%s/SHASUMS256.txt' % version
    try:
        text = _read_url(url, timeout=60).decode('utf-8', 'replace')
        expected = None
        for line in text.splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip('*') == name + '.zip':
                expected = parts[0].lower()
                break
        actual = _sha256_file(zip_path)
        ok = bool(expected) and expected == actual
        _audit('download', {'file': name + '.zip', 'sha256': actual, 'verified': ok, 'source': url})
        return ok
    except Exception as e:
        _audit('download', {'file': name + '.zip', 'sha256': _sha256_file(zip_path), 'verified': 'unknown', 'error': str(e)})
        return None

def ensure_node(do):
    p = find_node()
    if p:
        log('Node 可用: %s (%s)' % (p, p))
        return p
    log('未找到 Node.js 22+')
    if not do:
        return None
    log('尝试下载 Node.js 便携版...')
    version = None
    try:
        idx = json.loads(_read_url('https://nodejs.org/dist/index.json', timeout=60).decode())
        for item in idx:
            if item.get('lts'):
                version = item['version']
                break
    except Exception as e:
        log('获取 Node 版本失败: %s' % e)
    if not version:
        version = 'v22.20.0'
    name = 'node-%s-win-x64' % version
    zip_path = WORK / ('%s.zip' % name)
    if not download('https://nodejs.org/dist/%s/%s.zip' % (version, name), zip_path):
        log('Node 自动下载失败，请手动安装 Node.js 22+：https://nodejs.org/')
        return None
    chk = _verify_node_checksum(version, name, zip_path)
    if chk is False:
        log('Node 安装包 SHA256 校验失败，已终止下载流程')
        zip_path.unlink(missing_ok=True)
        return None
    if chk is None:
        log('未取到官方校验文件，已记录 SHA256 供人工核对')
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(WORK)
    try:
        zip_path.unlink()
    except Exception:
        pass
    node = WORK / name / 'node.exe'
    log('Node 就绪: %s' % node)
    return node if node.exists() else None


def npm_cmd(node):
    if not node:
        return None
    d = Path(node).parent
    for name in ('npm.cmd', 'npm'):
        p = d / name
        if p.exists():
            return p
    return shutil.which('npm')


def _locate_wmpfdbg_extracted(root):
    """在 work/ 下寻找 WMPFDebugger-* 解压目录（codeload 按 commit 命名）。"""
    try:
        cands = [p for p in Path(root).glob('WMPFDebugger-*') if p.is_dir()]
    except Exception:
        return None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0] if cands else None


def ensure_wmpfdebugger(node, do):
    dbg = WORK / 'WMPFDebugger-main'
    if (dbg / 'src' / 'index.ts').exists() and (dbg / 'frida' / 'hook.js').exists():
        log('WMPFDebugger 源码已存在: %s' % dbg)
    else:
        log('缺少 WMPFDebugger 源码')
        if not do:
            return dbg if (dbg / 'src' / 'index.ts').exists() else None
        if not WMPFDBG_URL:
            log('WMPFDebugger 固定版本未知（缺少 pin 文件），已中止下载，避免拉取未固定代码。')
            return None
        zip_path = WORK / 'WMPFDebugger.zip'
        if not download(WMPFDBG_URL, zip_path):
            log('WMPFDebugger 下载失败（需要能访问 GitHub）')
            return None
        if WMPFDBG_SHA:
            actual = _sha256_file(zip_path)
            if actual.lower() != WMPFDBG_SHA:
                log('WMPFDebugger 校验失败：期望 %s，实际 %s' % (WMPFDBG_SHA, actual))
                try:
                    zip_path.unlink()
                except Exception:
                    pass
                return None
            log('WMPFDebugger 压缩包 SHA256 校验通过')
        else:
            log('警告：pin 文件未提供 sha256，跳过压缩包校验')
        WORK.mkdir(exist_ok=True)
        _audit('download', {'file': 'WMPFDebugger.zip', 'sha256': _sha256_file(zip_path), 'source': WMPFDBG_URL})
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(WORK)
        try:
            zip_path.unlink()
        except Exception:
            pass
        # codeload 按 commit 打包，解压目录为 WMPFDebugger-<sha>；统一重命名到固定路径
        found = _locate_wmpfdbg_extracted(WORK)
        if found is not None:
            if found != dbg:
                try:
                    if dbg.exists():
                        shutil.rmtree(dbg)
                    found.rename(dbg)
                    log('WMPFDebugger 解压目录已规范为: %s' % dbg)
                except Exception as e:
                    log('解压目录重命名失败: %s' % e)
        else:
            log('解压后未找到 WMPFDebugger-* 目录，请检查下载包')
        log('WMPFDebugger 解压完成（已删除下载压缩包）')
    if not (dbg / 'node_modules' / 'frida').exists():
        log('安装 WMPFDebugger 依赖（frida、protobufjs、ws、tsx）...')
        if not do:
            return dbg
        npm = npm_cmd(node)
        if not npm:
            log('未找到 npm'); return None
        env = dict(os.environ)
        if node:
            env['PATH'] = str(Path(node).parent) + os.pathsep + env.get('PATH', '')
        if run([npm, 'install', '--no-fund', '--no-audit'], cwd=dbg, env=env) != 0:
            log('npm install 失败'); return None
    log('WMPFDebugger 就绪')
    return dbg


def find_wmpf_runtime():
    root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/xplugin/plugins/RadiumWMPF'
    if not root.exists():
        root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/XPlugin/Plugins/RadiumWMPF'
    best = None
    for d in root.glob('*'):
        rt = d / 'extracted' / 'runtime'
        if (rt / 'flue.dll').exists() and d.name.isdigit():
            ver = int(d.name)
            if best is None or ver > best[1]:
                best = (rt, ver)
    return best


def ensure_offsets(dbg, runtime_dir, version, do):
    cfg_dir = dbg / 'frida' / 'config' / 'win32'
    target = cfg_dir / ('addresses.%d.json' % version)
    if target.exists():
        log('Frida 偏移配置已存在: %s' % target.name)
        return True
    log('缺少 WMPF %d 的 Frida 偏移配置，尝试用 flue_universal.py 生成' % version)
    if not do:
        return False
    gen = TOOLS / 'flue_universal.py'
    if not gen.exists():
        log('缺少 %s' % gen); return False
    gen_dir = WORK / 'generated_configs'
    rc = _run_tool_script(gen, [str(runtime_dir), '--output-dir', str(gen_dir)])
    cand = gen_dir / ('addresses.%d.json' % version)
    if rc != 0 or not cand.exists():
        log('偏移生成失败，请手动适配 WMPF %d' % version); return False
    cfg_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cand, target)
    log('偏移配置已写入: %s' % target)
    return True


def port_open(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def start_debugger(dbg, node, do):
    if port_open(62000):
        log('检测到 62000 端口已有调试器在运行，复用')
        return None
    if not do:
        return None
    env = dict(os.environ)
    if node:
        env['PATH'] = str(Path(node).parent) + os.pathsep + env.get('PATH', '')
    env.setdefault('HTTP_PROXY', os.environ.get('HTTP_PROXY', ''))
    out = open(WORK / 'bootstrap_debugger.log', 'w', encoding='utf-8')
    proc = subprocess.Popen([str(node or 'node'), '--import', 'tsx', str(dbg / 'src' / 'index.ts')],
                            cwd=str(dbg), stdout=out, stderr=subprocess.STDOUT, env=env)
    for _ in range(60):
        time.sleep(1)
        if port_open(62000) and port_open(9421):
            log('调试服务器已启动 (9421/62000)')
            return proc
        if proc.poll() is not None:
            break
    log('调试器启动失败，日志: %s' % (WORK / 'bootstrap_debugger.log'))
    return proc


def find_cached_packages():
    root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'
    hits = []
    for u in root.glob('*'):
        p = u / 'applet/packages' / APPID
        if p.exists():
            hits.extend([x for x in p.rglob('*.wxapkg')])
    return hits


def ensure_packages(do):
    pkgs = find_cached_packages()
    if pkgs:
        log('检测到小程序缓存包: %s' % ', '.join(sorted(set(p.name for p in pkgs))))
        return True
    log('本机还没有 SportRun 小程序缓存包')
    if not do:
        return False
    log('请在 PC 微信里搜索并打开一次 SportRun 小程序（点击动作需要你手动完成），然后回到这里按回车。')
    ask('打开完成后按回车继续', 'ok')
    for _ in range(120):
        if find_cached_packages():
            log('已检测到小程序包')
            return True
        time.sleep(2)
    log('仍未检测到小程序包')
    return False


def prepare_sources():
    """把缓存包解包到 app_src_v58 / app_src_module_run 供接口提取使用。"""

    root = Path(os.environ.get('APPDATA', '')) / 'Tencent/xwechat/radium/users'
    ver_dirs = []
    for u in root.glob('*'):
        p = u / 'applet/packages' / APPID
        if p.exists():
            ver_dirs.extend([d for d in p.iterdir() if d.is_dir()])
    if not ver_dirs:
        return False
    ver_dir = sorted(ver_dirs, key=lambda d: int(d.name) if d.name.isdigit() else 0)[-1]
    ok = True
    app = ver_dir / '__APP__.wxapkg'
    if app.exists():
        _run_py_module('wxapkg', ['unpack', str(app), str(BASE / 'app_src_v58'), '--appid', APPID], cwd=BASE)
    else:
        ok = False
    sub = ver_dir / '_module-run_.wxapkg'
    if sub.exists():
        _run_py_module('wxapkg', ['unpack', str(sub), str(BASE / 'app_src_module_run'), '--appid', APPID], cwd=BASE)
    return ok


def rebuild_registry():
    ok = True
    for script in ('dump_endpoints.py', 'extract_api_spec.py', 'build_registry.py', 'gen_api_doc.py'):
        p = TOOLS / script
        if p.exists():
            if _run_tool_script(p) != 0:
                ok = False
        else:
            log('缺少 %s' % script); ok = False
    return ok


def refresh_credentials_interactive(do):
    log('==== 获取 openid/userid ====')
    log('需要你配合点击：1) 保持 PC 微信已登录；2) 在微信里打开 SportRun（或右键小程序卡片"重新进入"）。')
    if not do:
        return False
    ask('SportRun 已打开后按回车继续', 'ok')
    rc = _run_py_module('credentials', cwd=BASE, timeout=180)
    if rc == 0:
        log('openid/userid 获取成功')
        return True
    log('获取失败。请确认 WMPFDebugger 已运行、小程序是本次打开（可在小程序菜单里点"重新进入小程序"）后重试。')
    return False


def verify(do):
    log('==== 自检 ====')
    if not do:
        return False
    rc1 = _run_py_module('api', ['--smoke'], cwd=BASE, timeout=300)
    rc2 = _run_py_module('runner', ['--check'], cwd=BASE, timeout=180)
    return rc1 == 0 and rc2 == 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sportrun bootstrap')
    ap.add_argument('--check', action='store_true', help='只检查现状，不下载/不修改')
    ap.add_argument('--skip-credentials', action='store_true', help='只重建 key/接口，不重新登录')
    args = ap.parse_args(argv)
    do = not args.check
    log('模式: %s' % ('只检查' if args.check else '执行重建'))
    ok = {}
    ok['python'] = ensure_python_deps(do)
    node = ensure_node(do)
    ok['node'] = bool(node)
    dbg = ensure_wmpfdebugger(node, do)
    ok['wmpfdebugger'] = bool(dbg)
    runtime = find_wmpf_runtime()
    ok['wmpf_runtime'] = bool(runtime)
    if runtime and dbg:
        ok['offsets'] = ensure_offsets(dbg, runtime[0], runtime[1], do)
    else:
        ok['offsets'] = False
    if do and dbg and node:
        ok['debugger_started'] = start_debugger(dbg, node, True) is not None or port_open(62000)
    elif not do:
        ok['debugger_running'] = port_open(62000)
    ok['packages'] = ensure_packages(do)
    if ok['packages'] and do:
        ok['keys'] = _run_py_module('keys', cwd=BASE, timeout=180) == 0
        ok['sources'] = prepare_sources()
        ok['registry'] = rebuild_registry()
        if not args.skip_credentials:
            ok['credentials'] = refresh_credentials_interactive(do)
        ok['verify'] = verify(do)
    elif ok['packages']:
        cfg = {}
        try:
            import json as _json
            cfg = _json.loads(CFG.read_text(encoding='utf-8'))
        except Exception:
            pass
        ok['keys_present'] = all(bool(cfg.get(k)) for k in ('datakey', 'linekey'))
        ok['credentials_present'] = all(bool(cfg.get(k)) for k in ('openid', 'userid'))
        ok['sources'] = (BASE / 'app_src_v58/app-service.js').exists()
        ok['registry'] = (BASE / 'data/sportrun_endpoints.json').exists()
    log('==== 结果 ====')
    for k, v in ok.items():
        log('%-20s %s' % (k, 'OK' if v else 'FAIL/缺失'))
    required = [k for k in ok.keys() if k != 'debugger_running']
    if all(ok[k] for k in required):
        if do:
            try:
                from . import privacy
                log('配置加固: %s' % privacy.harden_config())
                log('日志脱敏: %s' % json.dumps(privacy.scrub_logs(), ensure_ascii=False)[:300])
            except Exception as e:
                log('隐私加固步骤失败（不影响主流程）: %s' % e)
        _audit('bootstrap', {'ok': True, 'profile': {'brand': json.loads(CFG.read_text(encoding='utf-8')).get('brand') if CFG.exists() else None}})
        log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')
        return 0
    log('存在未完成项，请按上面提示处理（缺 Node/微信未登录/未打开小程序等）。')
    return 1


if __name__ == '__main__':
    sys.exit(main())
