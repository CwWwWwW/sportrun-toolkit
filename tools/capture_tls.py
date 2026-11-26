import sys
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
resp = sess.post(url, params=params, headers={'User-Agent': c['ua']})
print('http raw_version:', getattr(resp.raw, 'version', None))
try:
    conn = resp.raw._connection
    sock = getattr(conn, 'sock', None)
    print('tls version:', sock.version() if sock else None)
    print('alpn:', sock.selected_alpn_protocol() if sock else None)
except Exception as e:
    print('inspect failed:', e)
print('set-cookie present:', 'set-cookie' in {k.lower() for k in resp.headers})
