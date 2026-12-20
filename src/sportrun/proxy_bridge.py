#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Strict loopback HTTP proxy binding for SportRun network access."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import socket
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import requests

from .paths import ROOT


HOST = '127.0.0.1'
BINDING_PATH = ROOT / 'work' / 'proxy_binding.json'
DEFAULT_ECHO_PROVIDERS = (
    {'id': 'ipify', 'url': 'https://api.ipify.org?format=json', 'ip_path': ['ip']},
    {'id': 'ipwho', 'url': 'https://ipwho.is/', 'ip_path': ['ip']},
    {'id': 'ifconfig', 'url': 'https://ifconfig.me/all.json', 'ip_path': ['ip_addr']},
    {'id': 'ipinfo', 'url': 'https://ipinfo.io/json', 'ip_path': ['ip']},
    {'id': 'ipsb', 'url': 'https://api.ip.sb/geoip', 'ip_path': ['ip']},
)
LEASE_SECONDS = 30 * 60
SCHEMA_VERSION = 1
PROBE_TIMEOUT = 20
PREFLIGHT_GRACE_SECONDS = 15
_HASH_RE = re.compile(r'^[0-9a-f]{16}$')
_PORT_RE = re.compile(r'^[0-9]{1,5}$')
_CACHE: dict[str, tuple[float, dict]] = {}


class ProxyGateError(RuntimeError):
    """Fail-closed error raised before a gated request can be sent."""

    def __init__(self, reason: str, *, scope: str = 'business',
                 next_action: str = 'sportrun proxy setup'):
        self.reason = str(reason or 'proxy_binding_unavailable')
        self.scope = scope
        self.status = 'needs_proxy_binding'
        self.next_action = next_action
        super().__init__('本机代理门禁未通过: %s' % reason)


def _now() -> float:
    return float(time.time())


def _monotonic() -> float:
    return float(time.monotonic())


def validate_port(value) -> int:
    """Accept only a decimal TCP port; reject URLs, hosts and bool values."""
    if isinstance(value, bool) or value is None:
        raise ValueError('端口必须是 1-65535 的数字')
    text = str(value).strip()
    if not _PORT_RE.fullmatch(text):
        raise ValueError('端口必须是 1-65535 的数字')
    port = int(text)
    if not 1 <= port <= 65535:
        raise ValueError('端口必须是 1-65535 的数字')
    return port


def request_proxies(port: int) -> dict[str, str]:
    port = validate_port(port)
    url = 'http://%s:%d' % (HOST, port)
    return {'http': url, 'https': url}


