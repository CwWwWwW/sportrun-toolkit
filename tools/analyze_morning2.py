import re
from pathlib import Path
js = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['setStorageSync("runType"', 'setStorageSync("startType"', 'timeStartRunStatus5', 'timeStartRunStatus1', 'swipeStatus', 'gotoRun', 'sportRun', 'runType=']:
    print('\n' + '#'*30, kw, js.count(kw))
    c = 0
    for m in re.finditer(re.escape(kw), js):
        s = max(0, m.start()-500); e = min(len(js), m.end()+900)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:1300])
        c += 1
        if c >= 3: break
