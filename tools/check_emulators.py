import json
from pathlib import Path
ws = Path(r"C:\Users\PC\Documents\deepseek-harness\default-workspace\scan")
p = ws/'installed_programs.json'
data = json.loads(p.read_text(encoding='utf-8-sig', errors='replace'))
print(type(data), len(data) if hasattr(data,'__len__') else '')
kws = ['emu','模拟器','ldplayer','mumu','bluestacks','nox','雷电','夜神','android','vmware','virtualbox','wsa','hyper','wsl','docker','genymotion','memu','android studio','scrcpy','adb','qemu','雷电模拟器']
def walk(x):
    if isinstance(x, dict):
        for v in x.values(): yield from walk(v)
    elif isinstance(x, list):
        for v in x: yield from walk(v)
    elif isinstance(x, str):
        yield x
hits = set()
for s in walk(data):
    low = s.lower()
    if any(k in low for k in kws):
        hits.add(s[:200])
for h in sorted(hits): print(h)
