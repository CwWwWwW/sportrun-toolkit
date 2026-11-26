import re, json, requests, time
from pathlib import Path
js = Path('app_src_module_run/module-run/app-service.js').read_text(encoding='utf-8', errors='replace')
for kw in ['apiStartFreeRun:function','/f/api/startFreeRun']:
    for m in list(re.finditer(re.escape(kw), js))[:1]:
        s=max(0,m.start()-200); e=min(len(js), m.end()+1800)
        print('===', kw)
        print(js[s:e].replace('\n',' ')[:2000])

OPENID='ori0t5WURq9DdHgFN84uJ1t4fWwk'
USERID='20251117164316930964'
UA='Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'
PROXIES={'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}
ts=int(time.time())
url='https://go.sportoa.com/f/api/getTimeStatus?mobileTime=%d&userid=%s&openid=%s&schoolId=SH001005&runType=1' % (ts, USERID, OPENID)
r=requests.post(url,headers={'User-Agent':UA},proxies=PROXIES,timeout=25)
print('getTimeStatus =>', json.dumps(r.json(), ensure_ascii=False, indent=1)[:3000])
