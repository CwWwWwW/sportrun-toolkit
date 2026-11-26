import re
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
codes = sorted(set(re.findall(r'"(0000\d{2})"', js)))
print('retcodes in run package:', codes)
for code in codes:
    idxs = [m.start() for m in re.finditer('"%s"' % code, js)]
    if idxs:
        s = max(0, idxs[0]-300); e = min(len(js), idxs[0]+500)
        print('\n---', code, 'count', len(idxs), '---')
        print(js[s:e].replace('\n',' ')[:700])
# 找 swipe 相关错误处理
for kw in ['请刷卡', '刷卡', 'swipeTitle', '未刷卡']:
    print('\n'+'#'*20, kw, js.count(kw))
