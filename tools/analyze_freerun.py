import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['/f/api/startFreeRun', '/f/api/stopFreeRun', '/f/api/startSchoolRun', '/f/api/stopSchoolRun']:
    print('='*30, kw, js.count(kw))
    for m in re.finditer(re.escape(kw), js):
        s = max(0, m.start()-1600); e = min(len(js), m.end()+600)
        print(js[s:e].replace('\n',' ')[:2200])
        print('---')
