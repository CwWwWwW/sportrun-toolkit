"""Typed, serialization-safe results for offline planning."""
from __future__ import annotations

from dataclasses import dataclass, field


def _string_tuple(value, field_name):
    if isinstance(value, (str, bytes)):
        raise TypeError('%s 必须是字符串序列，不能是字符串' % field_name)
    try:
        items = tuple(value)
    except TypeError:
        raise TypeError('%s 必须是字符串序列' % field_name) from None
    if not all(isinstance(item, str) for item in items):
        raise TypeError('%s 的元素必须是字符串' % field_name)
    return items


@dataclass(frozen=True)
class AccountSelection:
    openids: tuple[str, ...]
    unknown: tuple[str, ...] = ()
    source: str = ''

    def __post_init__(self):
        object.__setattr__(self, 'openids', _string_tuple(self.openids, 'openids'))
        object.__setattr__(self, 'unknown', _string_tuple(self.unknown, 'unknown'))


@dataclass(frozen=True)
class BatchPlan:
    task: str
    campus: str
    pace_s_per_km: int
    km: float
    accounts: tuple[str, ...]
    dry_run: bool = True
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self):
        object.__setattr__(self, 'accounts', _string_tuple(self.accounts, 'accounts'))
        object.__setattr__(self, 'notes', _string_tuple(self.notes, 'notes'))


@dataclass(frozen=True)
class StatusReport:
    window: str
    next_window: str
    account_count: int = 0
    warnings: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self):
        object.__setattr__(self, 'warnings', _string_tuple(self.warnings, 'warnings'))
