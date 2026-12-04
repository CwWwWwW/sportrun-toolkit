from pathlib import Path
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
assert "PAGE = '''" in s
s = s.replace("PAGE = '''", "PAGE = r'''", 1)
p.write_text(s, encoding='utf-8')
print('gui_page switched to raw string')
