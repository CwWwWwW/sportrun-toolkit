from pathlib import Path

# runner: CDP script path via ROOT (frozen-safe)
p = Path('src/sportrun/runner.py')
s = p.read_text(encoding='utf-8')
s = s.replace("    script = Path(__file__).resolve().parents[2] / 'tools' / 'cdp_wxlogin.js'",
              "    script = ROOT / 'tools' / 'cdp_wxlogin.js'")
p.write_text(s, encoding='utf-8')
print('runner cdp path patched')

# pyproject: add gui script
p = Path('pyproject.toml')
s = p.read_text(encoding='utf-8')
if 'sportrun-gui' not in s:
    s = s.replace('sportrun = "sportrun.cli:main"', 'sportrun = "sportrun.cli:main"\nsportrun-gui = "sportrun.launcher:main"')
p.write_text(s, encoding='utf-8')
print('pyproject gui entry added')
