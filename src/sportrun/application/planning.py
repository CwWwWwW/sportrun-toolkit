"""Pure time-window and running-duration planning; no I/O or network."""
from __future__ import annotations

import time
from datetime import datetime, timedelta

MORNING_WINDOW = ((7, 0), (8, 0))
HEALTH_WINDOW = ((8, 30), (21, 0))


def minute_of_day(ts=None):
    d = datetime.fromtimestamp(time.time() if ts is None else ts)
    return d.hour * 60 + d.minute


def in_morning_window(ts=None):
    now = datetime.fromtimestamp(time.time() if ts is None else ts)
    return 1 <= now.weekday() <= 4 and 420 <= now.hour * 60 + now.minute < 480


def in_health_window(ts=None):
    now = datetime.fromtimestamp(time.time() if ts is None else ts)
    minutes = now.hour * 60 + now.minute
    return now.weekday() <= 4 and 8 * 60 + 30 <= minutes < 21 * 60


def fmt_windows(ts=None):
    return '健康跑 周一至周五 08:30-21:00；晨跑 周二至周五 07:00-08:00（需现场刷卡，无法模拟）'


def parse_pace(text):
    """Strict MM:SS parser for new callers; raises ValueError on invalid input."""
    parts = str(text).strip().split(':')
    if len(parts) != 2:
        raise ValueError('配速格式应为 MM:SS')
    minutes, seconds = int(parts[0]), int(parts[1])
    if minutes < 0 or not (0 <= seconds < 60):
        raise ValueError('配速格式无效')
    total = minutes * 60 + seconds
    if not (180 <= total <= 480):
        raise ValueError('配速超出 3:00-8:00')
    return total


def plan_duration(pace_s_per_km, target_km, min_time, max_time, mileage_target=None):
    """Calculate a duration allowed by the server's minute-based window."""
    def minutes_to_sec(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        return value * 60.0 if value > 0 else None

    lo = minutes_to_sec(min_time)
    hi = minutes_to_sec(max_time)
    if lo is not None and hi is not None and lo > hi:
        raise ValueError('服务端 minTime > maxTime: %s > %s' % (min_time, max_time))
    pace_lo = float(target_km) * 180.0
    pace_hi = float(target_km) * 480.0
    lower = max([x for x in (lo, pace_lo) if x is not None] or [60.0])
    upper = min([x for x in (hi, pace_hi) if x is not None] or [10 ** 6])
    duration = float(pace_s_per_km) * float(target_km)
    duration = max(duration, lower + 5)
    duration = min(duration, upper - 5)
    if duration < lower:
        duration = (lower + upper) / 2.0
    return max(60.0, duration)


def window_state(dt=None):
    """Return (kind, start_dt) for morning/health/waits, matching the CLI."""
    now = dt or datetime.now()
    weekday = now.weekday()
    hm = (now.hour, now.minute)
    if 1 <= weekday <= 4 and MORNING_WINDOW[0] <= hm < MORNING_WINDOW[1]:
        return 'morning_now', now
    if weekday <= 4 and HEALTH_WINDOW[0] <= hm < HEALTH_WINDOW[1]:
        return 'health_now', now
    candidates = []
    for offset in range(9):
        day = (now + timedelta(days=offset)).date()
        wd = day.weekday()
        if 1 <= wd <= 4:
            start = datetime(day.year, day.month, day.day, 7, 0)
            if start > now:
                candidates.append(('wait_morning', start))
        if wd <= 4:
            start = datetime(day.year, day.month, day.day, 8, 30)
            if start > now:
                candidates.append(('wait_health', start))
    if not candidates:
        return 'wait_health', now + timedelta(days=1)
    return min(candidates, key=lambda item: item[1])
