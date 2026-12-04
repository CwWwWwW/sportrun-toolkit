from pathlib import Path

# ---------- api fixes ----------
p = Path('src/sportrun/api.py')
s = p.read_text(encoding='utf-8')
s = s.replace("import argparse, json, time", "import argparse, copy, json, time") if "import argparse, json, time" in s else s
if 'import copy' not in s:
    s = s.replace('import argparse, json, time', 'import argparse, copy, json, time')
s = s.replace("        self.cfg = dict(DEFAULTS)", "        self.cfg = copy.deepcopy(DEFAULTS)")
old = """        if sign_fields and sign_key:
            key = self.cfg.get(sign_key, sign_key)"""
new = """        if sign_fields and not sign_key:
            return {'retcode': 'NO_SIGN_KEY', 'retmsg': '接口 %s 需要签名但未配置 sign_key' % name}
        if sign_fields and sign_key:
            key = self.cfg.get(sign_key)
            if not key:
                return {'retcode': 'NO_KEY', 'retmsg': '缺少签名密钥 %s（请先运行 sportrun keys）' % sign_key}"""
assert old in s
s = s.replace(old, new)
old = "    ok = all(c['retcode'] in ('000000', '000010', '000005', '000009', '000012', '000013', '000015', '999999') for c in checks)"
new = "    ok = all(c['retcode'] in ('000000', '000010', '000005', '000009', '000012', '000013', '000015') for c in checks)"
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('api patched')

# ---------- wxapkg zip-slip ----------
p = Path('src/sportrun/wxapkg.py')
s = p.read_text(encoding='utf-8')
old = """    out = Path(a.outdir)
    print(f"info1=0x{info1:08X} index_len={index_len} body_len={body_len} files={len(entries)}")
    for name, off, size in entries:
        rel = name.lstrip("/")
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data[off:off + size])"""
new = """    out = Path(a.outdir)
    root = out.resolve()
    print(f"info1=0x{info1:08X} index_len={index_len} body_len={body_len} files={len(entries)}")
    for name, off, size in entries:
        rel = name.lstrip("/")
        dst = (out / rel).resolve()
        if not dst.is_relative_to(root):
            raise SystemExit('拒绝越界解包路径: %r' % name)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(data[off:off + size])"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('wxapkg patched')

# ---------- webui actions use fresh config ----------
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
# helper after _api
old = """def _api():
    from .api import SportRunAPI
    return SportRunAPI()
"""
new = """def _api():
    from .api import SportRunAPI
    return SportRunAPI()


def _runner_defaults():
    \"\"\"读取 GUI 的跑步默认参数（校区/配速/里程）。\"\"\"
    cfg = load_cfg()
    campus = cfg.get('campus_default') or 'shangchuan'
    if campus not in ('shangchuan', 'wenxiang'):
        campus = 'shangchuan'
    try:
        mm, ss = str(cfg.get('pace') or '6:00').split(':')
        pace = int(mm) * 60 + int(ss)
    except Exception:
        pace = 360
    try:
        km = float(cfg.get('km') or 1.52)
    except Exception:
        km = 1.52
    return campus, pace, km


def _fresh_runner():
    from . import runner
    runner.reload_config()
    return runner
"""
assert old in s
s = s.replace(old, new)

# live status campus default
s = s.replace("        line = api.get_run_line('shangchuan', 20)",
              "        line = api.get_run_line(_runner_defaults()[0], 20)")

# act run_check
old = """def act_run_check():
    from . import runner
    runner.cmd_check('shangchuan')
    return {'ok': True}"""
new = """def act_run_check():
    runner = _fresh_runner()
    campus, _, _ = _runner_defaults()
    runner.cmd_check(campus)
    return {'ok': True}"""
assert old in s
s = s.replace(old, new)

# act run_health
old = """def act_run_health():
    from . import runner
    ok = runner.do_run('shangchuan', 360, 1.52, dry=False, wait=False)
    print('健康跑结果: %s' % ok)
    return {'ok': bool(ok)}"""
new = """def act_run_health():
    runner = _fresh_runner()
    campus, pace, km = _runner_defaults()
    ok = runner.do_run(campus, pace, km, dry=False, wait=False)
    print('健康跑结果: %s' % ok)
    return {'ok': bool(ok)}"""
assert old in s
s = s.replace(old, new)

# act morning reload
old = """def act_morning_watch():
    from . import morning
    rc = morning.main(['--watch'])
    return {'rc': rc}"""
new = """def act_morning_watch():
    _fresh_runner()
    from . import morning
    rc = morning.main(['--watch'])
    return {'rc': rc}"""
assert old in s
s = s.replace(old, new)

# creds reload
old = """def act_creds():
    from . import credentials as cred_mod
    cred_mod.main([])
    return {}"""
new = """def act_creds():
    _fresh_runner()
    from . import credentials as cred_mod
    cred_mod.main([])
    return {}"""
assert old in s
s = s.replace(old, new)

# fix_all use fresh runner + default campus for dangling
s = s.replace("    try:\n        api = _api()\n        line = api.get_run_line('shangchuan', 20)",
              "    try:\n        _fresh_runner()\n        api = _api()\n        line = api.get_run_line(_runner_defaults()[0], 20)", 1)
p.write_text(s, encoding='utf-8')
print('webui actions patched')
