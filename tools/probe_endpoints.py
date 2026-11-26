import json, sys, time
sys.path.insert(0, r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun')
import sportrun_api as S

api = S.SportRunAPI()
c = api.cfg
base = {'openid': c['openid'], 'userid': c['userid']}
eps = [
 '/f/api/getMessageList', '/f/api/getMessageList2', '/f/api/getSysMessage',
 '/f/api/getExerciseStatus', '/f/api/getHisAllTrajectory', '/f/api/getAllTrajectory',
 '/f/api/getExerciseDetail', '/f/api/runRank', '/f/api/getRunCheckList',
 '/f/api/getPersonalVenuedata', '/f/api/queryHealth', '/f/api/runScore',
 '/f/api/ruleSet', '/f/api/runSet', '/f/api/termExerciseRule', '/f/api/queryPrescription',
 '/f/api/getRunAiRule', '/f/api/problemFAQ', '/f/api/problemList', '/f/api/runtermRecord',
 '/f/api/hisRuntermRecord', '/f/api/getAudioModifiedList', '/f/api/getUpdateUserWeChat',
 '/f/api/queryStudentInfo', '/f/api/findSchool', '/f/api/getOtherUrl',
 '/f/api/getImageList', '/f/api/getupdateEvidence', '/f/api/getMessageDetail',
]
results = {}
for ep in eps:
    tried = []
    ok = None
    for mode, fn in [
        ('body', lambda: api.request(ep, data=dict(base))),
        ('query', lambda: api.request(ep, query=dict(base), method='POST')),
    ]:
        r = fn()
        if isinstance(r, dict) and 'retcode' in r:
            tried.append((mode, r))
            if ok is None and r.get('retcode') in ('000000', '000009', '000005', '000010', '000012', '000015'):
                ok = (mode, r)
        else:
            tried.append((mode, 'non-json'))
    summary = {'ok': bool(ok), 'mode': ok[0] if ok else None,
               'retcode': ok[1].get('retcode') if ok else None,
               'retmsg': ok[1].get('retmsg') if ok else None}
    results[ep] = summary
    print(ep, '=>', json.dumps(summary, ensure_ascii=False))
open(r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun\data/api_probe_result.json', 'w', encoding='utf-8').write(json.dumps(results, ensure_ascii=False, indent=1))
