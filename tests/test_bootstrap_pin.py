import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / 'tools' / 'WMPFDEBUGGER_PIN.json'


def test_pin_file_is_valid():
    data = json.loads(PIN.read_text(encoding='utf-8'))
    assert re.fullmatch(r'[0-9a-f]{40}', data['ref'])
    assert data['ref'] in data['archive_url']
    assert data['repo'].count('/') == 1
    assert data['archive_url'].startswith('https://codeload.github.com/')


def test_bootstrap_uses_pinned_ref():
    data = json.loads(PIN.read_text(encoding='utf-8'))
    from sportrun import bootstrap
    assert data['ref'] in bootstrap.WMPFDBG_URL
    assert bootstrap.WMPFDBG_REF == data['ref']


def test_wmpfdebugger_not_tracked():
    gitignore = (ROOT / '.gitignore').read_text(encoding='utf-8')
    assert 'work/' in gitignore
