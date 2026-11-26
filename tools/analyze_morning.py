import re
from pathlib import Path
main = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
run = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
def show(js, kw, n=3, before=400, after=1400, tag=''):
    print('\n'+'#'*30, tag, kw)
    for m in list(re.finditer(re.escape(kw), js))[:n]:
        s=max(0,m.start()-before); e=min(len(js), m.end()+after)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:1700])
show(main, 'timeStartRunStatus5', 2, 600, 1800, 'main')
show(main, 'runType=4', 2, 600, 1200, 'main')
show(main, 'startType', 3, 300, 800, 'main')
show(run, 'swipeTitle', 3, 500, 1200, 'run')
show(run, 'phonealertview', 2, 300, 1200, 'run')
