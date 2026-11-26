import hashlib, json, requests
LINEKEY='5d9b3f7a1c6e0d4b8f2a5c9e1d7b3f6a'
OPENID='ori0t5WURq9DdHgFN84uJ1t4fWwk'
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
def call_line(lat,lng,area):
    base={'openid':OPENID,'longitude':lng,'latitude':lat,'areaNo':area}
    d=dict(base); d['sign']=md5(sort_key(base,LINEKEY))
    d.update({'extendType':'0','applyCount':'20','mileage':'0','swipeStatus':'0'})
    r=requests.post('https://go.sportoa.com/f/api/getSchoolRunLine',data=d,headers={'Content-Type':'application/x-www-form-urlencoded','User-Agent':UA},proxies=PROXIES,timeout=25)
    return r.json()
for area,lat,lng in [('SH00100501','31.0320','121.2270'),('SH00100501','31.0345','121.2225'),('SH00100502','31.2647','121.6180'),('SH00100502','31.2630','121.6150')]:
    res=call_line(lat,lng,area)
    print('='*30, area, lat, lng, res.get('retcode'), res.get('retmsg'))
    print(json.dumps(res,ensure_ascii=False)[:1200])
