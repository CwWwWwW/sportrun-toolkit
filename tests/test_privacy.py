
from sportrun import privacy


def test_mask_text_masks_openid_and_keys():
    s = 'openid=oriTEST0000000000000000000 userid=20250101000000000000 sign=45fd21349be7446995d3b6205906f467 datakey=0123456789abcdef0123456789abcdef'
    m = privacy.mask_text(s)
    assert 'oriTEST0000000000000000000' not in m
    assert '20250101000000000000' not in m
    assert '45fd21349be7446995d3b6205906f467' not in m
    assert '0123456789abcdef0123456789abcdef' not in m
    assert 'sign=' in m


def test_redact_obj_masks_sensitive_keys():
    data = {'openid': 'x' * 30, 'userid': '12345678901234567890', 'sign': 'abc',
            'other': 'hello oriTEST0000000000000000000'}
    out = privacy.redact_obj(data)
    assert out['openid'] == '****'
    assert out['userid'] == '****'
    assert out['sign'] == '****'
    assert 'oriTEST0000000000000000000' not in out['other']


def test_rotate_log(tmp_path):
    p = tmp_path / 'x.log'
    p.write_text('a' * 200, encoding='utf-8')
    privacy.rotate_log(p, max_bytes=100, keep=1)
    assert (tmp_path / 'x.log.1').exists()
    assert not p.exists()


def test_scrub_file(tmp_path):
    p = tmp_path / 'log.txt'
    p.write_text('openid=oriTEST0000000000000000000', encoding='utf-8')
    assert privacy.scrub_file(p)
    text = p.read_text(encoding='utf-8')
    assert 'oriTEST0000000000000000000' not in text


def test_check_report_structure():
    rep = privacy.check()
    assert 'config' in rep and 'work_logs' in rep
    assert rep['config']['profile']['ua_is_android'] in (True, False)


def test_decode_bytes_gbk_windows_output():
    # Windows 中文系统 icacls/schtasks 输出是 GBK，不能抛 UnicodeDecodeError
    raw = '成功处理 1 个文件'.encode('gbk')
    text = privacy.decode_bytes(raw)
    assert isinstance(text, str) and text
    assert privacy.decode_bytes(b'plain-ascii') == 'plain-ascii'
    assert privacy.decode_bytes(b'\xff\xfe') is not None


def test_run_text_never_raises():
    import sys
    out = privacy.run_text([sys.executable, '-c', 'print(123)'])
    assert '123' in out
