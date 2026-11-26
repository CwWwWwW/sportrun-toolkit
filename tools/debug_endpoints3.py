import sys, json
sys.path.insert(0, r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun')
import sportrun_api as S
api = S.SportRunAPI()
o, u = api.cfg['openid'], api.cfg['userid']
REF = 'https://servicewechat.com/wx38e861eeabefe867/58/page-frame.html'

def show(tag, r):
    if isinstance(r, dict) and 'retcode' in r:
        print(tag, '=> JSON', r.get('retcode'), str(r.get('retmsg'))[:60])
    elif isinstance(r, dict):
        print(tag, '=> NONJSON', str(r.get('raw'))[:80], 'http=', r.get('http'))
    else:
        print(tag, '=>', str(r)[:100])

cases = [
 ('queryHealth_q', '/f/api/queryHealth', {'openid': o, 'userid': u, 'academicYear': '', 'term': ''}),
 ('queryHealth_q_ref', '/f/api/queryHealth', {'openid': o, 'userid': u, 'academicYear': '', 'term': ''}),
 ('runScore_q', '/f/api/runScore', {'openid': o, 'userid': u}),
 ('getMessageList_q', '/f/api/getMessageList', {'openid': o, 'userid': u, 'pageNo': 1, 'pageSize': 10, 'messageType': ''}),
 ('getImageList_q', '/f/api/getImageList', {'openid': o, 'imageType': 1}),
 ('getMessageDetail_q', '/f/api/getMessageDetail', {'openid': o, 'userid': u, 'messageId': 1}),
 ('getExerciseStatus_q', '/f/api/getExerciseStatus', {'openid': o, 'detailId': ''}),
 ('getHisAllTrajectory_q', '/f/api/getHisAllTrajectory', {'openid': o, 'detailId': '', 'schoolYear': '2026-2027', 'schoolTerm': 1}),
 ('getExerciseDetail_q', '/f/api/getExerciseDetail', {'openid': o, 'detailId': '', 'schoolId': ''}),
 ('getRunsituation_q', '/f/api/getRunsituation', {'userid': u, 'openid': o, 'dateDay': ''}),
]
for tag, path, q in cases:
    r = api.request(path, query=q, method='POST')
    show(tag, r)
    if tag.endswith('_ref') or tag in ('getMessageList_q','getTimeStatus2_b'):
        r2 = api.request(path, query=q, method='POST', extra_headers={'Referer': REF})
        show(tag + '+ref', r2)

print('--- getTimeStatus2 variants ---')
r = api.request('/f/api/getTimeStatus2', data={'mobileTime': 1795000000})
show('gts2_body', r)
r = api.request('/f/api/getTimeStatus2', query={'mobileTime': 1795000000}, method='POST')
show('gts2_query', r)
print('--- findSchool variants ---')
r = api.request('/f/api/findSchool', data={'openid': o, 'schoolId': '', 'provinceNo': ''})
show('findSchool_body_empty', r)
r = api.request('/f/api/findSchool', data={'openid': o})
show('findSchool_body_openid', r)
