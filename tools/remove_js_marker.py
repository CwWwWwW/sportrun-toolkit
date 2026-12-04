from pathlib import Path
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
s = s.replace("document.body.setAttribute('data-js','ok');\n", "")
p.write_text(s, encoding='utf-8')
print('marker removed')
