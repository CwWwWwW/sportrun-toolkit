import struct

from sportrun import srlib

APPID = 'wx38e861eeabefe867'


def _fake_plain(size=1200):
    header = b'\xbe' + struct.pack('>III', 0, 0, 0) + b'\xed'
    return header + b'x' * (size - len(header))


def test_plain_magic_detection():
    assert srlib.is_plain(_fake_plain())
    assert not srlib.is_plain(b'V1MMWX' + b'0' * 2000)


def test_encrypt_decrypt_roundtrip():
    plain = _fake_plain()
    enc = srlib.encrypt(plain, APPID)
    assert enc.startswith(b'V1MMWX')
    assert srlib.decrypt(enc, APPID) == plain


def test_encrypt_rejects_bad_input():
    try:
        srlib.encrypt(b'not-a-wxapkg', APPID)
    except AssertionError:
        pass
    else:
        raise AssertionError('should reject invalid plain package')
