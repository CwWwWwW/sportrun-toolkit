import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
def show(kw, n=2, before=500, after=2200):
    print('\n'+'#'*30, kw)
    for m in list(re.finditer(re.escape(kw), js))[:n]:
        s=max(0,m.start()-before); e=min(len(js), m.end()+after)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:2800])
for kw in ['/f/api/getRunLine','apiStartRun:function','apiStopRun:function','runPunchCard:function']:
    show(kw)
