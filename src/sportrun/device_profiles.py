#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Account-scoped verified device profile storage.

Profiles live in accounts.extra JSON so the existing canonical accounts table
remains backward compatible. accounts.extra.device is kept as the active
profile projection used by the request layer.
"""
from __future__ import annotations

import hashlib
from datetime import datetime


def _now():
    return datetime.now().isoformat(timespec='seconds')


def _profile_id(brand: str, model: str) -> str:
    digest = hashlib.sha256((str(brand) + '\0' + str(model)).encode('utf-8')).hexdigest()[:12]
    return 'dev-' + digest


def _db():
    from . import db
    return db


def _load_extra(openid: str) -> dict:
    row = _db().get_account(openid)
    if not row:
        raise ValueError('账号不存在: %s' % openid)
    raw = row.get('extra')
    if isinstance(raw, dict):
        return dict(raw)
    if not raw:
        return {}
    try:
        import json
        value = json.loads(raw)
    except Exception as exc:
        raise ValueError('accounts.extra 不是合法 JSON，拒绝覆盖设备状态: %s' % exc)
    if not isinstance(value, dict):
        raise ValueError('accounts.extra 必须是 JSON 对象，拒绝覆盖设备状态')
    return value


def _save_extra(openid: str, extra: dict) -> dict:
    _db().set_account(openid, {'extra': extra})
    return extra


def get_state(openid: str) -> dict:
    extra = _load_extra(openid)
    profiles = extra.get('device_profiles') or []
    rejected = extra.get('device_rejected') or []
    if not isinstance(profiles, list) or not all(isinstance(row, dict) for row in profiles):
        raise ValueError('accounts.extra.device_profiles 必须是对象数组')
    if not isinstance(rejected, list) or not all(isinstance(row, dict) for row in rejected):
        raise ValueError('accounts.extra.device_rejected 必须是对象数组')
    profiles = list(profiles)
    rejected = list(rejected)
    return {
        'openid': openid,
        'device_setup_required': bool(extra.get('device_setup_required')),
        'device_setup_reason': str(extra.get('device_setup_reason') or ''),
        'active_device_profile_id': str(extra.get('active_device_profile_id') or ''),
        'profiles': profiles,
        'rejected': rejected,
        'legacy_device': extra.get('device') if isinstance(extra.get('device'), dict) else None,
    }


def mark_setup_required(openid: str, required: bool = True, reason: str = '') -> dict:
    def mutate(extra):
        if required:
            extra['device_setup_required'] = True
            extra['device_setup_reason'] = str(reason or '')
            extra['device_setup_marked_at'] = _now()
        else:
            extra.pop('device_setup_required', None)
            extra.pop('device_setup_reason', None)
            extra.pop('device_setup_marked_at', None)
        return extra

    _db().update_account_extra(openid, mutate)
    return get_state(openid)


def count_verified(openid: str) -> int:
    return sum(1 for p in get_state(openid)['profiles'] if isinstance(p, dict) and p.get('status') == 'verified')


def has_verified_profile(openid: str) -> bool:
    return count_verified(openid) > 0


def ensure_setup_required(openid: str, reason: str = 'wmpf-account-ingest') -> bool:
    """Mark the account in the same atomic extra mutation after checking profiles."""
    result = {'required': False}

    def mutate(extra):
        rows = extra.get('device_profiles') or []
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError('accounts.extra.device_profiles 必须是对象数组')
        if any(str(row.get('status') or '') == 'verified' for row in rows):
            return extra
        extra['device_setup_required'] = True
        extra['device_setup_reason'] = str(reason or '')
        extra['device_setup_marked_at'] = _now()
        result['required'] = True
        return extra

    _db().update_account_extra(openid, mutate)
    return result['required']


def record_rejected(openid: str, candidate, retcode: str, retmsg: str = '') -> dict:
    record = {
        'profile_id': _profile_id(candidate.brand, candidate.model),
        'brand': candidate.brand,
        'model': candidate.model,
        'catalog_entry_id': getattr(candidate, 'catalog_entry_id', ''),
        'option_path': list(getattr(candidate, 'option_path', ()) or ()),
        'status': 'rejected',
        'retcode': str(retcode or ''),
        'retmsg': str(retmsg or '')[:300],
        'tested_at': _now(),
    }

    def mutate(extra):
        rows_raw = extra.get('device_rejected') or []
        if not isinstance(rows_raw, list) or not all(isinstance(row, dict) for row in rows_raw):
            raise ValueError('accounts.extra.device_rejected 必须是对象数组')
        rows = list(rows_raw)
        rows.append(record)
        extra['device_rejected'] = rows[-50:]
        return extra

    _db().update_account_extra(openid, mutate)
    return record


def save_verified_profile(openid: str, candidate, retcode: str = '000000') -> dict:
    pid = _profile_id(candidate.brand, candidate.model)
    now = _now()
    record = {
        'profile_id': pid,
        'brand': str(candidate.brand),
        'model': str(candidate.model),
        'ua': str(candidate.user_agent),
        'platform_family': str(getattr(candidate, 'platform_family', '') or ''),
        'catalog_entry_id': str(getattr(candidate, 'catalog_entry_id', '') or ''),
        'option_path': list(getattr(candidate, 'option_path', ()) or ()),
        'hardware_id': str(getattr(candidate, 'hardware_id', '') or ''),
        'region': str(getattr(candidate, 'region', '') or ''),
        'source': str(getattr(candidate, 'source', '') or ''),
        'confidence': str(getattr(candidate, 'confidence', '') or ''),
        'diagnostic_system': str(getattr(candidate, 'diagnostic_system', '') or ''),
        'os_family': str(getattr(candidate, 'os_family', '') or ''),
        'os_candidates': list(getattr(candidate, 'os_candidates', ()) or ()),
        'status': 'verified',
        'active': True,
        'verified_retcode': str(retcode or '000000'),
        'verified_at': now,
        'last_used_at': now,
    }

    def mutate(extra):
        rows_raw = extra.get('device_profiles') or []
        if not isinstance(rows_raw, list) or not all(isinstance(row, dict) for row in rows_raw):
            raise ValueError('accounts.extra.device_profiles 必须是对象数组')
        rows = list(rows_raw)
        for row in rows:
            if isinstance(row, dict):
                row['active'] = False
        replaced = False
        for idx, row in enumerate(rows):
            if isinstance(row, dict) and row.get('profile_id') == pid:
                record['verified_at'] = row.get('verified_at') or now
                rows[idx] = record
                replaced = True
                break
        if not replaced:
            rows.append(record)
        extra['device_profiles'] = rows
        extra['active_device_profile_id'] = pid
        extra['device'] = {'brand': record['brand'], 'model': record['model'], 'ua': record['ua']}
        extra['device_meta'] = {k: record[k] for k in (
            'profile_id', 'platform_family', 'catalog_entry_id', 'option_path', 'hardware_id',
            'region', 'source', 'confidence', 'diagnostic_system', 'os_family', 'os_candidates',
            'verified_retcode', 'verified_at')
        }
        extra.pop('device_setup_required', None)
        extra.pop('device_setup_reason', None)
        extra.pop('device_setup_marked_at', None)
        return extra

    _db().update_account_extra(openid, mutate)
    return record


def activate_profile(openid: str, profile_id: str) -> dict:
    selected = {}

    def mutate(extra):
        rows_raw = extra.get('device_profiles') or []
        if not isinstance(rows_raw, list) or not all(isinstance(row, dict) for row in rows_raw):
            raise ValueError('accounts.extra.device_profiles 必须是对象数组')
        rows = list(rows_raw)
        target = None
        for row in rows:
            if isinstance(row, dict) and row.get('profile_id') == profile_id:
                if row.get('status') != 'verified':
                    raise ValueError('只能激活已验证的设备档案')
                target = row
            if isinstance(row, dict):
                row['active'] = row is target if target is not None else False
        if target is None:
            raise ValueError('设备档案不存在: %s' % profile_id)
        selected['target'] = target
        extra['active_device_profile_id'] = profile_id
        extra['device'] = {'brand': target['brand'], 'model': target['model'], 'ua': target['ua']}
        extra['device_meta'] = {k: target.get(k) for k in (
            'profile_id', 'platform_family', 'catalog_entry_id', 'option_path', 'hardware_id',
            'region', 'source', 'confidence', 'diagnostic_system', 'os_family', 'os_candidates',
            'verified_retcode', 'verified_at')
        }
        extra.pop('device_setup_required', None)
        extra.pop('device_setup_reason', None)
        extra.pop('device_setup_marked_at', None)
        return extra

    _db().update_account_extra(openid, mutate)
    return selected['target']
