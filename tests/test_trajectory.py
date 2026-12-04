import json
from pathlib import Path

from sportrun import runner as R


def test_build_runpoints_format(monkeypatch):
    monkeypatch.setattr(R, 'TEMPLATE_PATH', Path('work/nonexistent_template.json'))
    line = {'lineArray': [
        {'longitude': '121.657749', 'latitude': '31.281093'},
        {'longitude': '121.658012', 'latitude': '31.280533'},
        {'longitude': '121.657266', 'latitude': '31.280280'},
    ]}
    text = R.build_runpoints(line, 1796380000.0, 450, 1520.0, 31.280848, 121.656922)
    rows = text.split(chr(13) + chr(10))
    assert len(rows) == 31
    for row in rows:
        assert len(row.split(',')) == 6
    assert rows[0].split(',')[3] == '4'
    assert rows[-1].split(',')[3] == '3'
    assert abs(float(rows[-1].split(',')[4]) - 1520.0) < 0.01
    assert rows[0].split(',')[5].count(':') == 2


def test_upload_trajectory_multipart_and_sign(monkeypatch):
    captured = {}

    class Resp:
        status_code = 200
        text = '{"retcode":"000000"}'

        def json(self):
            return {'retcode': '000000', 'fileId': 'f1'}

    def fake_post(url, files=None, data=None, headers=None, timeout=None):
        captured.update({'url': url, 'files': files, 'data': data, 'headers': headers})
        return Resp()

    monkeypatch.setattr(R.requests, 'post', fake_post)
    res = R.upload_trajectory('detail1', '0,121.6,31.2,4,0.0,2026/12/4 18:00:00')
    assert res['retcode'] == '000000'
    d = captured['data']
    assert d['detailId'] == 'detail1'
    assert d['fileType'] == 2 and d['imageType'] == 1
    base = {'openid': R.OPENID, 'fileType': 2, 'imageType': 1, 'batchNo': d['batchNo']}
    assert d['sign'] == R.md5(R.sort_key(base, R.DATAKEY))
    assert captured['files']['fileImg'][0] == 'detail1.txt'
    assert captured['url'].endswith('/f/api/uploadFile')


def test_build_runpoints_uses_real_template(monkeypatch, tmp_path):
    tpl = {'points': [[121.6569, 31.2808], [121.6575, 31.2810], [121.6569, 31.2808]]}
    p = tmp_path / 'tpl.json'
    p.write_text(json.dumps(tpl), encoding='utf-8')
    monkeypatch.setattr(R, 'TEMPLATE_PATH', p)
    line = {'lineArray': [{'longitude': '121.657749', 'latitude': '31.281093'}]}
    text = R.build_runpoints(line, 1796380000.0, 450, 1520.0, 31.280848, 121.656922)
    rows = text.split(chr(13) + chr(10))
    assert len(rows) == 3
    assert rows[0].split(',')[1] == '121.656900'
    assert rows[0].split(',')[3] == '4'
    assert rows[-1].split(',')[3] == '3'
    assert abs(float(rows[-1].split(',')[4]) - 1520.0) < 0.01
