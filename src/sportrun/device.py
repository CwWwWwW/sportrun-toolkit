#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设备配置的唯一运行时解析层。

优先级：
1. 账号 extra 中已验证且处于 active 的设备档案；
2. 账号 extra.device（legacy/导入值）；
3. 全局配置（仅兼容旧账号，不允许新账号绕过固定解析流程）。
"""
from dataclasses import dataclass
import json

from . import config as config_mod


class DeviceConfigError(ValueError):
    """设备配置缺失或自相矛盾。"""


class DeviceSetupRequiredError(DeviceConfigError):
    """账号尚未完成固定设备选项解析，业务请求必须被阻止。"""


@dataclass(frozen=True)
class DeviceProfile:
    brand: str
    model: str
    user_agent: str
    platform_family: str = ''
    catalog_entry_id: str = ''
    option_path: tuple = ()
    hardware_id: str = ''
    region: str = ''
    source: str = ''
    confidence: str = ''
    verification_retcode: str = ''
    verified_at: str = ''
    os_family: str = ''
    os_candidates: tuple = ()

    def as_dict(self):
        return {'brand': self.brand, 'model': self.model, 'user_agent': self.user_agent}

    def metadata(self):
        return {
            'platform_family': self.platform_family,
            'catalog_entry_id': self.catalog_entry_id,
            'option_path': list(self.option_path),
            'hardware_id': self.hardware_id,
            'region': self.region,
            'source': self.source,
            'confidence': self.confidence,
            'verification_retcode': self.verification_retcode,
            'verified_at': self.verified_at,
            'os_family': self.os_family,
            'os_candidates': list(self.os_candidates),
        }


def _text(value):
    return str(value or '').strip()


def profile_issues(profile):
    """返回设备档案自洽性问题；空列表表示本地可接受。"""
    issues = []
    brand = _text(getattr(profile, 'brand', ''))
    model = _text(getattr(profile, 'model', ''))
    ua = _text(getattr(profile, 'user_agent', ''))
    platform = _text(getattr(profile, 'platform_family', ''))
    if not brand:
        issues.append('brand 为空')
    if not model:
        issues.append('model 为空')
    if not ua:
        issues.append('UA 为空')
    if not issues:
        lowered = ua.lower()
        if 'miniprogramenv/windows' in lowered:
            issues.append('UA 含 MiniProgramEnv/Windows（服务端会判 000016 环境异常）')
        elif platform == 'ohos' or 'arkweb' in lowered or 'openharmony' in lowered or ('harmonyos' in lowered and 'android' not in lowered):
            if brand.lower() in ('apple', 'iphone'):
                issues.append('HarmonyOS/ArkWeb 环境不能使用 Apple/iPhone brand')
            if 'arkweb' not in lowered and 'openharmony' not in lowered and 'harmonyos' not in lowered:
                issues.append('HarmonyOS UA 缺少 ArkWeb/OpenHarmonyOS 标记')
        elif 'iphone' in lowered or 'ipad' in lowered:
            if brand.lower() not in ('apple', 'iphone'):
                issues.append('UA 是 iOS，但 brand=%r 不是 Apple/iPhone' % brand)
        elif 'android' in lowered:
            if brand.lower() in ('apple', 'iphone'):
                issues.append('brand=%s 但 UA 是 Android' % brand)
            if 'miniprogramenv/android' not in lowered:
                issues.append('UA 缺少 MiniProgramEnv/android')
            if model not in ua:
                issues.append('UA 与 model 不一致：UA 中未出现 %s' % model)
        else:
            issues.append('UA 既不是 Android、HarmonyOS 也不是 iPhone/iPad 微信环境')
    return issues


def build_profile(brand, model, user_agent, **metadata):
    profile = DeviceProfile(
        _text(brand), _text(model), _text(user_agent),
        platform_family=_text(metadata.get('platform_family')),
        catalog_entry_id=_text(metadata.get('catalog_entry_id')),
        option_path=tuple(metadata.get('option_path') or ()),
        hardware_id=_text(metadata.get('hardware_id')),
        region=_text(metadata.get('region')),
        source=_text(metadata.get('source')),
        confidence=_text(metadata.get('confidence')),
        verification_retcode=_text(metadata.get('verification_retcode') or metadata.get('verified_retcode')),
        verified_at=_text(metadata.get('verified_at')),
        os_family=_text(metadata.get('os_family')),
        os_candidates=tuple(metadata.get('os_candidates') or ()),
    )
    issues = profile_issues(profile)
    if issues:
        raise DeviceConfigError('设备配置无效: ' + '; '.join(issues))
    return profile


def from_config(cfg):
    cfg = cfg or {}
    missing = [k for k in ('brand', 'model', 'ua') if not _text(cfg.get(k))]
    if missing:
        raise DeviceConfigError('缺少设备配置字段: %s' % ', '.join(missing))
    return build_profile(cfg.get('brand'), cfg.get('model'), cfg.get('ua'))


def _account_extra_dict(account):
    if not account:
        return {}
    extra = account.get('extra') if isinstance(account, dict) else None
    if isinstance(extra, dict):
        return extra
    if not extra:
        return {}
    if not isinstance(extra, str):
        raise DeviceConfigError('accounts.extra 结构非法')
    try:
        value = json.loads(extra)
    except Exception as e:
        raise DeviceConfigError('accounts.extra 不是合法 JSON: %s' % e)
    if not isinstance(value, dict):
        raise DeviceConfigError('accounts.extra 必须是 JSON 对象')
    return value


def account_extra(account):
    return _account_extra_dict(account)


def is_device_setup_required(account):
    # Fail closed: malformed account state must never look like permission to
    # run business commands or to bypass the fixed resolver flow.
    return bool(_account_extra_dict(account).get('device_setup_required'))


def _profile_from_record(record):
    if not isinstance(record, dict):
        return None
    ua = record.get('ua') or record.get('user_agent')
    if not _text(record.get('brand')) or not _text(record.get('model')) or not _text(ua):
        return None
    return build_profile(
        record.get('brand'), record.get('model'), ua,
        platform_family=record.get('platform_family'),
        catalog_entry_id=record.get('catalog_entry_id'),
        option_path=record.get('option_path') or (),
        hardware_id=record.get('hardware_id'),
        region=record.get('region') or record.get('region_label'),
        source=record.get('source'),
        confidence=record.get('confidence'),
        verification_retcode=record.get('verified_retcode') or record.get('verification_retcode'),
        verified_at=record.get('verified_at'),
        os_family=record.get('os_family'),
        os_candidates=record.get('os_candidates') or (),
    )


def from_verified_profiles(account):
    """返回账号 extra.device_profiles 中 active 的已验证档案。"""
    extra = _account_extra_dict(account)
    rows = extra.get('device_profiles')
    if not isinstance(rows, list):
        return None
    active_id = _text(extra.get('active_device_profile_id'))
    verified = [r for r in rows if isinstance(r, dict) and str(r.get('status') or '') == 'verified']
    if active_id:
        for record in verified:
            if record.get('profile_id') == active_id:
                return _profile_from_record(record)
        raise DeviceConfigError('active_device_profile_id 指向不存在或未验证的档案: %s' % active_id)
    active = [record for record in verified if record.get('active')]
    if len(active) > 1:
        raise DeviceConfigError('账号存在多个 active 已验证设备档案，无法安全选择')
    if active:
        return _profile_from_record(active[0])
    if len(verified) == 1:
        return _profile_from_record(verified[0])
    if len(verified) > 1:
        raise DeviceConfigError('账号存在多个已验证设备档案但缺少 active_device_profile_id')
    return None


def from_account_extra(account):
    """兼容旧 accounts.extra.device；未设置返回 None，设置但不完整/非法抛错。"""
    extra = _account_extra_dict(account)
    raw = extra.get('device')
    if raw is None or raw == {} or raw == '':
        return None
    if not isinstance(raw, dict):
        raise DeviceConfigError('账号设备配置必须是 JSON 对象')
    missing = [k for k in ('brand', 'model') if not _text(raw.get(k))]
    ua = raw.get('ua') or raw.get('user_agent')
    if not _text(ua):
        missing.append('ua/user_agent')
    if missing:
        raise DeviceConfigError('账号设备配置不完整: %s' % ', '.join(missing))
    return build_profile(raw.get('brand'), raw.get('model'), ua)


def resolve_profile(cfg, account=None):
    """有效设备档案：已验证账号档案 > legacy 覆盖 > 全局配置。"""
    if account is not None and is_device_setup_required(account):
        raise DeviceSetupRequiredError(
            '账号尚未完成设备选项解析；请先运行 sportrun device resolve --account <账号别名>'
        )
    verified = from_verified_profiles(account)
    if verified is not None:
        return verified
    override = from_account_extra(account)
    if override is not None:
        return override
    return from_config(cfg)


def load_effective_config(path=None):
    return config_mod.load_strict(path)


def load_profile(path=None, openid=None):
    """加载配置并解析有效设备；openid 命中 canonical 账号时应用账号档案。"""
    cfg = load_effective_config(path)
    account = None
    if openid:
        from . import db
        if db.MASTER_PATH.exists():
            # Do not swallow DB/JSON failures here: doing so would fall back to
            # a global device profile and let an unresolved account bypass its
            # setup_required gate.
            account = db.get_account(openid)
    return resolve_profile(cfg, account), cfg
