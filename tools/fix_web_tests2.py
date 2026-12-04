from pathlib import Path
p = Path('tests/test_webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    conn.request(method, parsed.path or '/', body=body, headers=headers or {})",
              "    path = parsed.path or '/'\n    if parsed.query:\n        path += '?' + parsed.query\n    conn.request(method, path, body=body, headers=headers or {})")
s = s.replace("""    before = cfg.read_text(encoding='utf-8')
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'km': 'abc'})
    assert cfg.read_text(encoding='utf-8') == before
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'proxies': 'not-json'})
    assert cfg.read_text(encoding='utf-8') == before""",
"""    before = cfg.read_text(encoding='utf-8')
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'run', 'km': 'abc', 'stealth': '1'})
    assert cfg.read_text(encoding='utf-8') == before
    _post(url + 'save', {'csrf': _csrf(page), 'scope': 'account', 'proxies': 'not-json'})
    assert cfg.read_text(encoding='utf-8') == before""")
p.write_text(s, encoding='utf-8')
print('tests fixed')
