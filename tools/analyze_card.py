import re
from pathlib import Path
main = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
run = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
def show(js, kw, n=2, before=500, after=1600, tag=''):
    print('\n'+'#'*30, tag, kw)
    for m in list(re.finditer(re.escape(kw), js))[:n]:
        s=max(0,m.start()-before); e=min(len(js), m.end()+after)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:2000])
show(main, 'venueCardStart', 2, 600, 1400, 'main')
show(run, 'teacherStartRun:function', 1, 100, 2500, 'run')
show(run, 'teacherStartRun', 2, 800, 1200, 'run-ctx')
show(run, 'compelStopRun', 1, 500, 1200, 'run')
