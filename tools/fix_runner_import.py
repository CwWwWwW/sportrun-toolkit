from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
s = s.replace('from datetime import datetime, date', 'from datetime import datetime, date, timedelta')
p.write_text(s, encoding='utf-8')
print('import fixed')
