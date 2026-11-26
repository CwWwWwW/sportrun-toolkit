from pathlib import Path
p = Path('src/sportrun/autoflow.py')
s = p.read_text(encoding='utf-8')
marker = '===================================================================\n\ndef guide():'
assert marker in s, 'marker not found'
s = s.replace(marker, '===================================================================\n' + chr(39)*3 + '\n\ndef guide():')
p.write_text(s, encoding='utf-8')
print('closed GUIDE string')
