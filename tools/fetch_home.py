import hashlib, json
import requests
DATAKEY='f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1'
base={'userid':'20251117164316930964','openid':'ori0t5WURq9DdHgFN84uJ1t4fWwk','brand':'Xiaomi'}
def sort_key(d,key):
    items=[]
    for k in sorted(d):
        v=d[k]
        if v is None or str(v)=='' or str(v)=='0': continue
        items.append(f'{k}={v}')
    return '&'.join(items)+'&key='+key
data=dict(base); data['model']='M2012K11AC'; data['sign']=hashlib.md5(sort_key(base,DATAKEY).encode()).hexdigest()
proxies={'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}
ua='Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'
r=requests.post('https://go.sportoa.com/f/api/getHome',data=data,headers={'Content-Type':'application/x-www-form-urlencoded','User-Agent':ua},proxies=proxies,timeout=20)
j=r.json()
print('retcode', j.get('retcode'), j.get('retmsg'))
print(json.dumps(j, ensure_ascii=False, indent=1)[:12000])
open('work/getHome.json','w',encoding='utf-8').write(json.dumps(j,ensure_ascii=False,indent=1))
