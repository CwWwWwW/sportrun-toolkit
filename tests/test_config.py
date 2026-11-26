import json
from pathlib import Path

from sportrun import config

ROOT = Path(__file__).resolve().parents[1]


def test_example_config_shape():
    data = json.loads(config.EXAMPLE_PATH.read_text(encoding='utf-8'))
    for key in ('api', 'datakey', 'linekey', 'openid', 'userid', 'schoolId', 'ua', 'campus'):
        assert key in data
    assert 'shangchuan' in data['campus']


def test_load_merges_example_and_path(tmp_path):
    p = tmp_path / 'c.json'
    p.write_text(json.dumps({'openid': 'x'}), encoding='utf-8')
    cfg = config.load(p)
    assert cfg['openid'] == 'x'
    assert cfg['api'].startswith('https://')


def test_save_roundtrip(tmp_path):
    p = tmp_path / 'cfg.json'
    config.save({'a': 1}, p)
    assert json.loads(p.read_text(encoding='utf-8')) == {'a': 1}
