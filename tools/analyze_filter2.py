import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for m in list(re.finditer('filterData', js))[:8]:
    s=max(0,m.start()-200); e=min(len(js), m.end()+1500)
    print('--- pos', m.start(), '---')
    print(js[s:e].replace('\n',' ')[:1700])
