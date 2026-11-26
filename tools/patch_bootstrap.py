from pathlib import Path
p = Path('bootstrap.py')
s = p.read_text(encoding='utf-8')
old = """    ok['packages'] = ensure_packages(do)
    if ok['packages']:
        ok['keys'] = run([PY, str(TOOLS / 'refresh_keys.py')], cwd=BASE, timeout=180) == 0
        ok['sources'] = prepare_sources()
        ok['registry'] = rebuild_registry()
        if not args.skip_credentials:
            ok['credentials'] = refresh_credentials_interactive(do)
        ok['verify'] = verify(do)
"""
new = """    ok['packages'] = ensure_packages(do)
    if ok['packages'] and do:
        ok['keys'] = run([PY, str(TOOLS / 'refresh_keys.py')], cwd=BASE, timeout=180) == 0
        ok['sources'] = prepare_sources()
        ok['registry'] = rebuild_registry()
        if not args.skip_credentials:
            ok['credentials'] = refresh_credentials_interactive(do)
        ok['verify'] = verify(do)
    elif ok['packages']:
        cfg = {}
        try:
            import json as _json
            cfg = _json.loads(CFG.read_text(encoding='utf-8'))
        except Exception:
            pass
        ok['keys_present'] = all(bool(cfg.get(k)) for k in ('datakey', 'linekey'))
        ok['credentials_present'] = all(bool(cfg.get(k)) for k in ('openid', 'userid'))
        ok['sources'] = (BASE / 'app_src_v58/app-service.js').exists()
        ok['registry'] = (BASE / 'sportrun_endpoints.json').exists()
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('patched bootstrap')
