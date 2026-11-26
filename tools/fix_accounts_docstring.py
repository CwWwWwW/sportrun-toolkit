from pathlib import Path
p = Path('src/sportrun/accounts.py')
s = p.read_text(encoding='utf-8')
s = s.replace('# -*- coding: utf-8 -*-' + chr(34)*3, '# -*- coding: utf-8 -*-' + chr(10) + chr(34)*3, 1)
p.write_text(s, encoding='utf-8')
print('fixed docstring')
