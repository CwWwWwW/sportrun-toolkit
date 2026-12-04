from pathlib import Path
p = Path('tests/test_trajectory.py')
s = p.read_text(encoding='utf-8')
s = s.replace('from sportrun import runner as R', 'from pathlib import Path\n\nfrom sportrun import runner as R')
s = s.replace('def test_build_runpoints_format():', 'def test_build_runpoints_format(monkeypatch):\n    monkeypatch.setattr(R, \'TEMPLATE_PATH\', Path(\'work/nonexistent_template.json\'))')
s = s.rstrip() + '''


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
'''
s = s.replace('from pathlib import Path\n\nfrom sportrun import runner as R', 'import json\nfrom pathlib import Path\n\nfrom sportrun import runner as R')
p.write_text(s, encoding='utf-8')
print('tests patched')
