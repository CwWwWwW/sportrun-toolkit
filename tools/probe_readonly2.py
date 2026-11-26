import json, sys
sys.path.insert(0, r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun')
import sportrun_api as S

api = S.SportRunAPI()
c = api.cfg
openid, userid = c['openid'], c['userid']
tests = [
  # (name/path, params, sign_fields or None)
  ('getRunCheckList', {'openid': openid}, ['openid']),
  ('getRunAiRule', {'openid': openid, 'userid': userid}, ['openid', 'userid']),
  ('getRunAidata', {'openid': openid, 'userid': userid}, ['openid', 'userid']),
  ('runRank', {'dateType': '1', 'openid': openid, 'rankType': '1', 'userid': userid}, ['dateType', 'openid', 'rankType', 'userid']),
  ('queryHealth', {'openid': openid}, None),
  ('runScore', {'openid': openid}, None),
  ('findSchool', {'openid': openid, 'schoolId': 'SH001005'}, None),
  ('getExerciseStatus', {'openid': openid}, None),
  ('getAllTrajectory', {'openid': openid, 'detailId': ''}, None),
  ('getHisAllTrajectory', {'openid': openid}, None),
  ('getExerciseDetail', {'openid': openid, 'detailId': ''}, None),
  ('queryPrescription', {'openid': openid, 'schoolId': 'SH001005', 'academicYear': '2026-2027', 'term': '1',
                          'gymClassNo': '', 'keyWord': '', 'teacherNo': '', 'userid': userid}, None),
  ('getImageList', {'openid': openid}, None),
  ('getVoiceprintNumber', {'openid': openid, 'userid': userid, 'type': '2', 'detailId': ''}, None),
  ('getMessageList', {'openid': openid, 'userid': userid}, None),
  ('getMessageDetail', {'openid': openid, 'messageId': '1'}, None),
  ('getTimeStatus2', {'mobileTime': '$now'}, None),
  ('hisRuntermRecord', {'openid': openid, 'userid': userid, 'runType': '1'}, None),
  ('runtermRecord', {'openid': openid, 'userid': userid, 'runType': '1'}, None),
]
results = {}
for name, params, fields in tests:
    r = api.invoke(name, params, sign_fields_override=fields)
    rc = r.get('retcode') if isinstance(r, dict) else None
    rm = r.get('retmsg') if isinstance(r, dict) else str(r)[:80]
    ok = rc in ('000000', '000009', '000005', '000010', '000012', '000015', '000016')
    results[name] = {'ok': ok, 'retcode': rc, 'retmsg': rm, 'mode': 'invoke', 'sign_fields': fields}
    print(name, '=>', ok, rc, rm, ('| ' + json.dumps(r, ensure_ascii=False)[:200] if not ok else ''))
# merge into data/api_probe_result.json
p = r'C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun\data/api_probe_result.json'
try:
    old = json.loads(open(p, encoding='utf-8').read())
except Exception:
    old = {}
merged = dict(old)
for name, r in results.items():
    # 已有通过记录就不覆盖
    if merged.get('/f/api/' + name, {}).get('ok'):
        continue
    merged['/f/api/' + name] = r
open(p, 'w', encoding='utf-8').write(json.dumps(merged, ensure_ascii=False, indent=1))
print('merged probe entries:', len(merged))
