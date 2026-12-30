import re
from pathlib import Path

from sportrun import __version__, cli, cli_help

ROOT = Path(__file__).resolve().parents[1]


def _read_version(path, pattern):
    text = path.read_text(encoding='utf-8')
    match = re.search(pattern, text, re.M)
    assert match, path
    return match.group(1)


def test_version_single_source():
    pyproject = _read_version(ROOT / 'pyproject.toml', r'^version\s*=\s*["\']([^"\']+)["\']')
    notes = _read_version(ROOT / 'release_notes.md', r'^## SportRun Toolkit v([0-9.]+)')
    assert __version__ == pyproject == notes
    assert cli_help.VERSION == __version__


def test_cli_version_output(capsys):
    assert cli.main(['-V']) == 0
    short = capsys.readouterr().out.strip().splitlines()
    assert short[0] == 'sportrun ' + __version__
    assert len(short) == 1
    assert cli.main(['--version']) == 0
    long = capsys.readouterr().out.strip().splitlines()
    assert long[0] == 'sportrun ' + __version__
    assert len(long) >= 2
