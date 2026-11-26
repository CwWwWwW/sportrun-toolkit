import sys
sys.path.insert(0, r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun')
import sportrun_api as S
api = S.SportRunAPI()
c = api.cfg
for dateDay in ['', '2026-11-27']:
    r = api.request('/f/api/getRunsituation', query={'userid': c['userid'], 'openid': c['openid'], 'dateDay': dateDay}, method='POST')
    print('dateDay=', repr(dateDay), '=>', str(r)[:600])
# 试一下用 body 传参
r2 = api.request('/f/api/getRunsituation', data={'userid': c['userid'], 'openid': c['openid'], 'dateDay': ''})
print('body =>', str(r2)[:600])
