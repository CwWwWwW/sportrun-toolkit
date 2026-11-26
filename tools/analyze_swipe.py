import re
from pathlib import Path
files = {
 'main': Path('app_src_v58/app-service.js'),
 'run': Path('app_src_module_run/module-run/app-service.js'),
}
for tag, p in files.items():
    js = p.read_text(encoding='utf-8', errors='replace')
    print('='*30, tag, len(js))
    for kw in ['刷卡','swipe','Swipe','searchCard','cardNo','cardId','teacherStartRun','teacherStopRun','手持机','punchBlue','xBeacon','deviceAddress']:
        print(kw, js.count(kw))
    apis = sorted(set(re.findall(r'"(/f/[A-Za-z0-9_/?=&]+)"', js)))
    print('APIs:', apis)