def _port_open(port: int, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((HOST, validate_port(port)), timeout=timeout):
            return True
    except Exception:
        return False


def _new_session(port: int | None) -> requests.Session:
    session = requests.Session()
    session.trust_env = False
    session.proxies.clear()
    if port is not None:
        session.proxies.update(request_proxies(port))
    return session


def _echo_providers() -> tuple[dict, ...]:
    """Load ordered IP-echo providers from config, falling back to built-ins.

    Config shape (config/sportrun.example.json / sportrun.json):
        "proxy_check": {
            "providers": [
                {"id": "ipify", "url": "https://api.ipify.org?format=json", "ip_path": ["ip"]},
                {"id": "ifconfig", "url": "https://ifconfig.me/all.json", "ip_path": ["ip_addr"]}
            ]
        }
    No proxy_check section means built-in defaults. A present section/list with
    zero valid providers fails closed instead of silently using public defaults.
    A provider with no ip_path returns a plain-text IP body (e.g. https://icanhazip.com).
    Only HTTPS is accepted; credentials in URL are rejected.
    """
    try:
        from . import config as config_mod
        data = config_mod.load_strict() or {}
    except Exception as exc:
        raise RuntimeError('出口检查配置读取失败') from exc
    section = data.get('proxy_check') if isinstance(data, dict) else None
    if section is None:
        raw = list(DEFAULT_ECHO_PROVIDERS)
    else:
        if not isinstance(section, dict):
            raise RuntimeError('proxy_check 配置必须是对象')
        providers = section.get('providers')
        if not isinstance(providers, list) or not providers:
            raise RuntimeError('proxy_check.providers 必须是非空数组')
        raw = providers
    if not isinstance(raw, list):
        raise RuntimeError('proxy_check.providers 必须是数组')
    out = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        pid = str(item.get('id') or '').strip()
        url = str(item.get('url') or '').strip()
        if not pid or not url or pid in seen:
            continue
        try:
            parsed = requests.utils.urlparse(url)
        except Exception:
            continue
        if parsed.scheme.lower() != 'https' or not parsed.hostname or parsed.username or parsed.password:
            continue
        path = item.get('ip_path')
        if path is None:
            path = []
        if isinstance(path, str):
            path = [path]
        if not isinstance(path, list) or any(not isinstance(x, (str, int)) or isinstance(x, bool) for x in path):
            continue
        seen.add(pid)
        out.append({'id': pid, 'url': url, 'ip_path': [str(x) for x in path]})
    if not out:
        raise RuntimeError('proxy_check.providers 没有有效端点（仅接受 HTTPS URL 与字符串/整数 ip_path）')
    return tuple(out)

def _ip_hash(port: int | None, provider: dict | None = None) -> str:
    provider = provider or _echo_providers()[0]
    session = _new_session(port)
    try:
        response = session.get(provider['url'], timeout=PROBE_TIMEOUT, allow_redirects=False)
        if response.status_code != 200:
            raise RuntimeError('出口检查 HTTP %s' % response.status_code)
        if len(response.content or b'') > 16384:
            raise RuntimeError('出口检查响应过大')
        raw_ip = ''
        path = provider.get('ip_path') or []
        if path:
            try:
                payload = response.json()
            except Exception as exc:
                raise RuntimeError('出口检查返回非 JSON') from exc
            cur = payload
            for key in path:
                if not isinstance(cur, dict) or key not in cur:
                    cur = None
                    break
                cur = cur[key]
            raw_ip = str(cur or '').strip()
        else:
            text = str(response.text or '').strip()
            lines = text.splitlines()
            raw_ip = lines[0].strip() if lines else ''
        try:
            ip = str(ipaddress.ip_address(raw_ip))
        except ValueError as exc:
            raise RuntimeError('出口检查返回空 IP 或非法 IP') from exc
        return hashlib.sha256(ip.encode('utf-8')).hexdigest()[:16]
    finally:
        session.close()


def probe_network(port: int) -> dict[str, str]:
    """Prove that loopback HTTP proxy works and changes the visible exit.

    Tries each configured echo provider with BOTH direct and loopback paths.
    A provider only counts if both paths succeed and their IP hashes differ;
    this avoids failing merely because one public echo service is blocked in
    a particular network, without ever falling back to a direct SportRun path.
    """
    port = validate_port(port)
    if not _port_open(port):
        raise RuntimeError('本机代理端口未监听: %s:%d' % (HOST, port))
    errors = []
    for provider in _echo_providers():
        pid = provider['id']
        try:
            proxy_hash = _ip_hash(port, provider)
        except Exception as exc:
            errors.append('%s(代理): %s' % (pid, _safe_exception(exc)))
            continue
        try:
            direct_hash = _ip_hash(None, provider)
        except Exception as exc:
            errors.append('%s(普通): %s' % (pid, _safe_exception(exc)))
            continue
        if proxy_hash == direct_hash:
            # Same exit is terminal: never look for a friendlier provider to pass.
            raise RuntimeError('经端口的出口与普通路径相同，无法证明代理生效')
        return {'direct_egress_hash': direct_hash, 'proxy_egress_hash': proxy_hash,
                'echo_provider': pid}
    raise RuntimeError('所有出口检查端点均失败: %s' % '; '.join(errors[:6]))


def _safe_exception(exc: Exception) -> str:
    """Return a short stable error without URLs, credentials or response bodies."""
    if isinstance(exc, requests.exceptions.ProxyError):
        return '代理协议不支持或连接失败'
    if isinstance(exc, requests.exceptions.SSLError):
        return 'TLS 握手失败'
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return '连接超时'
    if isinstance(exc, requests.exceptions.ReadTimeout):
        return '读取超时'
    if isinstance(exc, requests.exceptions.ConnectionError):
        return '连接失败'
    return str(exc).splitlines()[0][:160] if str(exc) else type(exc).__name__


def _service_probe(port: int) -> dict[str, str | bool]:
    """Call only read-only getHome for an already verified account profile."""
    from . import config as config_mod
    from . import db
    from . import device as device_mod
    from . import device_resolver

    try:
        cfg = config_mod.load_strict()
    except Exception:
        return {'available': False, 'kind': 'no_profile'}
    openid = str(cfg.get('openid') or '')
    userid = str(cfg.get('userid') or '')
    if not openid or not userid or not db.MASTER_PATH.exists():
        return {'available': False, 'kind': 'no_profile'}
    try:
        account = db.get_account(openid)
    except Exception:
        raise
    if not account:
        return {'available': False, 'kind': 'no_profile'}
    if device_mod.is_device_setup_required(account):
        return {'available': False, 'kind': 'no_profile'}
    profile = device_mod.from_verified_profiles(account)
    if profile is None:
        return {'available': False, 'kind': 'no_profile'}
    candidate = SimpleNamespace(brand=profile.brand, model=profile.model)
    data = device_resolver.build_get_home_payload(cfg, account, candidate)
    session = _new_session(port)
    try:
        response = session.post(
            str(cfg.get('api') or '').rstrip('/') + '/f/api/getHome',
            data=data,
            headers={'User-Agent': profile.user_agent},
            timeout=PROBE_TIMEOUT,
            allow_redirects=False,
        )
    except Exception as exc:
        return {
            'available': True,
            'kind': 'transport_error',
            'retcode': '',
            'error': _safe_exception(exc),
        }
    finally:
        session.close()
    return _classify_service_response(response)


def _classify_service_response(response) -> dict[str, str | bool]:
    """Classify the sole service probe without exposing response bodies."""
    if response.status_code != 200:
        return {'available': True, 'kind': 'http_error', 'retcode': '',
                'error': '服务端返回 HTTP %s' % response.status_code}
    try:
        body = response.json()
    except Exception:
        return {'available': True, 'kind': 'bad_json', 'retcode': '', 'error': 'getHome 返回非 JSON'}
    if not isinstance(body, dict):
        return {'available': True, 'kind': 'bad_json', 'retcode': '', 'error': 'getHome 返回非对象 JSON'}
    retcode = str(body.get('retcode') or '')
    if retcode == '000000':
        return {'available': True, 'kind': 'verified', 'retcode': retcode}
    if retcode == '000017':
        return {'available': True, 'kind': 'device_rejected', 'retcode': retcode}
    return {'available': True, 'kind': 'server_rejected', 'retcode': retcode,
            'error': 'getHome retcode=%s' % (retcode or '(empty)')}


def _read_record() -> tuple[dict | None, str]:
    path = Path(BINDING_PATH)
    if not path.exists():
        return None, '尚未配置本机代理端口'
    try:
        raw = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return None, '代理绑定状态文件损坏'
    if not isinstance(raw, dict) or raw.get('version') != SCHEMA_VERSION:
        return None, '代理绑定状态版本无效'
    state = str(raw.get('state') or '')
    if state not in ('provisional', 'active', 'invalid'):
        return None, '代理绑定状态无效'
    try:
        port = validate_port(raw.get('port'))
    except ValueError:
        return None, '代理绑定端口无效'
    if state == 'invalid':
        return {'version': SCHEMA_VERSION, 'state': state, 'port': port,
                'reason': str(raw.get('reason') or 'verification_failed')}, '代理绑定未通过验证'
    try:
        verified_at = float(raw.get('verified_at'))
        expires_at = float(raw.get('expires_at'))
    except (TypeError, ValueError):
        return None, '代理绑定时间字段无效'
    if expires_at <= verified_at:
        return None, '代理绑定租约字段无效'
    if expires_at - verified_at > LEASE_SECONDS + 1:
        return None, '代理绑定租约超出允许期限'
    if verified_at > _now() + 60:
        return None, '代理绑定验证时间晚于当前时间'
    direct_hash = str(raw.get('direct_egress_hash') or '')
    proxy_hash = str(raw.get('proxy_egress_hash') or '')
    if not _HASH_RE.fullmatch(direct_hash) or not _HASH_RE.fullmatch(proxy_hash):
        return None, '代理绑定出口指纹无效'
    if direct_hash == proxy_hash:
        return None, '代理绑定没有证明出口变化'
    retcode = str(raw.get('service_retcode') or '')
    if state == 'active' and retcode != '000000':
        return None, '业务代理绑定缺少服务验证结果'
    if state == 'provisional' and retcode not in ('', '000017'):
        return None, '临时代理绑定包含无效服务结果'
    return {
        'version': SCHEMA_VERSION,
        'state': state,
        'port': port,
        'verified_at': verified_at,
        'expires_at': expires_at,
        'direct_egress_hash': direct_hash,
        'proxy_egress_hash': proxy_hash,
        'service_retcode': retcode,
    }, ''


def _fresh_record(*, now: float | None = None) -> tuple[dict | None, str]:
    record, error = _read_record()
    if record is None:
        return None, error
    if record.get('state') == 'invalid':
        return None, error or '代理绑定未通过验证'
    moment = _now() if now is None else float(now)
    if moment >= float(record['expires_at']):
        return None, '代理绑定已过期'
    return record, ''


def _write_record(record: dict) -> None:
    path = Path(BINDING_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix='.proxy-binding-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.write('\n')
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except Exception:
            pass
    _CACHE.clear()


def _invalidate(port: int, reason: str) -> None:
    _write_record({'version': SCHEMA_VERSION, 'state': 'invalid',
                   'port': validate_port(port), 'reason': str(reason or 'verification_failed')[:120]})


def _backing_record(port: int, network: dict, service: dict, *, now: float | None = None) -> dict:
    kind = str(service.get('kind') or '')
    state = 'active' if kind == 'verified' else 'provisional'
    retcode = str(service.get('retcode') or '')
    moment = _now() if now is None else float(now)
    return {
        'version': SCHEMA_VERSION,
        'state': state,
        'port': validate_port(port),
        'verified_at': moment,
        'expires_at': moment + LEASE_SECONDS,
        'direct_egress_hash': network['direct_egress_hash'],
        'proxy_egress_hash': network['proxy_egress_hash'],
        'service_retcode': retcode,
    }


def _service_failure(service: dict) -> bool:
    return str(service.get('kind') or '') not in ('verified', 'device_rejected', 'no_profile')


def _existing_active_still_valid() -> dict | None:
    record, _ = _fresh_record()
    if not record or record.get('state') != 'active':
        return None
    try:
        current = probe_network(int(record['port']))
    except Exception:
        return None
    if current['proxy_egress_hash'] != record['proxy_egress_hash']:
        return None
    return record


def _summary_from_record(record: dict | None, error: str = '') -> dict:
    moment = _now()
    if record is None:
        return {
            'available': False,
            'status': 'invalid' if error and '状态' in error else 'unbound',
            'reason': error or 'proxy_binding_unavailable',
            'next_action': 'sportrun proxy setup',
            'usable_for': [],
        }
    if record.get('state') == 'invalid':
        return {
            'available': False,
            'status': 'invalid',
            'port': record.get('port'),
            'reason': record.get('reason') or 'verification_failed',
            'next_action': 'sportrun proxy test',
            'usable_for': [],
        }
    expires_at = float(record.get('expires_at') or 0)
    remaining = max(0, int(expires_at - moment))
    state = record.get('state')
    expired = remaining <= 0
    usable = [] if expired else (['device', 'business'] if state == 'active' else ['device'])
    return {
        'available': bool(usable),
        'status': 'expired' if expired else state,
        'port': record.get('port'),
        'lease_remaining_seconds': remaining,
        'service_retcode': record.get('service_retcode') or '',
        'proxy_egress_hash': record.get('proxy_egress_hash') or '',
        'direct_egress_hash': record.get('direct_egress_hash') or '',
        'usable_for': usable,
        'next_action': '' if usable else 'sportrun proxy test',
    }


def summary() -> dict:
    record, error = _read_record()
    if record is not None and record.get('state') != 'invalid':
        return _summary_from_record(record)
    return _summary_from_record(record, error)


def begin_command() -> None:
    """Clear process-local preflight evidence for a new CLI command."""
    _CACHE.clear()


def _state_key(scope: str, record: dict) -> str:
    return '%s:%s:%s:%s' % (
        scope, record.get('port'), record.get('state'),
        int(float(record.get('verified_at') or 0) * 1000),
    )


def require_scope(scope: str = 'business') -> dict:
    """Authorize device probes or business traffic against the active lease."""
    if scope not in ('device', 'business'):
        raise ValueError('unknown proxy scope: %s' % scope)
    record, error = _fresh_record()
    if record is None:
        raise ProxyGateError(error, scope=scope)
    state = record['state']
    if scope == 'business' and state != 'active':
        raise ProxyGateError(
            '端口已通过网络检查，但尚未由设备解析的 getHome 000000 确认服务',
            scope=scope,
            next_action='sportrun device resolve --account <别名>',
        )
    if scope == 'device' and state not in ('provisional', 'active'):
        raise ProxyGateError('代理绑定不允许设备验证', scope=scope)
    key = _state_key(scope, record)
    cached = _CACHE.get(key)
    if cached is not None and _monotonic() - cached[0] <= PREFLIGHT_GRACE_SECONDS:
        fresh, fresh_error = _fresh_record()
        if fresh is None:
            raise ProxyGateError(fresh_error, scope=scope)
        if fresh == cached[1]:
            return fresh
    try:
        current = probe_network(int(record['port']))
    except Exception as exc:
        raise ProxyGateError(_safe_exception(exc), scope=scope) from exc
    if current['proxy_egress_hash'] != record['proxy_egress_hash']:
        raise ProxyGateError('代理出口已变化，必须重新测试', scope=scope)
    current['direct_egress_hash'] = record['direct_egress_hash']
    _CACHE[key] = (_monotonic(), record)
    return record


def setup_port(port, *, now: float | None = None) -> dict:
    """Verify a user-selected port and atomically activate/replace the binding."""
    port = validate_port(port)
    try:
        network = probe_network(port)
    except Exception as exc:
        old = _existing_active_still_valid()
        return {'ok': False, 'status': 'failed', 'port': port,
                'error': _safe_exception(exc), 'existing_binding_preserved': bool(old)}
    try:
        service = _service_probe(port)
    except Exception as exc:
        old = _existing_active_still_valid()
        return {
            'ok': False,
            'status': 'failed',
            'port': port,
            'error': '服务验证上下文无效: %s' % _safe_exception(exc),
            'existing_binding_preserved': bool(old),
        }
    if _service_failure(service):
        old = _existing_active_still_valid()
        return {
            'ok': False,
            'status': 'failed',
            'port': port,
            'service_retcode': str(service.get('retcode') or ''),
            'error': str(service.get('error') or '服务端验证失败'),
            'existing_binding_preserved': bool(old),
        }
    if service.get('kind') != 'verified':
        old = _existing_active_still_valid()
        if old is not None:
            result = _summary_from_record(old)
            result.update({
                'ok': False,
                'status': 'not_replaced',
                'candidate_port': port,
                'candidate_service_retcode': str(service.get('retcode') or ''),
                'existing_binding_preserved': True,
                'error': '新端口尚未完成 getHome 000000，继续保留原有效绑定',
                'next_action': '完成设备解析后重新运行 sportrun proxy setup',
            })
            return result
    # A new port that proves transport but not a business getHome stays device-only.
    record = _backing_record(port, network, service, now=now)
    _write_record(record)
    result = _summary_from_record(record)
    result.update({'ok': True, 'setup': True})
    if record['state'] == 'active':
        result['next_action'] = ''
    elif service.get('kind') == 'device_rejected':
        result['next_action'] = 'sportrun device resolve --account <别名>'
    else:
        result['next_action'] = '完成 WMPF 账号录入后运行 sportrun device resolve --account <别名>'
    return result


def test_current(*, now: float | None = None) -> dict:
    """Re-run all checks for the saved port; a failure invalidates that binding."""
    record, error = _read_record()
    port = record.get('port') if record is not None else None
    if port is None:
        return {'ok': False, 'status': 'failed', 'error': error or '尚未保存端口'}
    try:
        network = probe_network(port)
    except Exception as exc:
        text = _safe_exception(exc)
        _invalidate(port, 'network_check_failed')
        return {'ok': False, 'status': 'failed', 'port': port, 'error': text}
    try:
        service = _service_probe(port)
    except Exception as exc:
        _invalidate(port, 'service_context_invalid')
        return {'ok': False, 'status': 'failed', 'port': port,
                'error': '服务验证上下文无效: %s' % _safe_exception(exc)}
    if _service_failure(service):
        _invalidate(port, 'service_check_failed')
        return {'ok': False, 'status': 'failed', 'port': port,
                'service_retcode': str(service.get('retcode') or ''),
                'error': str(service.get('error') or '服务端验证失败')}
    record = _backing_record(port, network, service, now=now)
    _write_record(record)
    result = _summary_from_record(record)
    result.update({'ok': True})
    if record['state'] == 'active':
        result['next_action'] = ''
    else:
        result['next_action'] = 'sportrun device resolve --account <别名>'
    return result


def activate_after_device() -> dict:
    """Promote a device-only binding after the fixed resolver got 000000."""
    record = require_scope('device')
    if record.get('state') == 'active':
        return summary()
    moment = _now()
    record = dict(record)
    record.update({
        'state': 'active',
        'service_retcode': '000000',
        'verified_at': moment,
        'expires_at': moment + LEASE_SECONDS,
    })
    _write_record(record)
    return summary()


def request(method: str, url: str, *, scope: str = 'business', **kwargs):
    """Send exactly one request through the currently authorized loopback port."""
    if 'proxies' in kwargs:
        raise TypeError('proxy address is controlled by proxy_bridge')
    record = require_scope(scope)
    session = _new_session(int(record['port']))
    try:
        return session.request(method, url, **kwargs)
    finally:
        # Non-streaming responses remain usable after the adapter pool is closed.
        if not kwargs.get('stream'):
            session.close()


def ready(scope: str = 'business') -> bool:
    try:
        require_scope(scope)
        return True
    except ProxyGateError:
        return False
