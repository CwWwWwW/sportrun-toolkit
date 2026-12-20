import ast
import json
from pathlib import Path

from sportrun import privacy, redaction


def test_mask_text_masks_embedded_sensitive_values_and_tokens():
    openid = 'oriSYNTHETICVALUE000000000001'
    access = 'tok-synthetic-access-value'
    password = 'pass-synthetic-value'
    bearer = 'bearer-synthetic-value'
    jwt = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJzeW50aGV0aWMifQ.c2lnbmF0dXJl'
    text = (
        '{"access_token": "%s", "password": "%s", "realName": "张三", '
        '"phoneNumber": "13800138000", "nested": {"openid": "%s"}} '
        'Authorization: Bearer %s\nCookie: sid=synthetic-cookie; theme=dark\n'
        'GET https://example.invalid/x?token=%s&sign=%s # %s'
    ) % (access, password, openid, bearer, access, 'a' * 32, jwt)
    out = privacy.mask_text(text)
    for raw in (openid, access, password, bearer, jwt, '张三', '13800138000', 'synthetic-cookie'):
        assert raw not in out
    assert 'access_token' in out and '****' in out
    assert 'Authorization' in out and 'Cookie' in out
    assert privacy.mask_text(123) == 123


def test_mask_text_masks_aliases_escaped_json_keys_and_jwt_shapes():
    aliases = [
        'opaque-client-secret', 'opaque-session-token', 'opaque-phone-number',
        'opaque-credentials', 'opaque-jwt', 'opaque-escaped-token',
    ]
    text = (
        '{"client_secret":"%s","session_token":"%s","phone_number":"%s",'
        '"credentials":"%s","jwt":"%s","\\u0074oken":"%s"}'
    ) % tuple(aliases)
    out = privacy.mask_text(text)
    for raw in aliases:
        assert raw not in out
    jwt_padded = 'eyJhbGciOiJub25lIn0.eyJzdWIiOiJ4In0.'
    jwt_short_sig = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ4In0.c2ln'
    jwt_padded_segments = 'eyJhbGciOiJIUzI1NiJ9=.eyJzdWIiOiJ4In0=.c2lnbmF0dXJl'
    out2 = privacy.mask_text(
        'a %s b %s c %s d %s' % (
            jwt_padded, jwt_short_sig, jwt_padded_segments, 'f' * 64,
        )
    )
    for raw in (jwt_padded, jwt_short_sig, jwt_padded_segments, 'f' * 64):
        assert raw not in out2


def test_redaction_masks_plural_keys_nested_json_strings_and_encoded_urls():
    data = {
        'accessTokens': ['opaque-access-tokens'],
        'refreshTokens': {'value': 'opaque-refresh-tokens'},
        'secrets': {'db': 'opaque-secrets'},
        'cookies': 'opaque-cookies',
    }
    out = privacy.redact_obj(data)
    rendered = json.dumps(out, ensure_ascii=False)
    for raw in ('opaque-access-tokens', 'opaque-refresh-tokens', 'opaque-secrets', 'opaque-cookies'):
        assert raw not in rendered
    assert 'tokens=opaque-synthetic-token' not in privacy.mask_text('tokens=opaque-synthetic-token')

    nested = '{"payload":"{\\"access_token\\":\\"opaque-nested-json\\"}"}'
    masked_nested = privacy.mask_text(nested)
    assert 'opaque-nested-json' not in masked_nested
    assert 'access_token' in masked_nested

    single_quoted_nested = json.dumps({'payload': str({'access_token': 'opaque-single-nested'})})
    masked_single = privacy.mask_text(single_quoted_nested)
    assert 'opaque-single-nested' not in masked_single
    assert 'access_token' in masked_single

    url = (
        'https://synthetic-user:synthetic-password@example.invalid/x?'
        'access%5Ftoken=opaque-percent-name&token%3Dopaque-percent-separator'
    )
    masked_url = privacy.mask_text(url)
    for raw in ('synthetic-user', 'synthetic-password',
                'opaque-percent-name', 'opaque-percent-separator'):
        assert raw not in masked_url


def test_mask_text_restores_phone_signature_auth_and_code_composites():
    secrets = [
        '13900139000', 'opaque-signature', 'opaque-auth', 'opaque-auth-code',
        'opaque-verify-code', 'opaque-session-value',
    ]
    text = (
        'phone=%s signature=%s auth=%s auth_code=%s verification_code=%s '
        'user_session=%s' % tuple(secrets)
    )
    out = privacy.mask_text(text)
    for raw in secrets:
        assert raw not in out
    benign = 'mobile_time=1 auth_enabled=1 session_timeout=10 sign_count=3 country_code=86 status_code=200'
    assert privacy.mask_text(benign) == benign
    assert privacy.mask_text(r"password='abc\'def'") == "password='****'"


