from pathlib import Path
p = Path('tests/test_privacy.py')
s = p.read_text(encoding='utf-8')
s = s.rstrip() + '''


def test_decode_bytes_gbk_windows_output():
    # Windows 中文系统 icacls/schtasks 输出是 GBK，不能抛 UnicodeDecodeError
    raw = '成功处理 1 个文件'.encode('gbk')
    text = privacy.decode_bytes(raw)
    assert isinstance(text, str) and text
    assert privacy.decode_bytes(b'plain-ascii') == 'plain-ascii'
    assert privacy.decode_bytes(b'\\xff\\xfe') is not None


def test_run_text_never_raises():
    import sys
    out = privacy.run_text([sys.executable, '-c', 'print(123)'])
    assert '123' in out
'''
p.write_text(s, encoding='utf-8')
print('tests added')
