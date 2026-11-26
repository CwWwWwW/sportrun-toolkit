import re, json
from pathlib import Path
root = Path('app_src_v58')
js = (root/'app-service.js').read_text(encoding='utf-8', errors='replace')
print('='*20,'HEAD of app-service.js')
print(js[:1200])
print('='*20,'has module-run?', 'module-run' in js, js.count('module-run'))
def ctx(kw, width=700, limit=8):
    print('\n'+'#'*25, kw)
    seen=set()
    n=0
    for m in re.finditer(re.escape(kw), js):
        s=max(0,m.start()-width); e=min(len(js), m.end()+width)
        key=s//200
        if key in seen: continue
        seen.add(key); n+=1
        print(f'--- match at {m.start()} ---')
        print(js[s:e].replace('\n',' '))
        if n>=limit: break
for kw in ['正规的手机','环境异常','getSystemInfoSync','startLocationUpdate']:
    ctx(kw)
print('\n'+'='*20,'URLs')
urls=sorted(set(re.findall(r'https?://[A-Za-z0-9\.\-/:?#_=%&]+', js)))
for u in urls[:80]: print(u)
print('\n'+'='*20,'chinese strings')
strs = re.findall(r'[\u4e00-\u9fa5][\u4e00-\u9fa5A-Za-z0-9，。！？：；、（）《》“”‘’\-\s]{1,40}', js)
uniq=[]
for s in strs:
    s=s.strip()
    if s and s not in uniq: uniq.append(s)
sel=[s for s in uniq if any(k in s for k in ['异常','设备','定位','位置','手机','模拟','检测','真实','作弊','违规','环境','安全','步数','配速','签到','打卡'])]
print('total chinese strings', len(uniq), 'selected', len(sel))
for s in sel[:120]: print(repr(s))

