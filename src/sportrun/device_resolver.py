#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only getHome verification for catalog-derived device candidates."""
from __future__ import annotations

import json
import time

from . import api as api_mod
from . import device_profiles


MAX_CANDIDATES = 4
DEFAULT_INTERVAL_SECONDS = 1.2


def build_get_home_payload(cfg: dict, account: dict, candidate) -> dict:
    """Build the exact getHome form: sign(userid,openid,brand), then add model."""
    openid = str(account.get('openid') or cfg.get('openid') or '')
    userid = str(account.get('userid') or cfg.get('userid') or '')
    if not openid or not userid:
        raise ValueError('账号缺少 openid/userid，无法验证设备')
    data_key = str(cfg.get('datakey') or '')
    if not data_key:
        raise ValueError('配置缺少 datakey')
    base = {'userid': userid, 'openid': openid, 'brand': str(candidate.brand)}
    data = dict(base)
    data['sign'] = api_mod.md5(api_mod.sort_key(base, data_key))
    data['model'] = str(candidate.model)
    return data


def _proxy_dict(cfg: dict):
    raw = cfg.get('proxies')
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return None
    if not isinstance(raw, dict):
        return None
    values = {str(k): str(v) for k, v in raw.items() if v}
    return values or None


def default_transport(cfg: dict, data: dict, candidate, timeout: int = 30) -> dict:
    """Perform one read-only HTTP POST. No bearer token or credential is logged."""
    import requests

    base = str(cfg.get('api') or 'https://go.sportoa.com').rstrip('/')
    kwargs = {
        'headers': {
            'Content-Type': 'application/x-www-form-urlencoded',
            'User-Agent': str(candidate.user_agent),
        },
        'data': data,
        'timeout': timeout,
    }
    proxies = _proxy_dict(cfg)
    if proxies:
        kwargs['proxies'] = proxies
    try:
        response = requests.request('POST', base + '/f/api/getHome', **kwargs)
    except Exception as exc:
        return {'ok': False, 'network_error': type(exc).__name__ + ': ' + str(exc)[:200]}
    try:
        body = response.json()
        parse_ok = isinstance(body, dict)
    except Exception:
        body = None
        parse_ok = False
    return {'ok': True, 'http_status': response.status_code, 'parse_ok': parse_ok, 'body': body}


def classify_response(response: dict) -> tuple[str, str, str]:
    """Return (disposition, retcode, retmsg)."""
    if not response or not response.get('ok'):
        return 'network_error', '', str((response or {}).get('network_error') or '网络请求失败')
    status = int(response.get('http_status') or 0)
    if status < 200 or status >= 300:
        return 'response_error', '', 'HTTP %s（立即停止，不重试）' % status
    if not response.get('parse_ok') or not isinstance(response.get('body'), dict):
        return 'response_error', '', '响应不是 JSON 对象（立即停止，不重试）'
    body = response['body']
    retcode = str(body.get('retcode') if body.get('retcode') is not None else body.get('code') or '')
    retmsg = str(body.get('retmsg') or '')
    if retcode == '000000':
        return 'verified', retcode, retmsg
    if retcode == '000017':
        return 'rejected', retcode, retmsg
    if retcode == '000016':
        return 'environment_rejected', retcode, retmsg
    return 'server_error', retcode, retmsg or '服务端返回非成功业务码'


def _probe_candidate(cfg: dict, account: dict, candidate, transport, timeout: int = 30, sleep_fn=time.sleep) -> dict:
    data = build_get_home_payload(cfg, account, candidate)
    last = None
    for attempt in range(2):
        last = transport(cfg, data, candidate)
        disposition, retcode, retmsg = classify_response(last)
        # Only a transport/network exception is retryable. An HTTP 5xx or a
        # non-JSON body is an unambiguous server response and must stop at once.
        if disposition != 'network_error' or attempt == 1:
            return {'disposition': disposition, 'retcode': retcode, 'retmsg': retmsg, 'http_status': (last or {}).get('http_status')}
        sleep_fn(2.0)
    return {'disposition': 'network_error', 'retcode': '', 'retmsg': '网络请求失败', 'http_status': None}


