import re
from pathlib import Path
js_main = Path('app_src_v58/app-service.js').read_text(encoding='utf-8', errors='replace')
js_run = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
targets = ['queryHealth','runScore','getMessageList"','getTimeStatus2','getExerciseStatus','findSchool','getHisAllTrajectory','getExerciseDetail','getImageList','getMessageDetail','getMessageList']
for t in targets:
    pat = t.strip('"')
    print('='*40, pat)
    for js, tag in ((js_main,'main'), (js_run,'run')):
        for m in re.finditer(re.escape('/f/api/' + pat), js):
            s = max(0, m.start()-700); e = min(len(js), m.end()+300)
            print('---', tag, m.start(), '---')
            print(js[s:e].replace('\n',' ')[:1100])
