import json
from pathlib import Path

eps = {e['path']: e for e in json.loads(Path('api_endpoints.json').read_text(encoding='utf-8'))}
raw = {e['path']: e for e in json.loads(Path('api_spec_raw.json').read_text(encoding='utf-8'))}
probe = json.loads(Path('api_probe_result.json').read_text(encoding='utf-8')) if Path('api_probe_result.json').exists() else {}

DATAKEY = 'datakey'
LINEKEY = 'linekey'
SCHOOL_KEY = 'c1e5a9d3f7b2c6e0a4f8d1b5c9e3a7f2'

CURATED = {
 '/f/api/getHome':              {'sign_key': DATAKEY, 'sign_fields': ['userid','openid','brand']},
 '/f/api/getRunLine':           {'sign_key': None, 'note': '无签名；参数 openid,longitude,latitude,extendType,applyCount,areaNo,mileage,swipeStatus'},
 '/f/api/getSchoolRunLine':     {'sign_key': LINEKEY, 'sign_fields': ['openid','longitude','latitude','areaNo'], 'note': '立信未配置学校设备，返回 999999 学校未设置设备'},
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
 '/f/api/teacherStartRun':      {'sign_key': DATAKEY, 'sign_fields': ['openid','runType','longitude','latitude'], 'danger': True, 'note': '教师端，服务端应校验 userType=2'},
 '/f/api/teacherStopRun':       {'sign_key': DATAKEY, 'danger': True, 'note': '教师端'},
 '/f/api/compelStopRun':        {'sign_key': DATAKEY, 'danger': True, 'note': '强制结束跑步（教师/管理端）'},
 '/f/api/getRunTime':           {'sign_key': None},
 '/f/api/getTimeStatus':        {'sign_key': None},
 '/f/api/getTimeStatus2':       {'sign_key': None},
 '/f/api/getPersonaldata':      {'sign_key': None},
 '/f/api/getMessageList2':      {'sign_key': None},
 '/f/api/getSysMessage':        {'sign_key': None},
 '/f/api/getPersonalVenuedata': {'sign_key': None},
 '/f/api/runSet':               {'sign_key': None},
 '/f/api/termExerciseRule':     {'sign_key': None},
 '/f/api/problemList':          {'sign_key': None},
 '/f/api/getAudioModifiedList': {'sign_key': None},
 '/f/api/getUpdateUserWeChat':  {'sign_key': None},
 '/f/api/queryStudentInfo':     {'sign_key': None},
 '/f/api/getOtherUrl':          {'sign_key': None},
 '/f/api/getupdateEvidence':    {'sign_key': None},
 '/f/api/getRunsituation':      {'sign_key': None, 'note': '疑似网页后台接口，小程序 UA 调用返回 HTML 登录页'},
 '/f/api/getAllTrajectory':     {'sign_key': None, 'note': '需要 detailId/openid 等参数，未验证'},
 '/f/api/getHisAllTrajectory':  {'sign_key': None, 'note': '需要参数，未验证'},
 '/f/api/getExerciseDetail':    {'sign_key': None, 'note': '需要参数，未验证'},
 '/f/api/queryHealth':          {'sign_key': None, 'note': '需要参数，未验证'},
 '/f/api/venueCardStart':       {'sign_key': None, 'danger': False, 'note': '场馆签到（读卡设备 cardid/deviceId），属另一功能，未验证'},
}

DEFAULTS = {
 '/f/api/getRunLine': {'transport': 'body', 'defaults': {'openid': '$openid', 'longitude': '$campus.shangchuan.longitude', 'latitude': '$campus.shangchuan.latitude', 'extendType': '0', 'applyCount': '20', 'areaNo': '$campus.shangchuan.areaNo', 'mileage': '0', 'swipeStatus': '0'}},
 '/f/api/getSchoolRunLine': {'transport': 'body', 'defaults': {'openid': '$openid', 'longitude': '$campus.shangchuan.longitude', 'latitude': '$campus.shangchuan.latitude', 'areaNo': '$campus.shangchuan.areaNo', 'extendType': '0', 'applyCount': '20', 'mileage': '0', 'swipeStatus': '0'}},
 '/f/api/getPersonaldata': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getTimeStatus': {'transport': 'query', 'defaults': {'mobileTime': '$now', 'userid': '$userid', 'openid': '$openid', 'schoolId': '$schoolId', 'runType': '1'}},
 '/f/api/getRunsituation': {'transport': 'query', 'defaults': {'userid': '$userid', 'openid': '$openid', 'dateDay': ''}},
 '/f/api/getMessageList2': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getSysMessage': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getPersonalVenuedata': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getupdateEvidence': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getUpdateUserWeChat': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getHome': {'transport': 'body', 'defaults': {'userid': '$userid', 'openid': '$openid', 'brand': '$brand', 'model': '$model'}},
 '/f/api/getRunTime': {'transport': 'body', 'defaults': {'openid': '$openid', 'detailId': ''}},
 '/f/api/getTimeStatus2': {'transport': 'body', 'defaults': {'mobileTime': '$now'}},
 '/f/api/runSet': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/termExerciseRule': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/problemList': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getAudioModifiedList': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/queryStudentInfo': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/getOtherUrl': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
}

VERIFIED_OK = {
 '/f/api/getHome': '000000', '/f/api/getPersonaldata': '000000', '/f/api/getTimeStatus': '000010',
 '/f/api/getRunLine': '000000', '/f/api/getMessageList2': '000000', '/f/api/getSysMessage': '000000',
 '/f/api/getPersonalVenuedata': '000000', '/f/api/runSet': '000000', '/f/api/termExerciseRule': '000000',
 '/f/api/problemList': '000000', '/f/api/getAudioModifiedList': '000000', '/f/api/getUpdateUserWeChat': '000000',
 '/f/api/queryStudentInfo': '000000', '/f/api/getOtherUrl': '000000', '/f/api/getupdateEvidence': '000000',
}

out = []
for path, e in sorted(eps.items()):
    r = raw.get(path, {})
    c = CURATED.get(path, {})
    entry = {
        'path': path,
        'sources': e.get('sources', []),
        'method': (r.get('methods') or ['POST'])[0],
        'params': c.get('params') or r.get('params') or [],
        'sign_key': c.get('sign_key', r.get('sign_key') if r.get('sign_key') in ('datakey', LINEKEY) else None),
        'sign_fields': c.get('sign_fields'),
        'verified': VERIFIED_OK.get(path),
        'danger': bool(c.get('danger')),
        'note': c.get('note', ''),
        'transport': (DEFAULTS.get(path) or {}).get('transport', 'body'),
        'defaults': (DEFAULTS.get(path) or {}).get('defaults', {}),
    }
    out.append(entry)
Path('sportrun_endpoints.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('total', len(out), 'signed', sum(1 for x in out if x['sign_key']), 'verified', sum(1 for x in out if x['verified']))
for x in out:
    if x['sign_key'] or x['verified'] or x['danger']:
        print(x['path'], '| key=', x['sign_key'], '| verified=', x['verified'], '| danger=', x['danger'], '|', x['note'])