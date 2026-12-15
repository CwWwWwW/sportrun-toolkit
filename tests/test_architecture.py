from sportrun import cli, cli_help, errors


def test_exit_codes_documented():
    assert errors.EXIT_OK == 0
    assert errors.EXIT_FAIL == 1
    assert errors.EXIT_USAGE == 2
    assert errors.EXIT_LOAD == 3
    assert errors.EXIT_LOCK == 4
    assert errors.EXIT_INTERRUPT == 130


def test_cli_help_registry_covers_commands():
    names = {c['name'] for c in cli_help.COMMANDS}
    assert set(cli.MODULES) <= names
    for special in ('help', 'flows', 'version'):
        assert special in names
    db_spec = next(c for c in cli_help.COMMANDS if c['name'] == 'db')
    assert 'subdbs' not in {s[0] for s in db_spec['subs']}

def test_no_external_agent_paths_in_project_files():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    files = [root / 'README.md', root / 'pyproject.toml']
    files += list((root / 'docs').glob('*.md'))
    files += list((root / 'src').rglob('*.py'))
    for file in files:
        if not file.exists():
            continue
        text = file.read_text(encoding='utf-8', errors='ignore')
        assert 'deepseek-harness' not in text, file
        assert 'CodexSandbox' not in text, file
