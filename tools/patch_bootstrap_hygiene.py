from pathlib import Path
p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')

s = s.replace('import argparse, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, zipfile',
              'import argparse, hashlib, json, os, re, shutil, socket, subprocess, sys, time, urllib.request, zipfile')
s = s.replace("ENV = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get('PYTHONPATH', ''))",
              "ENV = dict(os.environ, PYTHONPATH=str(SRC) + os.pathsep + os.environ.get('PYTHONPATH', ''),\n           PIP_NO_CACHE_DIR='1', PYTHONDONTWRITEBYTECODE='1',\n           NPM_CONFIG_UPDATE_NOTIFIER='false', NPM_CONFIG_FUND='false', NPM_CONFIG_AUDIT='false')")

helper = '''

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
        with urllib.request.urlopen(url, timeout=60) as r:
            text = r.read().decode('utf-8', 'replace')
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

'''
anchor = 'def ensure_node(do):'
s = s.replace(anchor, helper + anchor)

old_node = """    with zipfile.ZipFile(zip_path) as z:
        z.extractall(WORK)
    node = WORK / name / 'node.exe'
    log('Node 就绪: %s' % node)
    return node if node.exists() else None"""
new_node = """    chk = _verify_node_checksum(version, name, zip_path)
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
    return node if node.exists() else None"""
assert old_node in s
s = s.replace(old_node, new_node)

old_dbg = """        WORK.mkdir(exist_ok=True)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(WORK)
        log('WMPFDebugger 解压完成')"""
new_dbg = """        WORK.mkdir(exist_ok=True)
        _audit('download', {'file': 'WMPFDebugger.zip', 'sha256': _sha256_file(zip_path), 'source': WMPFDBG_URL})
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(WORK)
        try:
            zip_path.unlink()
        except Exception:
            pass
        log('WMPFDebugger 解压完成（已删除下载压缩包）')"""
assert old_dbg in s
s = s.replace(old_dbg, new_dbg)

# success audit
s = s.replace("        log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')",
              "        _audit('bootstrap', {'ok': True, 'profile': {'brand': json.loads(CFG.read_text(encoding='utf-8')).get('brand') if CFG.exists() else None}})\n        log('全部完成。可以运行: sportrun run --check / sportrun run --run --campus shangchuan')")
p.write_text(s, encoding='utf-8')
print('bootstrap hygiene patched')
