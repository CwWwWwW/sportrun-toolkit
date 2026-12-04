from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s:
            print('WARN missing in %s: %r' % (path, a))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8')
    print('patched', path)

patch('src/sportrun/verify.py', [
    ('def main():', 'def main(argv=None):'),
    ('args = ap.parse_args()', 'args = ap.parse_args(argv)'),
])
patch('src/sportrun/bootstrap.py', [
    ('def main():', 'def main(argv=None):'),
    ('args = ap.parse_args()', 'args = ap.parse_args(argv)'),
])
patch('src/sportrun/api.py', [
    ('def main():', 'def main(argv=None):'),
    ('args = ap.parse_args()', 'args = ap.parse_args(argv)'),
])
patch('src/sportrun/keys.py', [('def main():', 'def main(argv=None):')])
patch('src/sportrun/credentials.py', [('def main():', 'def main(argv=None):')])
print('done')
