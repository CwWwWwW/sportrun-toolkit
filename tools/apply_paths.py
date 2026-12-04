from pathlib import Path

def patch(path, pairs):
    p = Path(path)
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        if a not in s:
            print('WARN missing in %s: %r' % (path, a[:80]))
        s = s.replace(a, b)
    p.write_text(s, encoding='utf-8')
    print('patched', path)

patch('src/sportrun/config.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/runner.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/api.py', [
 ("BASE_DIR = Path(__file__).resolve().parents[2]", "from .paths import ROOT as BASE_DIR"),
])
patch('src/sportrun/privacy.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/opsec.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/accounts.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/webui.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/doctor.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/keys.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/credentials.py', [
 ("ROOT = Path(__file__).resolve().parents[2]", "from .paths import ROOT"),
])
patch('src/sportrun/bootstrap.py', [
 ("BASE = Path(__file__).resolve().parents[2]", "from .paths import ROOT as BASE"),
])
print('done')
