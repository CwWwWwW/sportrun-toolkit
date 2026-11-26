from pathlib import Path
p = Path('tools/build_registry.py')
s = p.read_text(encoding='utf-8')
s = s.replace(""" '/f/api/getRunCheckList': {'transport': 'body', 'defaults': {'openid': '$openid'}},""",
""" '/f/api/getRunCheckList': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/queryPrescription': {'transport': 'body', 'defaults': {'openid': '$openid', 'schoolId': '$schoolId', 'academicYear': '2026-2027', 'term': '1', 'gymClassNo': '', 'keyWord': '', 'teacherNo': '', 'userid': '$userid'}},
 '/f/api/hisRuntermRecord': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid', 'runType': '1'}},
 '/f/api/runtermRecord': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid', 'runType': '1'}},""")
s = s.replace(""" '/f/api/getRunAidata': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},""",
""" '/f/api/getRunAidata': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getRunCheckList': {'transport': 'body', 'defaults': {'openid': '$openid'}},
 '/f/api/getRunAiRule': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/runRank': {'transport': 'body', 'defaults': {'dateType': '1', 'openid': '$openid', 'rankType': '1', 'userid': '$userid'}},""")
s = s.replace(""" '/f/api/getRunTime':           {'sign_key': None},""",
""" '/f/api/getRunTime':           {'sign_key': None},
 '/f/api/getRunCheckList':      {'sign_key': DATAKEY, 'sign_fields': ['openid']},
 '/f/api/getRunAiRule':         {'sign_key': DATAKEY, 'sign_fields': ['openid','userid']},
 '/f/api/getRunAidata':         {'sign_key': DATAKEY, 'sign_fields': ['openid','userid']},
 '/f/api/runRank':              {'sign_key': DATAKEY, 'sign_fields': ['dateType','openid','rankType','userid']},""")
# de-dup duplicate keys: keep last occurrences (dict literal handles duplicates fine)
p.write_text(s, encoding='utf-8')
print('patched build_registry')
