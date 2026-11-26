import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['seqNo++','seqNo+1','seqNo+=','fencenum','this.seqNo','seqNo:']:
    print('\n'+'#'*30, kw)
    cnt=0
    for m in re.finditer(re.escape(kw), js):
        s=max(0,m.start()-300); e=min(len(js), m.end()+500)
        print('--- pos', m.start(), '---')
        print(js[s:e].replace('\n',' ')[:900])
        cnt+=1
        if cnt>=4: break
