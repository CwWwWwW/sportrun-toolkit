import json
from pathlib import Path

eps = {e['path']: e for e in json.loads(Path('data/api_endpoints.json').read_text(encoding='utf-8'))}
raw = {e['path']: e for e in json.loads(Path('data/api_spec_raw.json').read_text(encoding='utf-8'))}
probe = json.loads(Path('data/api_probe_result.json').read_text(encoding='utf-8'))

DATAKEY = 'datakey'
LINEKEY = 'linekey'

CURATED = {
 '/f/api/getHome':              {'sign_key': DATAKEY, 'sign_fields': ['userid','openid','brand']},
 '/f/api/getRunLine':           {'sign_key': None, 'note': '无签名'},
 '/f/api/getSchoolRunLine':     {'sign_key': LINEKEY, 'sign_fields': ['openid','longitude','latitude','areaNo'], 'note': '立信未配置学校设备，返回 999999'},
 '/f/api/startRun':             {'sign_key': DATAKEY, 'sign_fields': ['openid','runType','longitude','latitude'], 'danger': True},
 '/f/api/startFreeRun':         {'sign_key': DATAKEY, 'sign_fields': ['openid','longitude','latitude'], 'danger': True},
 '/f/api/startSchoolRun':       {'sign_key': DATAKEY, 'sign_fields': ['openid','longitude','latitude'], 'danger': True},
 '/f/api/runPunchCard':         {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','deviceId'], 'danger': True},
 '/f/api/getPunchCard':         {'sign_key': DATAKEY, 'sign_fields': ['userid','detailId']},
 '/f/api/suspendRun':           {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','longitude','latitude','seqNo'], 'danger': True},
 '/f/api/recoveryRun':          {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','longitude','latitude','seqNo'], 'danger': True},
 '/f/api/stopRun':              {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','longitude','latitude','endTime','mileage','runType'], 'danger': True},
 '/f/api/stopFreeRun':          {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','longitude','latitude','endTime','mileage','runType'], 'danger': True},
 '/f/api/stopSchoolRun':        {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','longitude','latitude','endTime','mileage','runType'], 'danger': True},
 '/f/api/teacherStartRun':      {'sign_key': DATAKEY, 'sign_fields': ['openid','runType','longitude','latitude'], 'danger': True, 'note': '教师端'},
 '/f/api/teacherStopRun':       {'sign_key': DATAKEY, 'danger': True, 'note': '教师端'},
 '/f/api/compelStopRun':        {'sign_key': DATAKEY, 'danger': True, 'note': '强制结束跑步'},
 '/f/api/runPunchCard':         {'sign_key': DATAKEY, 'sign_fields': ['openid','detailId','deviceId'], 'danger': True},
 '/f/api/getHome':              {'sign_key': DATAKEY, 'sign_fields': ['userid','openid','brand']},
 '/f/api/getRunTime':           {'sign_key': None},
 '/f/api/createCode':           {'sign_key': None, 'note': 'openid/userid 在 URL 查询串，无签名'},
 '/f/api/getSysMessage':        {'sign_key': None, 'note': 'openid/userid 在 URL 查询串，无签名'},
 '/f/api/getRunCheckList':      {'sign_key': DATAKEY, 'sign_fields': ['openid']},
 '/f/api/getRunAiRule':         {'sign_key': DATAKEY, 'sign_fields': ['openid','userid']},
 '/f/api/getRunAidata':         {'sign_key': DATAKEY, 'sign_fields': ['openid','userid']},
 '/f/api/runRank':              {'sign_key': DATAKEY, 'sign_fields': ['dateType','openid','rankType','userid']},
 '/f/api/getTimeStatus':        {'sign_key': None},
 '/f/api/getTimeStatus2':       {'sign_key': None},
 '/f/api/getPersonaldata':      {'sign_key': None},
}

DEFAULTS = {
 '/f/api/getRunLine': {'transport': 'body', 'defaults': {'openid': '$openid', 'longitude': '$campus.shangchuan.longitude', 'latitude': '$campus.shangchuan.latitude', 'extendType': '0', 'applyCount': '20', 'areaNo': '$campus.shangchuan.areaNo', 'mileage': '0', 'swipeStatus': '0'}},
 '/f/api/getSchoolRunLine': {'transport': 'body', 'defaults': {'openid': '$openid', 'longitude': '$campus.shangchuan.longitude', 'latitude': '$campus.shangchuan.latitude', 'areaNo': '$campus.shangchuan.areaNo', 'extendType': '0', 'applyCount': '20', 'mileage': '0', 'swipeStatus': '0'}},
 '/f/api/getPersonaldata': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getTimeStatus': {'transport': 'query', 'defaults': {'mobileTime': '$now', 'userid': '$userid', 'openid': '$openid', 'schoolId': '$schoolId', 'runType': '1'}},
 '/f/api/getRunsituation': {'transport': 'query', 'defaults': {'userid': '$userid', 'openid': '$openid', 'dateDay': ''}},
 '/f/api/queryHealth': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid', 'academicYear': '', 'term': ''}},
 '/f/api/runScore': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getImageList': {'transport': 'query', 'defaults': {'openid': '$openid', 'imageType': 1}},
 '/f/api/getMessageDetail': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid', 'messageId': ''}},
 '/f/api/getMessageList': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid', 'pageNo': 1, 'pageSize': 10, 'messageType': '1'}},
 '/f/api/getExerciseStatus': {'transport': 'query', 'defaults': {'openid': '$openid', 'detailId': ''}},
 '/f/api/getHisAllTrajectory': {'transport': 'query', 'defaults': {'openid': '$openid', 'detailId': '', 'schoolYear': '2026-2027', 'schoolTerm': 1}},
 '/f/api/getExerciseDetail': {'transport': 'query', 'defaults': {'openid': '$openid', 'detailId': '', 'schoolId': ''}},
 '/f/api/getTimeStatus2': {'transport': 'body', 'defaults': {'mobileTime': '$now'}},
 '/f/api/findSchool': {'transport': 'body', 'defaults': {'openid': '$openid', 'schoolId': '', 'provinceNo': ''}},
 '/f/api/getAllTrajectory': {'transport': 'body', 'defaults': {'openid': '$openid', 'detailId': ''}},
 '/f/api/getMessageList2': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getSysMessage': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getPersonalVenuedata': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getupdateEvidence': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getUpdateUserWeChat': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getHome': {'transport': 'body', 'defaults': {'userid': '$userid', 'openid': '$openid', 'brand': '$brand', 'model': '$model'}},
 '/f/api/getRunTime': {'transport': 'body', 'defaults': {'openid': '$openid', 'detailId': ''}},
 '/f/api/runSet': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/termExerciseRule': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/problemList': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getAudioModifiedList': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/queryStudentInfo': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/getOtherUrl': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/createCode': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getSysMessage': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getRunCheckList': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/queryPrescription': {'transport': 'body', 'defaults': {'openid': '$openid', 'schoolId': '$schoolId', 'academicYear': '2026-2027', 'term': '1', 'gymClassNo': '', 'keyWord': '', 'teacherNo': '', 'userid': '$userid'}},
 '/f/api/hisRuntermRecord': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid', 'runType': '1'}},
 '/f/api/runtermRecord': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid', 'runType': '1'}},
 '/f/api/getRunAiRule': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getRunAidata': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getRunCheckList': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/getRunAiRule': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/runRank': {'transport': 'body', 'defaults': {'dateType': '1', 'openid': '$openid', 'rankType': '1', 'userid': '$userid'}},
}

out = []
verified_count = 0
for path, e in sorted(eps.items()):
    r = raw.get(path, {})
    c = CURATED.get(path, {})
    d = DEFAULTS.get(path, {})
    pr = probe.get(path, {})
    verified = pr.get('retcode') if pr.get('ok') else None
    if verified:
        verified_count += 1
    out.append({
        'path': path,
        'sources': e.get('sources', []),
        'method': (r.get('methods') or ['POST'])[0],
        'transport': d.get('transport', 'body'),
        'params': c.get('params') or r.get('params') or [],
        'sign_key': c.get('sign_key', r.get('sign_key') if r.get('sign_key') in ('datakey', LINEKEY) else None),
        'sign_fields': c.get('sign_fields') or (r.get('sign_fields') if r.get('sign_key') in ('datakey', LINEKEY) else None),
        'defaults': d.get('defaults', {}),
        'verified': verified,
        'danger': bool(c.get('danger')),
        'note': c.get('note', ''),
    })
Path('data/sportrun_endpoints.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('total', len(out), 'signed', sum(1 for x in out if x['sign_key']), 'verified', verified_count)
