from pathlib import Path
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
marker = '<footer>sportrun web'
assert marker in s
section = ('<section class="card"><h2>服务端能看到什么（真实出站复现 + 本次将发送字段）</h2>{{server_view}}</section>\n'
           + marker)
s = s.replace(marker, section, 1)
p.write_text(s, encoding='utf-8')
print('section inserted')
