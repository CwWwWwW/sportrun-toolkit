import json, ssl, sys
from pathlib import Path
sys.path.insert(0, str(Path('src').resolve()))
import requests
from sportrun import api as A

api = A.SportRunAPI()
c = api.cfg
o, u = c['openid'], c['userid']
url = c['api'] + '/f/api/getTimeStatus'
params = {'mobileTime': 1795720000, 'userid': u, 'openid': o, 'schoolId': c['schoolId'], 'runType': '1'}
sess = requests.Session()
req = requests.Request('POST', url, headers={'User-Agent': c['ua']}, params=params)
prep = sess.prepare_request(req)
print('=== 出站请求行 ===')
print(prep.method, prep.path_url)
print('=== 出站 header（按实际发送顺序） ===')
for k, v in prep.headers.items():
    print('%s: %s' % (k, v if k.lower() != 'user-agent' else v[:60] + '...'))
print('=== HTTP/TLS 信息 ===')
print('http_version supported by server:', end=' ')
try:
    resp = sess.send(prep, timeout=20)
    print('status=%s raw_version=%s headers=%s' % (resp.status_code, getattr(resp.raw, 'version', None), dict(resp.headers)))
except Exception as e:
    print('send failed:', e)
print('python ssl:', ssl.OPENSSL_VERSION)
print('requests:', requests.__version__)
print('=== body 调用样例（getRunLine）header ===')
data = {'openid': o, 'longitude': '121.656922', 'latitude': '31.280848', 'extendType': '0', 'applyCount': '20', 'areaNo': 'SH00100502', 'mileage': '0', 'swipeStatus': '0'}
req2 = requests.Request('POST', c['api'] + '/f/api/getRunLine', headers={'User-Agent': c['ua']}, data=data)
prep2 = sess.prepare_request(req2)
for k, v in prep2.headers.items():
    print('%s: %s' % (k, v if k.lower() != 'user-agent' else v[:60] + '...'))
