import re
from pathlib import Path
for name in ['app_src_v58/app-service.js','app_src_module_run/module-run/app-service.js']:
    js = Path(name).read_text(encoding='utf-8', errors='replace')
    print('='*40, name)
    for kw in ['getTimeStatus','/f/api/getTimeStatus']:
        for m in list(re.finditer(re.escape(kw), js))[:3]:
            s=max(0,m.start()-500); e=min(len(js), m.end()+1600)
            print('---', kw, m.start(), '---')
            print(js[s:e].replace('\n',' ')[:2100])
