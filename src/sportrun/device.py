#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设备配置的唯一运行时解析层。

设计：
- 全局配置（config/sportrun.example.json + config/sportrun.json）是默认设备档案。
- accounts.extra 里可选的 device 字段是账号级覆盖；没有该字段时使用全局档案。
- 账号级字段一旦出现就必须完整、并通过校验，不能与全局值静默拼接。
- 合并 example 文档默认值后仍缺失/非法时抛 DeviceConfigError，绝不自动替换成某个
  未声明的硬编码机型；example 默认值本身是显式、可测试的默认来源。
"""
from dataclasses import dataclass
import json

from . import config as config_mod


class DeviceConfigError(ValueError):
    """设备配置缺失或自相矛盾。"""


@dataclass(frozen=True)
class DeviceProfile:
    brand: str
    model: str
    user_agent: str

    def as_dict(self):
        return {'brand': self.brand, 'model': self.model, 'user_agent': self.user_agent}


def _text(value):
    return str(value or '').strip()


def profile_issues(profile):
    """返回设备档案自洽性问题；空列表表示本地可接受。

    Android 档案要求 UA 为 MiniProgramEnv/android 且包含 model；
    iOS 真实微信 UA 可能没有 MiniProgramEnv/iOS，也可能不包含营销名，
    因此 iOS 只要求 UA 确实是 iPhone/iPad 且 brand 为 Apple 或 iPhone
    （真实官方抓包的 brand 是 iPhone，model 形如 iPhone Air<iPhone18,4>）。
    """
    issues = []
    brand = _text(getattr(profile, 'brand', ''))
    model = _text(getattr(profile, 'model', ''))
    ua = _text(getattr(profile, 'user_agent', ''))
    if not brand:
        issues.append('brand 为空')
    if not model:
        issues.append('model 为空')
    if not ua:
        issues.append('UA 为空')
    if not issues:
        lowered = ua.lower()
        is_ios = ('iphone' in lowered) or ('ipad' in lowered)
        is_android = 'android' in lowered
        if 'MiniProgramEnv/Windows' in ua:
            issues.append('UA 含 MiniProgramEnv/Windows（服务端会判 000016 环境异常）')
        elif is_ios:
            if brand.lower() not in ('apple', 'iphone'):
                issues.append('UA 是 iOS，但 brand=%r 不是 Apple/iPhone' % brand)
        elif is_android:
            if brand.lower() in ('apple', 'iphone'):
                issues.append('brand=%s 但 UA 是 Android' % brand)
            if 'MiniProgramEnv/android' not in ua:
                issues.append('UA 缺少 MiniProgramEnv/android')
            if model not in ua:
                issues.append('UA 与 model 不一致：UA 中未出现 %s' % model)
        else:
            issues.append('UA 既不是 Android 也不是 iPhone/iPad 微信环境')
    return issues


def build_profile(brand, model, user_agent):
    profile = DeviceProfile(_text(brand), _text(model), _text(user_agent))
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


def from_account_extra(account):
    """账号级设备覆盖；未设置返回 None，设置但不完整/非法抛错。"""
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
    """有效设备档案：账号级覆盖优先；否则全局配置；两者都不自动混合。"""
    override = from_account_extra(account)
    if override is not None:
        return override
    return from_config(cfg)


def load_effective_config(path=None):
    return config_mod.load_strict(path)


def load_profile(path=None, openid=None):
    """加载配置并解析有效设备；openid 命中 canonical 账号时可应用账号覆盖。"""
    cfg = load_effective_config(path)
    account = None
    if openid:
        try:
            from . import db
            if db.MASTER_PATH.exists():
                account = db.get_account(openid)
        except Exception:
            account = None
    return resolve_profile(cfg, account), cfg
