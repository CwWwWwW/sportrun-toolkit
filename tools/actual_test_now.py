import json, sys, time
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path('src').resolve()))
from sportrun import api as A, privacy, opsec

api = A.SportRunAPI()
c = api.cfg
o, u = c['openid'], c['userid']
campus = c['campus']['shangchuan']
out = {'time': datetime.now().isoformat(), 'baseline': {}, 'attempts': []}

def home_snap():
    h = api.get_home(); p = api.get_personal()
    return {'home': {k: h.get(k) for k in ('retcode', 'runScore', 'runTarget', 'morningRunTarget', 'dayStartRunStatus')},
            'personal': {k: p.get(k) for k in ('retcode', 'validCount', 'morningRunCount', 'mileage')}}

out['baseline'] = home_snap()
print('BASELINE:', json.dumps(out['baseline'], ensure_ascii=False))

def attempt(name, path, base, extra):
    data = dict(base)
    data['sign'] = A.md5(A.sort_key(base, c['datakey']))
    data.update(extra)
    r = api.request(path, data=data)
    rec = {'name': name, 'path': path, 'retcode': r.get('retcode'), 'retmsg': r.get('retmsg'),
           'detailId': r.get('detailId'), 'minTime': r.get('minTime'), 'maxTime': r.get('maxTime'),
           'mileageTarget': r.get('mileageTarget'), 'raw_keys': sorted(r.keys())[:20]}
    out['attempts'].append(rec)
    print(name, '->', r.get('retcode'), r.get('retmsg'), 'detailId=', r.get('detailId'))
    return r

# 1) 健康跑 startRun（应被时间窗拒绝）
line = api.get_run_line('shangchuan', 20)
attempt('startRun(health)', '/f/api/startRun',
        {'openid': o, 'runType': '1', 'longitude': line.get('longitude') or campus['longitude'],
         'latitude': line.get('latitude') or campus['latitude']},
        {'lineId': line.get('lineId', 0), 'userid': u, 'batchNo': '', 'areaNo': campus['areaNo'],
         'brand': c['brand'], 'model': c['model'], 'runEvidence': '', 'runSimilarity': ''})

# 2) 自由跑 startFreeRun（验证是否 24h 可用）
r_free = attempt('startFreeRun(runType=2)', '/f/api/startFreeRun',
                 {'openid': o, 'longitude': campus['longitude'], 'latitude': campus['latitude']},
                 {'runType': 2, 'userid': u, 'batchNo': '', 'areaNo': campus['areaNo'],
                  'brand': c['brand'], 'model': c['model'], 'runEvidence': '', 'runSimilarity': ''})

# 3) 校园跑 startSchoolRun（runType=4）
r_school = attempt('startSchoolRun(runType=4)', '/f/api/startSchoolRun',
                   {'openid': o, 'longitude': campus['longitude'], 'latitude': campus['latitude']},
                   {'runType': 4, 'lineId': line.get('lineId', 0), 'userid': u, 'batchNo': '',
                    'areaNo': campus['areaNo'], 'brand': c['brand'], 'model': c['model'],
                    'runEvidence': '', 'runSimilarity': ''})

json.dump(out, open(Path('work/actual_test_now.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
opsec.audit_event('actual_test', {'attempts': [(a['name'], a['retcode']) for a in out['attempts']]})
print('saved work/actual_test_now.json')