def verify_candidates(cfg: dict, account: dict, candidates: list, *, transport=None,
                      max_candidates: int = MAX_CANDIDATES,
                      interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
                      sleep_fn=time.sleep, persist: bool = True, warning_fn=None) -> dict:
    """Validate catalog candidates sequentially and save only a 000000 result."""
    unique, seen = [], set()
    for candidate in candidates:
        key = (str(candidate.brand), str(candidate.model))
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    if not unique:
        return {'status': 'needs_more_information', 'tested_candidates': [],
                'next_action': '从设备目录继续选择完整机型与地区版本'}
    if len(unique) > int(max_candidates):
        return {'status': 'needs_more_information', 'tested_candidates': [],
                'next_action': '目录候选超过 %d 个，请继续选择地区或版本' % int(max_candidates)}
    if any(getattr(c, 'diagnostic_only', False) for c in unique):
        return {'status': 'diagnostic_only', 'tested_candidates': [],
                'next_action': 'PC WMPF / DevTools 仅用于诊断，不能写入账号有效设备档案'}
    openid = str(account.get('openid') or '')
    if persist and not openid:
        raise ValueError('账号缺少 openid，无法保存设备档案')
    slot_warning = False
    if persist:
        state = device_profiles.get_state(openid)
        verified = [p for p in state['profiles'] if p.get('status') == 'verified']
        verified_pairs = {(str(p.get('brand')), str(p.get('model'))) for p in verified}
        has_new_pair = any((str(c.brand), str(c.model)) not in verified_pairs for c in unique)
        slot_warning = len(verified) >= 2 and has_new_pair
        if slot_warning and warning_fn is not None:
            warning_fn('[警告] 本地已有两个已验证设备；第三个不同设备可能因服务端槽位已满返回 000017。')
    transport = transport or default_transport
    tested = []
    for idx, candidate in enumerate(unique):
        result = _probe_candidate(cfg, account, candidate, transport, sleep_fn=sleep_fn)
        item = {
            'brand': candidate.brand,
            'model': candidate.model,
            'catalog_entry_id': getattr(candidate, 'catalog_entry_id', ''),
            'option_path': list(getattr(candidate, 'option_path', ()) or ()),
            'source': getattr(candidate, 'source', ''),
            'retcode': result['retcode'],
            'retmsg': result['retmsg'][:300],
            'http_status': result.get('http_status'),
            'disposition': result['disposition'],
        }
        tested.append(item)
        disposition = result['disposition']
        if disposition == 'verified':
            record = None
            if persist:
                record = device_profiles.save_verified_profile(openid, candidate, result['retcode'])
            return {
                'status': 'verified',
                'tested_candidates': tested,
                'profile': record,
                'third_device_warning': slot_warning,
                'next_action': '设备已验证，可继续使用账号业务命令',
            }
        if disposition == 'environment_rejected':
            return {'status': 'environment_rejected', 'tested_candidates': tested,
                    'retcode': result['retcode'], 'retmsg': result['retmsg'],
                    'third_device_warning': slot_warning,
                    'next_action': '环境异常（000016）；检查 UA/出口环境，不继续切换设备型号'}
        if disposition == 'network_error':
            return {'status': 'transport_error', 'tested_candidates': tested,
                    'retcode': result['retcode'], 'retmsg': result['retmsg'],
                    'third_device_warning': slot_warning,
                    'next_action': '检查网络、代理和服务端响应后重试'}
        if disposition == 'response_error':
            return {'status': 'response_error', 'tested_candidates': tested,
                    'retcode': result['retcode'], 'retmsg': result['retmsg'],
                    'third_device_warning': slot_warning,
                    'next_action': '服务端 HTTP 5xx 或非 JSON 响应；立即停止，修复服务端/代理响应后重试'}
        if disposition == 'server_error':
            return {'status': 'server_error', 'tested_candidates': tested,
                    'retcode': result['retcode'], 'retmsg': result['retmsg'],
                    'third_device_warning': slot_warning,
                    'next_action': '处理服务端业务错误后再重试'}
        if disposition == 'rejected' and persist:
            device_profiles.record_rejected(openid, candidate, result['retcode'], result['retmsg'])
        if idx < len(unique) - 1 and interval_seconds > 0:
            sleep_fn(float(interval_seconds))
    return {
        'status': 'no_match_or_slots_full',
        'tested_candidates': tested,
        'third_device_warning': slot_warning,
        'next_action': ('目录候选被 000017 拒绝；本地已有两个设备，服务端槽位可能已满。使用原绑定设备或联系管理员'
                        if slot_warning else '所有目录候选均被 000017 拒绝；使用原绑定设备，或联系管理员重置设备绑定'),
    }
