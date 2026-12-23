#!/usr/bin/env python3
"""Show Claude plan usage from local snapshots.

Sources: the status line snapshot (written during Claude Code sessions) and the
live cache written by fetch.py (`--fetch` refreshes it first). The newest
report is used as a whole; if it has no per-model windows, they come from the
live cache. Never reads credentials.
"""
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

STATUS_LINE = Path.home() / '.claude' / 'usage-gauge' / 'rate_limits.json'
LIVE = Path.home() / '.cache' / 'usage-gauge' / 'claude.json'
SHORT = {'5-hour': '5h', 'Weekly': 'W'}


def tag(period):
    """Panel prefix: 5h, W, or the model's initial (F for Fable weekly)."""
    return SHORT.get(period, period[:1].upper())


def read(path):
    try:
        data = json.loads(path.read_text())
        stamp = datetime.fromtimestamp(data['reported_at'], timezone.utc)
        limits = data['rate_limits']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (stamp, limits) if isinstance(limits, dict) else None


def latest_report():
    reports = [r for r in (read(STATUS_LINE), read(LIVE)) if r]
    if not reports:
        return None
    reports.sort(key=lambda r: r[0])
    stamp, limits = reports[-1]
    limits = dict(limits)
    # Per-model windows (e.g. Fable) only come from the live fetch.
    live = read(LIVE)
    if live and 'models' not in limits:
        limits['models'] = live[1].get('models') or []
    return stamp, limits


def until(target, now):
    minutes = max(0, int((target - now).total_seconds() // 60))
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f'{days}d {hours}h'
    return f'{hours}h {minutes}m' if hours else f'{minutes}m'


def display(report, now=None, fetch_error=None):
    if not report:
        return {'label': 'Claude —',
                'tooltip': 'No Claude usage report yet. Click to fetch one.', 'used': None,
                'error': fetch_error}
    now = now or datetime.now(timezone.utc)
    stamp, limits = report
    entries = [(period, limits.get(key), False) for key, period in (('five_hour', '5-hour'), ('seven_day', 'Weekly'))]
    # Model-only limits (e.g. Fable weekly): shown, but other models stay usable when they hit 100%.
    entries += [(f"{m.get('name', 'Model')} weekly", m, True) for m in limits.get('models') or [] if isinstance(m, dict)]
    details = ['Claude usage']
    windows = []
    top = None
    for period, window, scoped in entries:
        if not isinstance(window, dict):
            continue
        used = window.get('used_percentage')
        if not isinstance(used, (int, float)) or not math.isfinite(used):
            continue
        used = max(0, min(100, used))
        reset = window.get('resets_at')
        reset_time = datetime.fromtimestamp(reset, timezone.utc) if isinstance(reset, (int, float)) else None
        reset_passed = bool(reset_time and reset_time <= now)
        if reset_passed:
            # The window has rolled over; nothing is used in it until a new report.
            details.append(f'{period}: reset (awaiting a new report)')
        else:
            details.append(f'{period}: {used:.0f}% used ({100 - used:.0f}% left)')
            # The window closest to its limit decides the panel number.
            if top is None or used > top[0]:
                top = (used, tag(period))
            if reset_time:
                details.append('Resets: ' + reset_time.astimezone().strftime('%b %d, %I:%M %p %Z'))
        windows.append({
            'name': period, 'tag': tag(period), 'scoped': scoped, 'used': 0 if reset_passed else used,
            'left': 100 if reset_passed else 100 - used, 'reset_passed': reset_passed,
            'resets_at': reset if reset_time else None,
            'resets': None if reset_passed or not reset_time else reset_time.astimezone().strftime('%a %b %d, %I:%M %p'),
            'resets_in': until(reset_time, now) if reset_time and not reset_passed else None})
    stale = (now - stamp).total_seconds() > 3600
    details.append('Last reported: ' + stamp.astimezone().strftime('%b %d, %I:%M %p %Z'))
    if stale:
        details.append('Usage report is over an hour old.')
    details.append('Click for details and Refresh.')
    if top is not None:
        label = f'Claude {top[1]}{round(top[0])}%'
    elif windows:
        label = 'Claude 0%'
    else:
        label = 'Claude —'
    return {'label': label, 'tooltip': '\n'.join(details), 'used': round(top[0]) if top else None,
            'windows': windows, 'reported': stamp.astimezone().strftime('%a %b %d, %I:%M %p'),
            'stale': stale, 'error': fetch_error}


if __name__ == '__main__':
    error = None
    if '--fetch' in sys.argv:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import fetch
            fetch.main()
        except Exception as exc:
            error = f'Live fetch failed: {exc}'[:200]
    try:
        print(json.dumps(display(latest_report(), fetch_error=error)))
    except Exception:
        print(json.dumps({'label': 'Claude —', 'tooltip': 'Unable to read local Claude usage.', 'used': None,
                          'error': error}))
