from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    tomllib = pytest.importorskip('tomli')


REPO = Path(__file__).resolve().parents[1]


def test_pyproject_package_data_only_covers_device_catalog():
    """Static scan; this does not prove what a wheel or sdist would contain."""
    data = tomllib.loads((REPO / 'pyproject.toml').read_text(encoding='utf-8'))
    find = data['tool']['setuptools']['packages']['find']
    assert find['where'] == ['src']
    patterns = data['tool']['setuptools']['package-data']['sportrun']
    assert patterns and all(pattern.startswith('device_catalog/') for pattern in patterns)
    package_root = REPO / 'src' / 'sportrun'
    forbidden_names = {
        'sportrun.json', 'accounts.json', 'api_spec_raw.json',
        'api_probe_result.json', 'sportrun_state.json', '.audit.key',
    }
    for path in package_root.rglob('*'):
        if not path.is_file():
            continue
        assert path.name not in forbidden_names, path.relative_to(REPO)
        assert path.suffix.lower() not in {'.sqlite3', '.db', '.key', '.pem'}, path.relative_to(REPO)


def test_release_assembler_source_mentions_no_known_real_runtime_files():
    """Preliminary source scan only; existing high-risk tools are not cleared."""
    source = (REPO / 'tools' / 'build_release.py').read_text(encoding='utf-8')
    for forbidden in (
        'config/sportrun.json', 'config/accounts.json', 'data/api_spec_raw.json',
        'data/api_probe_result.json', 'data/db/', 'data/db-backups/',
        'sportrun_state.json', '.audit.key',
    ):
        assert forbidden not in source
    assert 'copytree' not in source
    assert "ROOT / 'config' / 'sportrun.example.json'" in source
    assert 'rel.rglob' in source


def test_ci_source_has_no_release_build_commands():
    """Text scan only; this is not a parsed CI workflow policy."""
    ci = (REPO / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'pytest' in ci and 'ruff check' in ci
    for forbidden in ('build_release', 'pyinstaller', 'PyInstaller', 'bdist_wheel', 'python -m build'):
        assert forbidden not in ci


def test_gitignore_has_known_runtime_ignore_rules_only_as_defense():
    """Gitignore is not a packaging control and does not untrack existing files."""
    rules = {
        line.strip() for line in (REPO / '.gitignore').read_text(encoding='utf-8').splitlines()
        if line.strip() and not line.strip().startswith('#')
    }
    for expected in ('config/accounts.json', 'data/db/', 'data/db-backups/', 'work/'):
        assert expected in rules, expected
