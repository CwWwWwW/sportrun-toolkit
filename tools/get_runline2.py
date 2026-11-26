import json, requests
OPENID='ori0t5WURq9DdHgFN84uJ1t4fWwk'
USERID='20251117164316930964'
UA='Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android'
PROXIES={'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}
def call(path, data):
    r=requests.post('https://go.sportoa.com'+path,data=data,headers={'Content-Type':'application/x-www-form-urlencoded','User-Agent':UA},proxies=PROXIES,timeout=25)
    try: return r.json()
    except: return {'raw': r.text[:400]}
candidates=[
 ('SH00100501','31.0320','121.2270'),
 ('SH00100501','31.0345','121.2225'),
 ('SH00100502','31.2647','121.6180'),
 ('SH00100501','31.0300','121.2200'),
]
for area,lat,lng in candidates:
    params={'openid':OPENID,'longitude':lng,'latitude':lat,'extendType':'0','applyCount':'20','areaNo':area,'mileage':'0','swipeStatus':'0'}
    res=call('/f/api/getRunLine',params)
    print('='*30, area, lat, lng, res.get('retcode'), res.get('retmsg'))
    print(json.dumps(res,ensure_ascii=False)[:1600])
