import sys, json
from pathlib import Path
from mitmproxy import io, http

p = Path('work/mitm/flows.mitm')
flows = []
try:
    with p.open('rb') as f:
        reader = io.FlowReader(f)
        for fl in reader.stream():
            flows.append(fl)
except Exception as e:
    print('reader error (partial ok):', e)
print('flows:', len(flows))
from collections import Counter
hosts = Counter()
for fl in flows:
    if isinstance(fl, http.HTTPFlow):
        hosts[fl.request.pretty_host] += 1
print('hosts:', dict(hosts))
print()
for fl in flows:
    if not isinstance(fl, http.HTTPFlow): continue
    req = fl.request
    host = req.pretty_host
    if 'servicewechat' in host or 'sportrun' in host or 'weixin' in host or 'qq.com' in host:
        print('='*80)
        print(req.method, req.url[:300])
        if req.content and len(req.content) < 4000:
            try: print('  REQ:', req.content.decode('utf-8', 'replace')[:1500])
            except: pass
        resp = fl.response
        if resp:
            print('  STATUS:', resp.status_code, 'len', len(resp.content))
            ct = resp.headers.get('content-type','')
            if len(resp.content) < 20000 and ('json' in ct or 'text' in ct or 'javascript' in ct):
                print('  RESP:', resp.content.decode('utf-8','replace')[:2000].replace('\n',' '))
