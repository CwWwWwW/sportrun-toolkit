from pathlib import Path

# launcher: redirect streams when windowed exe has none
p = Path('src/sportrun/launcher.py')
s = p.read_text(encoding='utf-8')
old = """def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    from . import webui
"""
new = """def _ensure_streams():
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        from .paths import ROOT
        work = ROOT / 'work'
        work.mkdir(parents=True, exist_ok=True)
        fp = open(work / 'gui.log', 'a', encoding='utf-8', buffering=1)
        sys.stdout = fp
        sys.stderr = fp
    except Exception:
        pass


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    _ensure_streams()
    from . import webui
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('launcher streams fixed')

# handler log guard
p = Path('src/sportrun/webui.py')
s = p.read_text(encoding='utf-8')
old = """    def log_message(self, fmt, *args):
        sys.stderr.write('%s %s\\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))
"""
new = """    def log_message(self, fmt, *args):
        try:
            if sys.stderr is not None:
                sys.stderr.write('%s %s\\n' % (datetime.now().strftime('%H:%M:%S'), fmt % args))
        except Exception:
            pass
"""
assert old in s
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('handler log guarded')
