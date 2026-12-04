from pathlib import Path
p = Path('tests/test_trajectory.py')
s = p.read_text(encoding='utf-8')
s = s.replace("""    def fake_post(url, files=None, data=None, headers=None, timeout=None):
        captured.update({'url': url, 'files': files, 'data': data, 'headers': headers})
        return Resp()

    monkeypatch.setattr(R.requests, 'post', fake_post)""",
"""    def fake_request(method, url, files=None, data=None, headers=None, timeout=None):
        captured.update({'url': url, 'files': files, 'data': data, 'headers': headers})
        return Resp()

    monkeypatch.setattr(R, '_request', fake_request)""")
p.write_text(s, encoding='utf-8')
print('trajectory test patched')
