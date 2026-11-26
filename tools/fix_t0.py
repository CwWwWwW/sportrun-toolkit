from pathlib import Path
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
s = s.replace("'duration': round(time.time() - t0)", "'duration': round(time.time() - t_run0)")
p.write_text(s, encoding='utf-8')
print('fixed t0')