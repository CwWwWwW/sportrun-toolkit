"""统一配置加载（config/sportrun.json，兼容 example 模板）。"""
from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .paths import ROOT, RuntimePaths, resolve_paths

CONFIG_DIR = ROOT / 'config'
CONFIG_PATH = CONFIG_DIR / 'sportrun.json'
EXAMPLE_PATH = CONFIG_DIR / 'sportrun.example.json'

_SENSITIVE_KEYS = frozenset({
    'accesstoken', 'authorization', 'code', 'cookie', 'datakey', 'deviceid',
    'idcard', 'linekey', 'mobileno', 'openid', 'password', 'realname',
    'schoolkey', 'secret', 'sessionkey', 'sign', 'studentno', 'token', 'userid',
})
_STRING_FIELDS = (
    'api', 'brand', 'campus_default', 'datakey', 'linekey', 'model', 'openid',
    'pace', 'schoolId', 'schoolkey', 'ua', 'userid',
)
_COORD_FIELDS = ('latitude', 'longitude')


class ConfigError(ValueError):
    """配置读取/校验/原子写失败；消息只描述字段、路径与错误类别。"""

    def __init__(self, message: str, *, path: str | os.PathLike[str] | None = None):
        super().__init__(message)
        self.path = Path(path) if path is not None else None


def _sensitive_key(key: Any) -> bool:
    normalized = str(key).strip().lower().replace('-', '').replace('_', '')
    return normalized in _SENSITIVE_KEYS or normalized.endswith('token') or normalized.endswith('secret')


def _redacted_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: '****' if _sensitive_key(key) else _redacted_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redacted_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redacted_value(item) for item in value)
    return value


class Config(dict):
    """配置映射：值仍按字符串访问，但 repr/str 中的敏感字段默认打码。"""

    def __repr__(self) -> str:
        return repr(_redacted_value(self))

    __str__ = __repr__


class _NonStandardJsonConstant(ValueError):
    """json.loads 遇到 NaN/Infinity/-Infinity 时由 parse_constant 抛出。"""


def _reject_json_constant(_constant: str) -> Any:
    raise _NonStandardJsonConstant


def _read_json_file(path: str | os.PathLike[str], *, allow_nonstandard: bool) -> Any:
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise ConfigError(
            '无法读取配置/JSON 文件（%s）: %s' % (type(exc).__name__, p),
            path=p,
        ) from None
    for enc in ('utf-8-sig', 'utf-8', 'gbk'):
        try:
            text = raw.decode(enc)
            if allow_nonstandard:
                return json.loads(text)
            return json.loads(text, parse_constant=_reject_json_constant)
        except _NonStandardJsonConstant:
            raise ConfigError(
                '配置/JSON 文件包含非标准数值常量: %s' % p,
                path=p,
            ) from None
        except (UnicodeError, json.JSONDecodeError):
            continue
    raise ConfigError('配置/JSON 文件编码或格式无效: %s' % p, path=p) from None


def read_json_file(path: str | os.PathLike[str]) -> Any:
    """读取 JSON：兼容 UTF-8 BOM 与 GBK/ANSI（记事本默认）。

    读取、解码或 JSON 语法错误统一转为不携带配置内容的 ``ConfigError``；
    仅接受标准 JSON 数值，NaN/Infinity/-Infinity 同样转为 ``ConfigError``。
    """
    return _read_json_file(path, allow_nonstandard=False)


