import re
from pathlib import Path
js = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['sortKey','hexMD5','datakey']:
    print('='*30, kw)
    for m in list(re.finditer(re.escape(kw), js))[:8]:
        s=max(0,m.start()-400); e=min(len(js), m.end()+700)
        print('---', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:1200])
