"""Pure account selection and run-parameter validation."""
from __future__ import annotations

from .results import AccountSelection


def find_account(rows, key):
    """Resolve openid exactly first, then unambiguous alias/userid."""
    key = (key or '').strip()
    if not key:
        return None
    for row in rows:
        if row.get('openid') == key:
            return row
    for field in ('alias', 'userid'):
        hits = [row for row in rows if row.get(field) == key]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            raise ValueError('账号标识有歧义(%s): %s' % (field, key))
    return None


def select_accounts(rows, spec):
    """Return a frozen selection for all/alias/userid/openid comma lists.

    This is a new offline API, not a drop-in replacement for the interactive
    ``multirun._select`` list picker: an empty spec here means all accounts.
    """
    rows = list(rows)
    if not spec or str(spec).strip().lower() in ('all', '全部', '*'):
        return AccountSelection(tuple(str(r.get('openid') or '') for r in rows), source='all')
    selected = []
    unknown = []
    for part in str(spec).split(','):
        part = part.strip()
        if not part:
            continue
        try:
            row = find_account(rows, part)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        if row is None:
            unknown.append(part)
        elif row.get('openid') not in selected:
            selected.append(str(row.get('openid') or ''))
    return AccountSelection(tuple(selected), tuple(unknown), source='explicit')


def validate_run_parameters(campus, pace_s_per_km, km, campuses):
    """Return an error message or empty string; no I/O."""
    if campus not in campuses:
        return '未知校区: %s' % campus
    try:
        pace_ok = 180 <= pace_s_per_km <= 480
    except (TypeError, ValueError, ArithmeticError):
        pace_ok = False
    if not pace_ok:
        return '配速超出 3:00-8:00'
    try:
        km_ok = 1.5 <= km <= 10
    except (TypeError, ValueError, ArithmeticError):
        km_ok = False
    if not km_ok:
        return '里程超出 1.5-10 km'
    return ''
