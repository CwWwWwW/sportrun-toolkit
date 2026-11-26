from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace('import html, json, secrets, sys, threading, urllib.parse, webbrowser', 'import html, json, secrets, sys, urllib.parse, webbrowser')
s = s.replace('def render_page(csrf, message=\'\'):', 'def render_page(csrf, message=\'\'):')
old = '''    return PAGE % {
        'csrf': csrf, 'message': banner, 'fields': render_fields(cfg),
        'accounts': render_accounts(cfg), 'presets': presets,
        'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'openid': html.escape(str(cfg.get('openid', ''))[:4] + '****'),
        'userid': html.escape(str(cfg.get('userid', ''))[:4] + '****'),
    }'''
new = '''    page = PAGE
    for key, val in (
            ('{{csrf}}', csrf),
            ('{{message}}', banner),
            ('{{fields}}', render_fields(cfg)),
            ('{{accounts}}', render_accounts(cfg)),
            ('{{presets}}', presets),
            ('{{time}}', datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
            ('{{openid}}', html.escape(str(cfg.get('openid', ''))[:4] + '****')),
            ('{{userid}}', html.escape(str(cfg.get('userid', ''))[:4] + '****')),
    ):
        page = page.replace(key, val)
    return page'''
assert old in s, 'render_page pattern missing'
s = s.replace(old, new)
for token in ('csrf', 'message', 'fields', 'accounts', 'presets', 'time', 'openid', 'userid'):
    s = s.replace('%%(%s)s' % token, '{{%s}}' % token)
s = s.replace('import argparse, threading', 'import argparse')
p.write_text(s, encoding='utf-8')
print('webui formatting fixed')

p = Path('tests/test_webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace('from http.server import ThreadingHTTPServer\n', '')
p.write_text(s, encoding='utf-8')
print('test import fixed')
