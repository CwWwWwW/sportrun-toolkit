from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
old = """def cmd_check(campus):
    try:
        opsec.audit_event('check', {'campus': campus, 'runScore': _H.get('runScore'), 'retcode': _H.get('retcode')})
    except Exception:
        pass
    print('=' * 60)
    print('SportRun 账号:', privacy.mask_text(OPENID), privacy.mask_text(USERID))
    h = get_home()
"""
new = """def cmd_check(campus):
    print('=' * 60)
    print('SportRun 账号:', privacy.mask_text(OPENID), privacy.mask_text(USERID))
    h = get_home()
    try:
        opsec.audit_event('check', {'campus': campus, 'runScore': h.get('runScore'), 'retcode': h.get('retcode')})
    except Exception:
        pass
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('cmd_check fixed')