def test_redact_obj_masks_nested_camel_and_separator_keys():
    data = {
        'outer': {
            'accessToken': 'tok-nested',
            'user_profile': {'real_name': '李四', 'phoneNumber': '13900139000'},
        },
        'items': [{'refresh_token': 'refresh-nested'}, ('plain', {'idCard': 'synthetic-id'})],
        'safe': 'ordinary text',
    }
    out = privacy.redact_obj(data)
    text = json.dumps(out, ensure_ascii=False)
    for raw in ('tok-nested', 'refresh-nested', '李四', '13900139000', 'synthetic-id'):
        assert raw not in text
    assert out['outer']['accessToken'] == '****'
    assert out['outer']['user_profile']['real_name'] == '****'
    assert out['outer']['user_profile']['phoneNumber'] == '****'
    assert out['items'][0]['refresh_token'] == '****'
    assert out['safe'] == 'ordinary text'


def test_redact_obj_masks_prefixed_api_keys_without_overmatching_audit_flags():
    out = privacy.redact_obj({
        'headers': {'X-Api-Key': 'opaque-x-api-key'},
        'MyApiKey': 'opaque-my-api-key',
        'AccessKeyId': 'opaque-access-key-id',
        'datakey_changed': False,
        'status_code': 200,
    })
    assert out['headers']['X-Api-Key'] == '****'
    assert out['MyApiKey'] == '****'
    assert out['AccessKeyId'] == '****'
    assert out['datakey_changed'] is False
    assert out['status_code'] == 200


def test_redact_obj_masks_phone_signature_auth_and_code_composites():
    data = {
        'phone': '13900139000', 'mobile': '13800138000',
        'signature': 'opaque-signature', 'auth': 'opaque-auth',
        'verification_code': '123456', 'user_session': 'opaque-session',
        'mobile_time': 10, 'auth_enabled': True,
        'session_timeout': 30, 'sign_count': 2, 'country_code': 86,
    }
    out = privacy.redact_obj(data)
    for key in ('phone', 'mobile', 'signature', 'auth', 'verification_code', 'user_session'):
        assert out[key] == '****'
    for key in ('mobile_time', 'auth_enabled', 'session_timeout', 'sign_count', 'country_code'):
        assert out[key] == data[key]


def test_composite_keys_with_sensitive_token_and_trailing_suffix():
    data = {
        'sign_key': 'opaque-sign-key',
        'auth_key': 'opaque-auth-key',
        'phone_no': '13900139000',
        'user_phone': '13900139000',
        'user_mobile': '13900139000',
        'email_address': 'synthetic@example.invalid',
        'session_key_id': 'opaque-session-key-id',
        'device_id_hash': 'opaque-device-hash',
        'sign_count': 4,
        'auth_enabled': True,
        'mobile_time': 10,
        'session_timeout': 30,
        'country_code': 86,
        'status_code': 200,
    }
    out = privacy.redact_obj(data)
    for key in list(data)[:8]:
        assert out[key] == '****', key
    for key in list(data)[8:]:
        assert out[key] == data[key], key
    text = (
        'sign_key=opaque-sign-key phone_no=13900139000 '
        'email_address=synthetic@example.invalid device_id_hash=opaque-device-hash'
    )
    masked = privacy.mask_text(text)
    for raw in ('opaque-sign-key', '13900139000', 'synthetic@example.invalid', 'opaque-device-hash'):
        assert raw not in masked


def test_redact_obj_budget_covers_sensitive_and_non_string_mapping_entries():
    sensitive = {f'k{i}token': 'x' for i in range(2500)}
    assert privacy.redact_obj(sensitive) == '...'
    assert privacy.redact_obj({i: 'x' for i in range(2500)}) == '...'
    assert privacy.redact_obj([1] * 2100) == '...'


def test_redact_obj_interrupts_cycles_and_depth_overflow_without_leak():
    cycle = {}
    cycle['self'] = cycle
    cycle['secret'] = 'oriCYCLEVALUE00000000000000001'
    out = privacy.redact_obj(cycle)
    assert out['self'] == '[circular]'
    assert out['secret'] == '****'

    nested_list = []
    nested_list.append(nested_list)
    out_list = privacy.redact_obj(nested_list)
    assert out_list[0] == '[circular]'

    deep = 'oriDEEPVALUE000000000000000001'
    node = {'leaf': deep}
    for _ in range(12):
        node = {'next': node}
    out_deep = privacy.redact_obj(node)
    assert deep not in json.dumps(out_deep)
    assert privacy.redact_obj(node, depth=10) == '...'
    assert deep not in json.dumps(privacy.redact_obj({'leaf': deep}, depth=-5))


