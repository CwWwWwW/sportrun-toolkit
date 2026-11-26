import re
from pathlib import Path
js = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
print('len', len(js))
for kw in ['000016','environmentCheck','environment','checkEnv','envcheck','sign','datakey','brand','deviceId','getDeviceInfo','platformStatus']:
    idxs = [m.start() for m in re.finditer(re.escape(kw), js)]
    print(kw, len(idxs))
# contexts for sign+brand
for kw in ['datakey','000016']:
    print('='*30, kw)
    for m in list(re.finditer(re.escape(kw), js))[:6]:
        s=max(0,m.start()-500); e=min(len(js), m.end()+900)
        print('---', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:1400])
