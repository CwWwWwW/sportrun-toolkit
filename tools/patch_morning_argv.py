from pathlib import Path
import re
p = Path('src/sportrun/morning.py')
s = p.read_text(encoding='utf-8')
old = """def main():
    mode = 'watch'
    if '--test' in sys.argv:
        mode = 'test'
    elif '--now' in sys.argv:
        mode = 'now'
"""
new = """def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    mode = 'watch'
    if '--test' in args:
        mode = 'test'
    elif '--now' in args:
        mode = 'now'
"""
assert old in s, 'pattern not found'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('morning main argv patched')
