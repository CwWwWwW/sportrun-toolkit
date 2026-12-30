"""Offline status planning: no DB, config-file, audit, or network I/O."""
from __future__ import annotations

from . import planning
from .results import StatusReport


def build_status_report(now=None, *, account_count=0, config=None, profile_issues=(), audit_ok=True):
    kind, start = planning.window_state(now)
    warnings = []
    if profile_issues:
        warnings.append('profile_issues')
    if not audit_ok:
        warnings.append('audit_chain_invalid')
    cfg = config or {}
    for key in ('datakey', 'linekey', 'openid', 'userid'):
        if not cfg.get(key):
            warnings.append('missing_%s' % key)
    return StatusReport(
        window=kind,
        next_window=start.isoformat(timespec='minutes'),
        account_count=int(account_count),
        warnings=tuple(dict.fromkeys(warnings)),
    )
