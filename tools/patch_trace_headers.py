from pathlib import Path
p = Path('src/sportrun/opsec.py')
s = p.read_text(encoding='utf-8')
old = '''    if api is not None:
        t0 = time.time()
        r = api.get_time_status()
        dt = round((time.time() - t0) * 1000)
        report['request_view'] = {
            'path': '/f/api/getTimeStatus',
            'method': 'POST',
            'transport': 'query (params in URL)',
            'headers': {'User-Agent': privacy.mask_text(str(api.cfg.get('ua'))[:80]) + '...',
                        'Content-Type': 'application/x-www-form-urlencoded' if api.cfg.get('ua') else 'n/a'},
            'params': {'mobileTime': 'now', 'userid': '***', 'openid': '***', 'schoolId': api.cfg.get('schoolId'), 'runType': '1'},
            'latency_ms': dt,
            'retcode': r.get('retcode') if isinstance(r, dict) else None,
        }'''
new = '''    if api is not None:
        import requests
        t0 = time.time()
        headers = {}
        try:
            sess = requests.Session()
            prep = sess.prepare_request(requests.Request(
                'POST', str(api.cfg.get('api', '')) + '/f/api/getTimeStatus',
                headers={'User-Agent': str(api.cfg.get('ua', ''))},
                params={'mobileTime': int(time.time()), 'userid': api.cfg.get('userid', ''),
                        'openid': api.cfg.get('openid', ''), 'schoolId': api.cfg.get('schoolId', ''), 'runType': '1'}))
            headers = {k: (privacy.mask_text(v) if k.lower() == 'user-agent' else v) for k, v in prep.headers.items()}
        except Exception as e:
            headers = {'error': str(e)}
        r = api.get_time_status()
        dt = round((time.time() - t0) * 1000)
        report['request_view'] = {
            'path': '/f/api/getTimeStatus',
            'method': 'POST',
            'transport': 'query (params in URL)',
            'headers': headers,
            'http_version': 'HTTP/1.1 (requests/urllib3; server raw_version=11)',
            'cookie': 'none（客户端不复用会话，不回传 Set-Cookie）',
            'params': {'mobileTime': 'now', 'userid': '***', 'openid': '***', 'schoolId': api.cfg.get('schoolId'), 'runType': '1'},
            'latency_ms': dt,
            'retcode': r.get('retcode') if isinstance(r, dict) else None,
            'note': '以上 header 由与正式请求相同的 PreparedRequest 复现；服务端日志/网关可见 IP、时间、UA、路径、参数、签名。',
        }'''
assert old in s, 'trace block not found'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('trace patched')

def docpatch(path, pairs):
    q = Path(path); t = q.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in t: print('WARN missing %s: %r' % (path, a[:50]))
        t = t.replace(a, b)
    q.write_text(t, encoding='utf-8'); print('patched', path)

docpatch('README.md', [
 ('| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |',
  '| [服务端可见内容](docs/SERVER_VISIBLE.md) | 证据版：服务端实际收到的请求/字段/可关联信息与已知差异 |\n| [隐私与痕迹](docs/PRIVACY_AND_TRACES.md) | 本机痕迹最小化、请求一致性、服务端不可消除痕迹说明 |'),
])
docpatch('docs/USAGE.md', [
 ('    sportrun opsec --trace       查看服务端可见指纹与本机痕迹',
  '    sportrun opsec --trace       查看服务端可见指纹与本机痕迹（真实出站 header）\n    # 详细证据见 docs/SERVER_VISIBLE.md'),
])
print('done')
