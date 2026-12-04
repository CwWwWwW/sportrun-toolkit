from pathlib import Path

# gui_page: add initial panel token
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
s = s.replace("refreshStatus();\nsetInterval(refreshStatus, 4000);", "{{initial_panel}}\nrefreshStatus();\nsetInterval(refreshStatus, 4000);")
p.write_text(s, encoding='utf-8')
print('gui page token added')

p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
s = s.replace("def render_page(csrf, message=''):", "def render_page(csrf, message='', panel=''):")
s = s.replace("            ('{{status_grid}}', render_status_grid()),",
              "            ('{{status_grid}}', render_status_grid()),\n            ('{{initial_panel}}', (\"showPanel('%s');\" % panel) if panel in ('run', 'server', 'repair') else ''),")
old = """        msg = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('msg', [''])[0]
        self._send(200, render_page(self.server.csrf, msg))"""
new = """        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        msg = (q.get('msg') or [''])[0]
        panel = (q.get('panel') or [''])[0]
        self._send(200, render_page(self.server.csrf, msg, panel))"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('webui initial panel support')
