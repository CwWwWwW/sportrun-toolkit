from pathlib import Path

# runner: honor cfg proxies like api
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
old = '''def _request(method, url, **kw):
    """直连优先，失败再尝试本机 Clash 代理，避免依赖代理常开。"""
    last = None
    for proxies in (None, PROXIES):'''
new = '''def _request(method, url, **kw):
    """代理策略：配置了 proxies 就只走它（保证出口 IP 固定）；否则直连优先、失败再用本机 Clash。"""
    last = None
    cfg_proxies = _CFG.get('proxies')
    candidates = [cfg_proxies] if cfg_proxies else [None, PROXIES]
    for proxies in candidates:'''
assert old in s, 'runner proxy pattern missing'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('runner proxy patched')

# api: normalize proxies str->dict
p = Path('src/sportrun/api.py')
s = p.read_text(encoding='utf-8')
s = s.replace("        proxies_list = [self.cfg['proxies']] if self.cfg.get('proxies') else [None, LOCAL_PROXY]",
              "        cfg_proxies = self.cfg.get('proxies')\n        if isinstance(cfg_proxies, str) and cfg_proxies.strip():\n            try:\n                cfg_proxies = json.loads(cfg_proxies)\n            except Exception:\n                cfg_proxies = None\n        proxies_list = [cfg_proxies] if cfg_proxies else [None, LOCAL_PROXY]")
p.write_text(s, encoding='utf-8')
print('api proxy patched')

# webui: store proxies as dict
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("                    if key == 'proxies' and val:\n                        json.loads(val)",
              "                    if key == 'proxies' and val:\n                        val = json.loads(val)")
p.write_text(s, encoding='utf-8')
print('webui proxies store fixed')
