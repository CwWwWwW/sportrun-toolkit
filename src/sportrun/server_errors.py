#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一的服务端/传输错误分类（纯逻辑，不做网络请求）。"""
from dataclasses import dataclass, field


TRANSPORT_CODES = {'NET_ERR', 'PARSE_ERR', 'EXC'}
LOCAL_CODES = {'NO_CODE', 'IDENTITY_CHANGED'}


@dataclass(frozen=True)
class ServerError:
    code: str
    message: str
    kind: str           # transport | local | business
    category: str       # device_binding_rejected | environment_rejected | ...
    retryable: bool
    raw_response: dict = field(default_factory=dict)
    http_status: int | None = None


_BUSINESS_CATEGORIES = {
    '000017': ('device_binding_rejected', '服务端拒绝当前设备配置/设备授权（000017）'),
    '000016': ('environment_rejected', '服务端判定运行环境异常（000016）'),
    '000009': ('account_not_registered', '服务端提示账号未注册（000009）'),
    '000010': ('outside_time_window', '当前不在服务端允许的跑步时间窗（000010）'),
    '000012': ('residual_run', '存在未结束的跑步记录（000012）'),
    '000005': ('already_completed', '服务端提示该时段已完成（000005）'),
    '999999': ('generic_server_error', '服务端通用失败（999999）'),
}


def classify_server_error(response, http_status=None):
    """按实际响应外壳分类；无法识别为服务端 code 时返回 None。

    业务码同时兼容 retcode 与 code；传输/本地伪码不会与业务 000017 混淆。
    """
    if not isinstance(response, dict):
        return None
    raw_code = response.get('retcode')
    if raw_code is None:
        raw_code = response.get('code')
    if raw_code is None:
        return None
    code = str(raw_code)
    if code in ('', '000000'):
        return None
    message = str(response.get('retmsg') or response.get('message') or response.get('msg') or '')
    status = http_status if http_status is not None else response.get('http')
    if code in TRANSPORT_CODES or code.startswith('HTTP_'):
        return ServerError(code, message, 'transport', 'transport_failure', code == 'NET_ERR',
                           dict(response), status)
    if code in LOCAL_CODES:
        return ServerError(code, message, 'local', 'local_condition', False, dict(response), status)
    category, default_message = _BUSINESS_CATEGORIES.get(
        code, ('unknown_business_error', '服务端返回未分类业务错误（%s）' % code))
    return ServerError(code, message or default_message, 'business', category, False,
                       dict(response), status)


def is_device_binding_rejection(response):
    err = classify_server_error(response)
    return bool(err and err.code == '000017')


def describe_error(error):
    """可读诊断，不改变原始 code。"""
    if not error:
        return ''
    msg = error.message or ''
    if error.code == '000017':
        return ('服务端返回 000017：当前设备配置/设备授权被拒；'
                '请核对该账号真实的常用设备，未自动重试、未自动修改设备档案。' +
                (' 服务端消息: %s' % msg if msg else ''))
    return '%s %s%s' % (error.code, msg, '（可重试）' if error.retryable else '')
