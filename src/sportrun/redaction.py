"""Pure text/object redaction helpers (stdlib only).

No file, OS, network, configuration or business imports. The ``privacy``
module keeps compatibility wrappers and delegates here.
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from urllib.parse import unquote

SENSITIVE_KEYS = {
    'openid', 'userid', 'sign', 'datakey', 'linekey', 'schoolkey', 'deviceid',
    'token', 'code', 'mobileno', 'idcard', 'realname', 'studentno', 'sessionkey',
    'authorization', 'proxyauthorization', 'cookie', 'setcookie', 'password',
    'passwd', 'pwd', 'secret', 'apikey', 'accesskey', 'privatekey',
    'accesstoken', 'refreshtoken', 'idtoken', 'authtoken', 'sessionid',
    'session', 'phonenumber', 'mobilenumber', 'email', 'clientsecret',
    'sessiontoken', 'credentials', 'credential', 'jwt', 'accesskeyid',
    'phone', 'mobile', 'signature', 'auth', 'authcode', 'verificationcode',
    'verifycode', 'smscode', 'captchacode', 'invitecode',
}
SENSITIVE_SUFFIXES = (
    'token', 'secret', 'password', 'passwd', 'pwd', 'cookie', 'authorization',
    'credential', 'credentials', 'openid', 'userid', 'datakey', 'linekey',
    'schoolkey', 'deviceid', 'sessionkey', 'sessionid', 'apikey', 'accesskey',
    'privatekey', 'mobileno', 'mobilenumber', 'phonenumber', 'idcard',
    'realname', 'studentno', 'email', 'jwt', 'accesskeyid',
    'session', 'signature', 'auth', 'authcode', 'verificationcode',
    'verifycode', 'smscode', 'captchacode', 'invitecode',
)
SENSITIVE_KEY_TOKENS = {
    'token', 'secret', 'password', 'passwd', 'pwd', 'cookie', 'authorization',
    'credential', 'credentials', 'openid', 'userid', 'datakey', 'linekey',
    'schoolkey', 'deviceid', 'sessionkey', 'sessionid', 'apikey', 'accesskey',
    'privatekey', 'mobileno', 'mobilenumber', 'phonenumber', 'idcard',
    'realname', 'studentno', 'email', 'jwt', 'accesskeyid', 'sign', 'signature',
    'auth', 'phone', 'mobile', 'session', 'device',
}
BENIGN_KEY_SUFFIX_TOKENS = {
    'count', 'enabled', 'time', 'timeout', 'changed', 'status', 'flag',
    'ready', 'type', 'version', 'length', 'size', 'at',
}
OPENID_RE = re.compile(r'\bori[A-Za-z0-9_\-]{15,}\b')
HEX32_RE = re.compile(r'\b(?:[0-9a-fA-F]{32}|[0-9a-fA-F]{40}|[0-9a-fA-F]{64})\b')
USERID_RE = re.compile(r'\b\d{16,24}\b')
SIGN_RE = re.compile(r'(sign["\s:=]+)[0-9a-fA-F]{32}')
JWT_RE = re.compile(
    r'(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{5,}={0,2}\.'
    r'[A-Za-z0-9_-]{0,}={0,2}\.[A-Za-z0-9_-]{0,}={0,2}'
    r'(?![A-Za-z0-9_-])'
)
AUTH_HEADER_RE = re.compile(
    r'(?im)(\b(?:authorization|proxy-authorization|cookie|set-cookie)\s*:\s*)([^\r\n]+)'
)
BEARER_RE = re.compile(r'(?i)(\bBearer\s+)[^\s,;]+')
USERINFO_RE = re.compile(r'(?i)(\b[a-z][a-z0-9+.-]*://)([^/\s:@]+):([^/\s@]+)@')
PERCENT_KV_RE = re.compile(
    r'(?i)(?P<prefix>(?<![A-Za-z0-9_%])'
    r'(?P<key>(?:%(?!3[dD])[0-9A-Fa-f]{2}|[A-Za-z_])'
    r'(?:[A-Za-z0-9_.\-]|%(?!3[dD])[0-9A-Fa-f]{2})*)'
    r'\s*(?:=|%3[dD])\s*)(?P<value>[^\s&]+)'
)
KV_RE = re.compile(
    r'(?i)(?P<prefix>(?P<key>'
    r'(?P<dqkey>"(?:\\.|[^"\\])*")|'
    r"(?P<sqkey>'(?:\\.|[^'\\])*')|"
    r'(?<![A-Za-z0-9_])(?P<barekey>[A-Za-z_][A-Za-z0-9_.\-]{0,80})'
    r')\s*[:=]\s*)'
    r'(?:"(?P<dq>(?:\\.|[^"\\])*)"|'
    r"'(?P<sq>(?:\\.|[^'\\])*)'|"
    r'(?P<bare>[^\s&\"\',;}\]?]+))'
)


def mask_text(s):
    if not isinstance(s, str):
        return s
    return _mask_text(s, 0)


def _mask_text(s, depth):
    s = OPENID_RE.sub(lambda m: m.group(0)[:4] + '****', s)
    s = JWT_RE.sub('****', s)
    s = HEX32_RE.sub(lambda m: m.group(0)[:6] + '****' + m.group(0)[-4:], s)
    s = USERID_RE.sub(lambda m: m.group(0)[:4] + '****' + m.group(0)[-2:], s)
    s = SIGN_RE.sub(lambda m: m.group(1) + '****', s)
    s = AUTH_HEADER_RE.sub(lambda m: m.group(1) + '****', s)
    s = BEARER_RE.sub(lambda m: m.group(1) + '****', s)
    s = USERINFO_RE.sub(lambda m: m.group(1) + '****:****@', s)

    def _mask_kv(match):
        prefix = match.group('prefix')
        if match.group('dqkey') is not None:
            key = match.group('dqkey')[1:-1]
            try:
                key = json.loads('"' + key + '"')
            except Exception:
                pass
        elif match.group('sqkey') is not None:
            key = match.group('sqkey')[1:-1]
        else:
            key = match.group('barekey') or ''
        if not _is_sensitive_key(key):
            raw_dq = match.group('dq')
            raw_sq = match.group('sq')
            if raw_dq is not None and ('\\' in raw_dq or "'" in raw_dq):
                if depth >= 8:
                    return prefix + '"****"'
                try:
                    decoded = json.loads('"' + raw_dq + '"')
                    return prefix + json.dumps(
                        _mask_text(decoded, depth + 1), ensure_ascii=False,
                    )
                except Exception:
                    return prefix + '"****"'
            if raw_sq is not None and ('\\' in raw_sq or '"' in raw_sq):
                if depth >= 8:
                    return prefix + "'****'"
                try:
                    decoded = raw_sq.replace("\\'", "'").replace('\\\\', '\\')
                    masked = _mask_text(decoded, depth + 1)
                    return prefix + "'" + masked.replace('\\', '\\\\').replace("'", "\\'") + "'"
                except Exception:
                    return prefix + "'****'"
            return match.group(0)
        if match.group('dq') is not None:
            return prefix + '"****"'
        if match.group('sq') is not None:
            return prefix + "'****'"
        return prefix + '****'

    s = KV_RE.sub(_mask_kv, s)

    def _mask_percent_kv(match):
        if '%' not in match.group('prefix'):
            return match.group(0)
        key = unquote(match.group('key'))
        if _is_sensitive_key(key):
            return match.group('prefix') + '****'
        return match.group(0)

    s = PERCENT_KV_RE.sub(_mask_percent_kv, s)
    return s


def _is_sensitive_key(key):
    compact = re.sub(r'[^a-z0-9]', '', key.lower())
    forms = [compact]
    if compact.endswith('s'):
        forms.append(compact[:-1])
    for form in forms:
        if form in SENSITIVE_KEYS or any(
            form.endswith(suffix) for suffix in SENSITIVE_SUFFIXES
        ):
            return True
    text = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', key)
    text = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', text)
    tokens = [part.lower() for part in re.split(r'[^A-Za-z0-9]+', text) if part]
    for idx, token in enumerate(tokens):
        singular = token[:-1] if token.endswith('s') and token[:-1] in SENSITIVE_KEY_TOKENS else token
        if singular not in SENSITIVE_KEY_TOKENS:
            continue
        following = tokens[idx + 1] if idx + 1 < len(tokens) else ''
        if following in BENIGN_KEY_SUFFIX_TOKENS:
            continue
        return True
    return False


def _redact_obj(obj, depth, active, budget, mask_fn=None):
    if mask_fn is None:
        mask_fn = mask_text
    if type(depth) is bool:
        depth = int(depth)
    if type(depth) is not int:
        return '...'
    if depth < 0:
        depth = 0
    if depth > 8:
        return '...'
    budget[0] -= 1
    if budget[0] < 0:
        return '...'
    if isinstance(obj, Mapping):
        marker = id(obj)
        if marker in active:
            return '[circular]'
        active.add(marker)
        try:
            out = {}
            for k, v in obj.items():
                budget[0] -= 1
                if budget[0] < 0:
                    return '...'
                if type(k) is not str:
                    out['<non-string-key>'] = '****'
                    continue
                safe_key = mask_fn(k)
                if _is_sensitive_key(k):
                    out[safe_key] = '****'
                else:
                    out[safe_key] = _redact_obj(v, depth + 1, active, budget, mask_fn)
            return out
        finally:
            active.discard(marker)
    if isinstance(obj, (list, tuple, set, frozenset)):
        marker = id(obj)
        if marker in active:
            return '[circular]'
        active.add(marker)
        try:
            values = []
            for v in obj:
                if budget[0] <= 0:
                    return '...'
                values.append(_redact_obj(v, depth + 1, active, budget, mask_fn))
            return tuple(values) if isinstance(obj, tuple) else values
        finally:
            active.discard(marker)
    if type(obj) is str:
        return mask_fn(obj)
    if type(obj) in (bool, int, float, type(None)):
        return obj
    return '****'


def redact_obj(obj, depth=0):
    """Recursively redact sensitive mapping keys and embedded strings.

    Cycles and depth overflow become fixed markers; any unexpected traversal
    failure fails closed to a marker instead of returning the original data.
    """
    try:
        return _redact_obj(obj, depth, set(), [2000])
    except Exception:
        return '****'


def redact_json(data):
    try:
        return json.dumps(redact_obj(data), ensure_ascii=False, allow_nan=False)
    except Exception:
        # Never call str/repr on an unredacted/unserializable object: it may
        # contain the secret that caused serialization to fail.
        return '"****"'
