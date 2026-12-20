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

def test_config_reads_gbk_and_bom(tmp_path):
    import json as _json
    from sportrun import config
    data = {'openid': 'oriGBK000000000000000001', 'userid': '20250101000000000055'}
    gbk = tmp_path / 'gbk.json'
    gbk.write_bytes(_json.dumps(data, ensure_ascii=False).encode('gbk'))
    assert config.read_json_file(gbk)['openid'] == data['openid']
    bom = tmp_path / 'bom.json'
    bom.write_bytes(b'\xef\xbb\xbf' + _json.dumps(data).encode('utf-8'))
    assert config.read_json_file(bom)['userid'] == data['userid']
