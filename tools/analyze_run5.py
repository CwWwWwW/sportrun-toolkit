import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
def show(kw, n=3, before=400, after=2600):
    print('\n'+'#'*30, kw)
    for m in list(re.finditer(re.escape(kw), js))[:n]:
        s=max(0,m.start()-before); e=min(len(js), m.end()+after)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:3000])
for kw in ['onLocationChange:function','metersArray.push','metersArray=','runBitmap=','seqNo']:
    show(kw)
