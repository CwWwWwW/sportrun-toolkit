import hashlib, json, urllib.parse
import requests

DATAKEY = 'f8c2a6e0d4b1f9c3a7e5d0b6f2a8c4e1'
USERID = '20251117164316930964'
OPENID = 'ori0t5WURq9DdHgFN84uJ1t4fWwk'
API = 'https://go.sportoa.com/f/api/getHome'
PROXIES = {'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}

def sort_key(d, key):
    items = []
    for k in sorted(d.keys()):
        v = d[k]
        if v is None or str(v) == '' or str(v) == '0':
            continue
        items.append(f"{k}={v}")
    return '&'.join(items) + '&key=' + key

def sign_of(d):
    return hashlib.md5(sort_key(d, DATAKEY).encode('utf-8')).hexdigest()

base = {'userid': USERID, 'openid': OPENID, 'brand': 'Xiaomi'}
s = sign_of(base)
data = dict(base)
data['model'] = 'M2012K11AC'
data['sign'] = s
print('sign', s)
print('payload', urllib.parse.urlencode(data))

UAS = {
 'python-default': None,
 'android-mini': 'Mozilla/5.0 (Linux; Android 13; M2012K11AC Build/TKQ1.220829.002; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36 MicroMessenger/8.0.47.2560(0x28002F30) WeChat/arm64 Weixin NetType/WIFI Language/zh_CN ABI/arm64 MiniProgramEnv/android',
 'pc-mini': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) WeChat/4.2.0.13 Chrome/116.0.0.0 Safari/537.36 NetType/WIFI MicroMessenger/7.0.20.1781(0x6700143B) WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254200d) XWEB/19921 Flue MiniProgramEnv/Windows',
 'ios-mini': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.47(0x18002f2b) NetType/WIFI Language/zh_CN MiniProgramEnv/iOS',
}
for name, ua in UAS.items():
    headers = {'Content-Type': 'application/x-www-form-urlencoded'}
    if ua: headers['User-Agent'] = ua
    try:
        r = requests.post(API, data=data, headers=headers, proxies=PROXIES, timeout=20)
        print('='*20, name, r.status_code)
        txt = r.text
        print(txt[:800])
    except Exception as e:
        print('='*20, name, 'ERR', e)
