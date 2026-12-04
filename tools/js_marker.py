from pathlib import Path
p = Path('src/sportrun/gui_page.py')
s = p.read_text(encoding='utf-8')
if "data-js" not in s:
    s = s.replace("const CSRF = '{{csrf}}';", "const CSRF = '{{csrf}}';\ndocument.body.setAttribute('data-js','ok');")
    p.write_text(s, encoding='utf-8')
    print('marker added')
else:
    print('marker exists')
