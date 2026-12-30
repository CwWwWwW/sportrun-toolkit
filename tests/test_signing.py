
from sportrun.api import md5, sort_key


def test_sort_key_orders_and_filters():
    data = {'userid': '1', 'openid': 'abc', 'brand': 'Xiaomi', 'empty': '', 'zero': '0'}
    assert sort_key(data, 'KEY') == 'brand=Xiaomi&openid=abc&userid=1&key=KEY'


def test_md5_signature_deterministic():
    data = {'openid': 'o', 'runType': '1', 'longitude': '121.0', 'latitude': '31.0'}
    s1 = md5(sort_key(data, 'k'))
    s2 = md5(sort_key(dict(reversed(list(data.items()))), 'k'))
    assert s1 == s2
    assert len(s1) == 32 and all(c in '0123456789abcdef' for c in s1)


def test_sort_key_skips_none():
    assert sort_key({'a': None, 'b': 'x'}, 'k') == 'b=x&key=k'