def test_redact_json_fails_closed_without_calling_str_or_repr():
    class LeakyObject:
        called = False

        def __str__(self):
            self.called = True
            return 'RAW_SECRET_STR'

        def __repr__(self):
            self.called = True
            return 'RAW_SECRET_REPR'

    payload = {'normal': 'oriJSONLEAK000000000000000001', 'bad': LeakyObject()}
    out = privacy.redact_json(payload)
    assert 'RAW_SECRET' not in out and 'oriJSONLEAK' not in out
    assert payload['bad'].called is False
    assert '****' in json.loads(out).values()


def test_redact_obj_does_not_str_non_string_keys_or_unknown_leaves():
    class LeakyKey:
        called = False

        def __str__(self):
            self.called = True
            raise AssertionError('__str__ must not be called')

        __repr__ = __str__

    class LeakyLeaf:
        called = False

        def __str__(self):
            self.called = True
            raise AssertionError('__str__ must not be called')

        __repr__ = __str__

    key = LeakyKey()
    leaf = LeakyLeaf()
    out = privacy.redact_obj({key: 'opaque', 'leaf': leaf})
    assert key.called is False and leaf.called is False
    assert out['<non-string-key>'] == '****' and out['leaf'] == '****'


def test_redact_obj_unexpected_traversal_failure_fails_closed():
    class BrokenMapping(dict):
        def items(self):
            raise RuntimeError('synthetic traversal failure')

    assert privacy.redact_obj(BrokenMapping(secret='raw')) == '****'
    assert privacy.redact_json({'n': float('nan')}) == '"****"'
    assert privacy.redact_obj({'x': 'y'}, depth=float('nan')) == '...'
    assert privacy.redact_obj({'x': 'y'}, depth=None) == '...'
    assert privacy.redact_obj({'x': 'y'}, depth=10) == '...'
    assert privacy.redact_obj([1, 2], depth=8) == ['...', '...']
    assert privacy.redact_obj([1, 2], depth=7) == [1, 2]
    assert privacy.redact_obj({1: 'one'}) == {'<non-string-key>': '****'}


def test_redaction_module_matches_privacy_facade_on_fictional_nested_data():
    text = (
        'synthetic-openid=oriSYNTHETICVALUE000000000001 '
        'password="opaque-pass" nested="{\\"access_token\\":\\"opaque-nested\\"}"'
    )
    payload = {
        'access_token': 'opaque-token',
        'nested': {'real_name': '张三', 'safe': 'ordinary'},
        'items': [
            {'refresh_token': 'opaque-refresh'},
            {'note': 'oriSYNTHETICVALUE000000000001'},
        ],
    }
    assert redaction.mask_text(text) == privacy.mask_text(text)
    assert redaction.redact_obj(payload) == privacy.redact_obj(payload)
    assert redaction.redact_json(payload) == privacy.redact_json(payload)
    rendered = redaction.redact_json(payload)
    assert 'opaque-token' not in rendered and 'opaque-refresh' not in rendered
    assert privacy.mask_text(123) == 123


def test_redaction_direct_cycle_depth_and_failure_fallbacks():
    cycle = {'access_token': 'opaque-cycle-token'}
    cycle['self'] = cycle
    out = redaction.redact_obj(cycle)
    assert out['self'] == '[circular]'
    assert out['access_token'] == '****'
    deep = {'next': {'next': {'secret': 'opaque-deep-secret'}}}
    assert redaction.redact_obj(deep, depth=10) == '...'

    class BrokenMapping(dict):
        def items(self):
            raise RuntimeError('synthetic traversal failure')

    assert redaction.redact_obj(BrokenMapping(secret='opaque')) == '****'
    assert redaction.redact_json({'n': float('nan')}) == '"****"'


def test_redaction_module_has_only_stdlib_imports():
    source = Path(__file__).resolve().parents[1] / 'src' / 'sportrun' / 'redaction.py'
    tree = ast.parse(source.read_text(encoding='utf-8'))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, node.lineno
            imported.add((node.module or '').split('.')[0])
    assert imported == {'__future__', 'json', 're', 'collections', 'urllib'}


