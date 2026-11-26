import json, sys, time
sys.path.insert(0, r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun')
import sportrun_api as S
api = S.SportRunAPI()
o, u = api.cfg['openid'], api.cfg['userid']
now = int(time.time())
print('local epoch now =', now)
tests = [
 ('queryHealth', 'query', {'openid': o, 'userid': u, 'academicYear': '', 'term': ''}, None),
 ('runScore', 'query', {'openid': o, 'userid': u}, None),
 ('getImageList', 'query', {'openid': o, 'imageType': 1}, None),
 ('getMessageDetail', 'query', {'openid': o, 'userid': u, 'messageId': ''}, None),
 ('getExerciseStatus', 'query', {'openid': o, 'detailId': ''}, None),
 ('getHisAllTrajectory', 'query', {'openid': o, 'detailId': '', 'schoolYear': '2026-2027', 'schoolTerm': 1}, None),
 ('getExerciseDetail', 'query', {'openid': o, 'detailId': '', 'schoolId': ''}, None),
 ('getMessageList', 'query', {'openid': o, 'userid': u, 'pageNo': 1, 'pageSize': 10, 'messageType': '1'}, None),
 ('getTimeStatus2', 'body', {'mobileTime': now}, None),
 ('findSchool', 'body', {'openid': o, 'schoolId': '', 'provinceNo': ''}, None),
 ('getAllTrajectory', 'body', {'openid': o, 'detailId': ''}, None),
]
results = {}
for name, transport, params, fields in tests:
    if transport == 'query':
        r = api.request('/f/api/' + name, query=params, method='POST')
    else:
        r = api.request('/f/api/' + name, data=params, method='POST')
    rc = r.get('retcode') if isinstance(r, dict) else None
    rm = r.get('retmsg') if isinstance(r, dict) else None
    http = r.get('http') if isinstance(r, dict) else None
    ok = rc is not None
    results[name] = {'ok': ok, 'retcode': rc, 'retmsg': rm, 'mode': transport, 'http': http}
    print(name, '=>', ok, rc, rm, ('http=' + str(http) if http else ''))
# 合并到 probe 结果
p = r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun\data/api_probe_result.json'
old = json.loads(open(p, encoding='utf-8').read())
for name, r in results.items():
    old['/f/api/' + name] = r
open(p, 'w', encoding='utf-8').write(json.dumps(old, ensure_ascii=False, indent=1))
print('probe entries:', len(old))
