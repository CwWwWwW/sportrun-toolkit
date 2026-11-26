import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['filterData:function','filterData2:function','filterData3:function','getKal:function']:
    m = re.search(re.escape(kw), js)
    if m:
        s=m.start(); e=min(len(js), s+1800)
        print('\n'+'#'*30, kw)
        print(js[s:e].replace('\n',' ')[:1800])