def test_privacy_keeps_compatibility_exports_and_private_aliases():
    for name in (
        'SENSITIVE_KEYS', 'SENSITIVE_SUFFIXES', 'SENSITIVE_KEY_TOKENS',
        'BENIGN_KEY_SUFFIX_TOKENS', 'OPENID_RE', 'HEX32_RE', 'USERID_RE',
        'SIGN_RE', 'JWT_RE', 'AUTH_HEADER_RE', 'BEARER_RE', 'USERINFO_RE',
        'PERCENT_KV_RE', 'KV_RE', '_mask_text', '_is_sensitive_key', '_redact_obj',
    ):
        assert getattr(privacy, name) is getattr(redaction, name), name
    for name in (
        'mask_text', 'redact_obj', 'redact_json', 'decode_bytes', 'run_text',
        'rotate_log', 'scrub_file', 'scrub_logs', 'harden_config',
        'clear_clipboard', 'check', 'main',
    ):
        assert callable(getattr(privacy, name)), name


def test_privacy_scrub_file_still_uses_module_mask_text_seam(tmp_path, monkeypatch):
    path = tmp_path / 'fictional.log'
    path.write_text('opaque-fictional-secret', encoding='utf-8')
    seen = []

    def fake_mask(text):
        seen.append(text)
        return text.replace('opaque-fictional-secret', '****')

    monkeypatch.setattr(privacy, 'mask_text', fake_mask)
    assert privacy.scrub_file(path) is True
    assert path.read_text(encoding='utf-8') == '****'
    assert seen == ['opaque-fictional-secret']


def test_privacy_redact_json_still_uses_module_redact_obj_seam(monkeypatch):
    seen = []

    def fake_redact(data):
        seen.append(data)
        return {'mock': '****'}

    monkeypatch.setattr(privacy, 'redact_obj', fake_redact)
    payload = {'opaque': 'value'}
    assert json.loads(privacy.redact_json(payload)) == {'mock': '****'}
    assert seen == [payload]


def test_privacy_redact_obj_still_uses_module_mask_text_seam(monkeypatch):
    calls = []

    def fake_mask(value):
        calls.append(value)
        return 'masked:' + value

    monkeypatch.setattr(privacy, 'mask_text', fake_mask)
    data = {'note': ['leaf'], 'access_token': 'opaque'}
    assert privacy.redact_obj(data) == {
        'masked:note': ['masked:leaf'],
        'masked:access_token': '****',
    }
    assert calls == ['note', 'leaf', 'access_token']
    assert redaction.redact_obj(data) == {
        'note': ['leaf'],
        'access_token': '****',
    }


def test_percent_encoded_sensitive_keys_fully_and_mixed_encoded():
    cases = {
        'https://example.invalid/?%74oken=fictional_value':
            'https://example.invalid/?%74oken=****',
        'https://example.invalid/?%74%6F%6B%65%6E=fictional_value':
            'https://example.invalid/?%74%6F%6B%65%6E=****',
        'https://example.invalid/?to%6Ben=fictional_value':
            'https://example.invalid/?to%6Ben=****',
        'https://example.invalid/?access%5Ftoken=fictional_value':
            'https://example.invalid/?access%5Ftoken=****',
        'https://example.invalid/?%74oken%3Dfictional_value':
            'https://example.invalid/?%74oken%3D****',
    }
    for text, expected in cases.items():
        assert redaction.mask_text(text) == expected
        assert privacy.mask_text(text) == expected


def test_percent_encoded_non_sensitive_keys_and_surrounding_text_stay_unchanged():
    text = 'prefix https://example.invalid/?%6Eote=fictional_value&safe=ordinary suffix'
    assert redaction.mask_text(text) == text
    assert privacy.mask_text(text) == text


def test_already_masked_percent_encoded_values_are_idempotent_and_safe_kept():
    already = 'https://example.invalid/?%74oken=****&%6Eote=keep&safe=ordinary'
    assert redaction.mask_text(already) == already
    assert privacy.mask_text(already) == already

    text = 'https://example.invalid/?%74oken=fictional_value&%6Eote=keep&safe=ordinary'
    once = redaction.mask_text(text)
    assert once == (
        'https://example.invalid/?%74oken=****&%6Eote=keep&safe=ordinary'
    )
    assert privacy.mask_text(text) == once
    assert redaction.mask_text(once) == once


def test_percent_encoded_separator_with_plain_equals_in_value_masks_whole_value():
    cases = {
        'https://example.invalid/?%74oken%3Dfictional_value=ordinary&safe=keep':
            'https://example.invalid/?%74oken%3D****&safe=keep',
        'https://example.invalid/?%74%6F%6B%65%6E%3dfictional=value&safe=keep':
            'https://example.invalid/?%74%6F%6B%65%6E%3d****&safe=keep',
    }
    for text, expected in cases.items():
        assert redaction.mask_text(text) == expected
        assert privacy.mask_text(text) == expected