def _is_finite_number(value: Any) -> bool:
    """有限 JSON 数字判定；超大整数转 float 时按无效值处理而不是抛出。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate_settings(cfg: Mapping[str, Any]) -> list[str]:
    """检查顶层与已知字段的 JSON 类型；只返回字段名/原因，不含字段值。"""
    if not isinstance(cfg, Mapping):
        return ['配置根应为对象']
    issues: list[str] = []
    for key in _STRING_FIELDS:
        if key in cfg and not isinstance(cfg[key], str):
            issues.append('%s 应为字符串' % key)
    if 'km' in cfg:
        value = cfg['km']
        if not _is_finite_number(value):
            issues.append('km 应为有限数字')
    if 'stealth' in cfg and not isinstance(cfg['stealth'], bool):
        issues.append('stealth 应为布尔值')
    if 'campus' in cfg:
        campus = cfg['campus']
        if not isinstance(campus, Mapping):
            issues.append('campus 应为对象')
        else:
            for name, entry in campus.items():
                label = 'campus.%s' % name if isinstance(name, str) and name else 'campus.<key>'
                if not isinstance(entry, Mapping):
                    issues.append('%s 应为对象' % label)
                    continue
                if 'areaNo' in entry and not isinstance(entry['areaNo'], str):
                    issues.append('%s.areaNo 应为字符串' % label)
                for coordinate in _COORD_FIELDS:
                    if coordinate not in entry:
                        continue
                    value = entry[coordinate]
                    valid = isinstance(value, str) or _is_finite_number(value)
                    if not valid:
                        issues.append('%s.%s 应为字符串或有限数字' % (label, coordinate))
    return issues


def _read_config_object(path: Path, label: str) -> Mapping[str, Any]:
    data = read_json_file(path)
    if not isinstance(data, Mapping):
        raise ConfigError('%s根必须是 JSON 对象: %s' % (label, path), path=path)
    return data


def _load_layers(
    example: Path,
    target: Path,
    *,
    require_example: bool,
) -> Config:
    cfg = Config()
    if example.exists():
        cfg.update(_read_config_object(example, '示例配置'))
    elif require_example:
        raise ConfigError('缺少示例配置: %s' % example, path=example)
    if target.exists():
        cfg.update(_read_config_object(target, '配置'))
    issues = validate_settings(cfg)
    if issues:
        raise ConfigError(
            '配置字段类型无效: %s' % '; '.join(issues),
            path=target if target.exists() else example,
        )
    return cfg


def load(path: str | os.PathLike[str] | None = None) -> Config:
    """旧式容错加载（弃用兼容）：坏层被跳过，并保留对非标准常量的旧式接受。

    新代码使用 ``load_settings``。
    """
    cfg = Config()
    target = CONFIG_PATH if path is None else Path(path)
    for p in (EXAMPLE_PATH, target):
        try:
            layer = _read_json_file(p, allow_nonstandard=True)
            if isinstance(layer, Mapping):
                cfg.update(layer)
        except Exception:
            pass
    return cfg


def load_strict(path: str | os.PathLike[str] | None = None) -> Config:
    """兼容严格入口：坏 JSON/类型报错；缺省路径保持旧调用方的导入期快照。"""
    target = CONFIG_PATH if path is None else Path(path)
    return _load_layers(EXAMPLE_PATH, target, require_example=False)


def load_settings(
    path: str | os.PathLike[str] | None = None,
    *,
    runtime_paths: RuntimePaths | None = None,
) -> Config:
    """按注入的 ``RuntimePaths`` 严格加载 example + 设置，并校验已知字段类型。"""
    layout = resolve_paths() if runtime_paths is None else runtime_paths
    target = Path(path) if path is not None else layout.config_file
    return _load_layers(
        layout.example_config_file,
        target,
        require_example=True,
    )


def _fsync_directory(path: Path) -> None:
    """POSIX 上尽力同步目录项；Windows 不支持目录 fsync，文件本身已 fsync。"""
    if os.name != 'posix':
        return
    flags = os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0)
    try:
        fd = os.open(str(path), flags)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def save_atomic(
    cfg: Mapping[str, Any],
    path: str | os.PathLike[str] | None = None,
    *,
    runtime_paths: RuntimePaths | None = None,
) -> Path:
    """原子写配置：限权、flush/fsync、同目录替换；失败保留旧文件。

    限权仅在 POSIX 上尽力把临时文件 chmod 为 0600（Windows 上不设置 DACL，
    实际访问权限由所在目录的 ACL 决定）；目录 fsync 也是尽力而为。

    ``path`` 显式给出时优先；否则使用 ``runtime_paths.config_file``，再否则
    保持旧行为使用导入期 ``CONFIG_PATH``。
    """
    if not isinstance(cfg, Mapping):
        raise ConfigError('配置根必须是 JSON 对象')
    if path is not None:
        target = Path(path)
    elif runtime_paths is not None:
        target = runtime_paths.config_file
    else:
        target = CONFIG_PATH
    try:
        payload = json.dumps(
            dict(cfg), ensure_ascii=False, indent=2, allow_nan=False,
        ) + '\n'
    except (TypeError, ValueError):
        raise ConfigError('配置包含无法序列化为标准 JSON 的值', path=target) from None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ConfigError(
            '无法创建配置目录（%s）: %s' % (type(exc).__name__, target.parent),
            path=target,
        ) from None

    fd = -1
    tmp: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            dir=str(target.parent), prefix='.tmp-', suffix='.json',
        )
        tmp = Path(tmp_name)
        os.chmod(tmp, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            fd = -1  # the file object owns the descriptor from here on
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, target)
        tmp = None
    except (OSError, UnicodeError) as exc:
        raise ConfigError(
            '无法原子写入配置（%s）: %s' % (type(exc).__name__, target),
            path=target,
        ) from None
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
    _fsync_directory(target.parent)
    return target


def save(
    cfg: Mapping[str, Any],
    path: str | os.PathLike[str] | None = None,
) -> Path:
    return save_atomic(cfg, path)
