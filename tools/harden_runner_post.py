from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
old = """def post(path, data, ua=True):
    hdr = dict(HEADERS) if ua else {'Content-Type': 'application/x-www-form-urlencoded'}
    r = _request('POST', API + path, data=data, headers=hdr, timeout=30)
    r.raise_for_status()
    try:
        return r.json()
    except Exception:
        return {'raw': r.text[:500], 'retcode': 'PARSE_ERR'}
"""
new = """def post(path, data, ua=True):
    hdr = dict(HEADERS) if ua else {'Content-Type': 'application/x-www-form-urlencoded'}
    try:
        r = _request('POST', API + path, data=data, headers=hdr, timeout=30)
    except Exception as e:
        log('请求异常 %s: %s' % (path, e))
        return {'retcode': 'NET_ERR', 'retmsg': str(e)}
    if r.status_code != 200:
        log('HTTP %s %s: %s' % (r.status_code, path, r.text[:300]))
        return {'retcode': 'HTTP_%d' % r.status_code, 'retmsg': r.text[:300], 'http': r.status_code}
    try:
        return r.json()
    except Exception:
        return {'raw': r.text[:500], 'retcode': 'PARSE_ERR'}
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('runner.post hardened')
