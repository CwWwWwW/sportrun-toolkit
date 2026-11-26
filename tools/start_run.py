import hashlib, json, requests
DATAKEY='f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1'
OPENID='ori0t5WURq9DdHgFN84uJ1t4fWwk'
USERID='20251117164316930964'
UA='Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'
PROXIES={'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}
def sort_key(d,key):
    items=[]
    for k in sorted(d):
        v=d[k]
        if v is None or str(v)=='' or str(v)=='0': continue
        items.append(f'{k}={v}')
    return '&'.join(items)+'&key='+key
def md5(s): return hashlib.md5(s.encode('utf-8')).hexdigest()
def post(path, data):
    r=requests.post('https://go.sportoa.com'+path,data=data,headers={'Content-Type':'application/x-www-form-urlencoded','User-Agent':UA},proxies=PROXIES,timeout=25)
    try: return r.json()
    except: return {'raw': r.text[:500]}

# startRun for 文翔路校区
lng='121.196976'; lat='31.048057'
base={'openid':OPENID,'runType':'1','longitude':lng,'latitude':lat}
data=dict(base); data['sign']=md5(sort_key(base,DATAKEY))
data.update({'lineId':'1833338938089000960','userid':USERID,'batchNo':'','areaNo':'SH00100501','brand':'Xiaomi','model':'M2012K11AC','runEvidence':'','runSimilarity':''})
res=post('/f/api/startRun', data)
print('startRun =>', res.get('retcode'), res.get('retmsg'))
print(json.dumps(res,ensure_ascii=False,indent=1)[:4000])
open('work/startRun.json','w',encoding='utf-8').write(json.dumps(res,ensure_ascii=False,indent=1))
