import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'data' / 'sportrun_endpoints.json'


def load():
    return json.loads(REGISTRY.read_text(encoding='utf-8'))


def test_registry_complete_and_unique():
    entries = load()
    assert len(entries) == 83
    paths = [e['path'] for e in entries]
    assert len(paths) == len(set(paths))
    assert all(p.startswith('/f/') for p in paths)


def test_registry_fields_and_sign_keys():
    keys = {'datakey', 'linekey', 'schoolkey', None}
    for e in load():
        assert 'transport' in e and e['transport'] in ('body', 'query')
        assert e.get('sign_key') in keys
        if e.get('sign_key'):
            assert e.get('sign_fields'), e['path'] + ' has sign_key without sign_fields'


def test_verified_endpoints_are_callable_meta():
    verified = [e for e in load() if e.get('verified')]
    assert len(verified) >= 30


def test_dangerous_endpoints_flagged():
    danger = {e['path'] for e in load() if e.get('danger')}
    for path in ('/f/api/startRun', '/f/api/stopRun', '/f/api/runPunchCard'):
        assert path in danger
