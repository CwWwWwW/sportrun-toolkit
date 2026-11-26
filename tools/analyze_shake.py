import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['shakeCount','shakeSum','swingStrongCount','onAccelerometerChange','onGyroscopeChange','startAccelerometerFixed']:
    print('\n'+'#'*30, kw, js.count(kw))
    c=0
    for m in re.finditer(re.escape(kw), js):
        s=max(0,m.start()-350); e=min(len(js), m.end()+450)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:800])
        c+=1
        if c>=4: break
