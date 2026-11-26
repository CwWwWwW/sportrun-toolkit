from pathlib import Path
import json

p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
old = "WMPFDBG_URL = 'https://codeload.github.com/evi0s/WMPFDebugger/zip/refs/heads/main'"
new = '''def _load_wmpfdbg_pin():
    """读取源码锁定的 WMPFDebugger commit（供应链固定版本）。"""
    pin_path = Path(__file__).resolve().parents[2] / 'tools' / 'WMPFDEBUGGER_PIN.json'
    try:
        data = json.loads(pin_path.read_text(encoding='utf-8'))
        url = data.get('archive_url') or (
            'https://codeload.github.com/%s/zip/%s' % (data['repo'], data['ref']))
        return url, data.get('ref', '')
    except Exception:
        return ('https://codeload.github.com/evi0s/WMPFDebugger/zip/refs/heads/main', 'main')


WMPFDBG_URL, WMPFDBG_REF = _load_wmpfdbg_pin()'''
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('bootstrap pinned:', new.splitlines()[-1])

# docs
d = Path('docs/README_一键重建.md')
t = d.read_text(encoding='utf-8')
if 'WMPFDEBUGGER_PIN' not in t:
    t = t.replace('3. 找 WMPFDebugger（Frida + CDP 调试器）；没有就自动从 GitHub 下载源码并 npm install；',
                  '3. 找 WMPFDebugger（Frida + CDP 调试器）；没有就按 tools/WMPFDEBUGGER_PIN.json 中锁定的 commit 从 GitHub 下载源码并 npm install\n   （不随本仓库分发，第三方组件，约 180MB，含 node_modules；升级需验证 WMPF 版本兼容性）；')
    d.write_text(t, encoding='utf-8')
    print('docs updated')

sec = Path('SECURITY.md')
t = sec.read_text(encoding='utf-8')
if 'WMPFDebugger' not in t:
    t = t.rstrip() + '\n- 第三方组件 WMPFDebugger（Frida/CDP 调试器）不随仓库分发，由 bootstrap 按 tools/WMPFDEBUGGER_PIN.json 锁定 commit 下载，遵循上游许可证；node_modules 约 172MB，不入库。\n'
    sec.write_text(t, encoding='utf-8')
    print('security updated')
