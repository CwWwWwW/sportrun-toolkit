from pathlib import Path
p = Path('tools/build_registry.py')
s = p.read_text(encoding='utf-8')
s = s.replace(""" '/f/api/getRunTime':           {'sign_key': None},""",
""" '/f/api/getRunTime':           {'sign_key': None},
 '/f/api/createCode':           {'sign_key': None, 'note': 'openid/userid 在 URL 查询串，无签名'},
 '/f/api/getSysMessage':        {'sign_key': None, 'note': 'openid/userid 在 URL 查询串，无签名'},""")
s = s.replace(""" '/f/api/getOtherUrl': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},""",
""" '/f/api/getOtherUrl': {'transport': 'body', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/createCode': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},
 '/f/api/getSysMessage': {'transport': 'query', 'defaults': {'openid': '$openid', 'userid': '$userid'}},""")
p.write_text(s, encoding='utf-8')

p = Path('src/sportrun/bootstrap.py')
s = p.read_text(encoding='utf-8')
s = s.replace("ok['registry'] = (BASE / 'sportrun_endpoints.json').exists()",
              "ok['registry'] = (BASE / 'data/sportrun_endpoints.json').exists()")
p.write_text(s, encoding='utf-8')
print('patched')
