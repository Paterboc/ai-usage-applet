#!/usr/bin/env python3
"""Read Codex usage reports: session logs plus the live cache from fetch.py
(`--fetch` refreshes it first). Never reads credentials."""
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path.home() / '.cache' / 'usage-gauge' / 'codex.json'


def latest_report(root):
    # Sessions can remain open across days. Choose reports by their timestamp,
    # rather than assuming the most recently created session is authoritative.
    files = sorted(root.rglob('*.jsonl'), key=lambda p: p.stat().st_mtime,
                   reverse=True)[:20]
    reports = []
    for path in files:
        try:
            with path.open('rb') as stream:
                size = path.stat().st_size
                chunk = 262144
                while True:
                    start = max(0, size - chunk)
                    stream.seek(start)
                    lines = stream.read().splitlines()
                    if start:
                        lines = lines[1:]  # Discard a potentially partial line.
                    found = False
                    for line in reversed(lines):
                        if b'"token_count"' not in line:
                            continue
                        try:
                            event = json.loads(line)
                            payload = event.get('payload', {})
                            limits = payload.get('rate_limits')
                            if (event.get('type') != 'event_msg'
                                    or payload.get('type') != 'token_count'
                                    or not isinstance(limits, dict)
                                    or limits.get('limit_id') not in (None, 'codex')
                                    or not any(limits.get(k) for k in ('primary', 'secondary'))):
                                continue
                            stamp = datetime.fromisoformat(event['timestamp'].replace('Z', '+00:00'))
                            reports.append((stamp, limits))
                            found = True
                            break
                        except (ValueError, KeyError, TypeError):
                            continue
                    if found or start == 0 or chunk >= 4194304:
                        break
                    chunk *= 2
        except OSError:
            continue
    return max(reports, key=lambda item: item[0]) if reports else None


def until(target, now):
    minutes = max(0, int((target - now).total_seconds() // 60))
    days, minutes = divmod(minutes, 1440)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f'{days}d {hours}h'
    return f'{hours}h {minutes}m' if hours else f'{minutes}m'


def newest(sessions_root):
    """The newest of the session-log report and the live cache from fetch.py."""
    reports = [latest_report(sessions_root)]
    try:
        data = json.loads(LIVE.read_text())
        reports.append((datetime.fromtimestamp(data['reported_at'], timezone.utc), data['rate_limits']))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    reports = [r for r in reports if r and isinstance(r[1], dict)]
    return max(reports, key=lambda r: r[0]) if reports else None


def display(report, now=None, fetch_error=None):
    if not report:
        return {'label': 'Codex —', 'tooltip': 'No Codex usage report yet. Click to fetch one.',
                'used': None, 'error': fetch_error}
    now = now or datetime.now(timezone.utc)
    stamp, limits = report
    details = ['Codex usage']
    used_values = []
    windows = []
    for key in ('primary', 'secondary'):
        window = limits.get(key)
        if not isinstance(window, dict):
            continue
        used = window.get('used_percent')
        if not isinstance(used, (int, float)) or not math.isfinite(used):
            continue
        used = max(0, min(100, used))
        minutes = window.get('window_minutes')
        period = {10080: 'Weekly', 300: '5-hour', 1440: 'Daily'}.get(minutes) or (
            f'{minutes // 1440}-day' if isinstance(minutes, int) and minutes and minutes % 1440 == 0 else
            f'{minutes // 60}-hour' if isinstance(minutes, int) and minutes and minutes % 60 == 0 else key.capitalize())
        reset = window.get('resets_at')
        reset_time = datetime.fromtimestamp(reset, timezone.utc) if isinstance(reset, (int, float)) else None
        reset_passed = bool(reset_time and reset_time <= now)
        if reset_passed:
            # The window has rolled over; nothing is used in it until a new report.
            details.append(f'{period}: reset (awaiting a new report)')
        else:
            used_values.append(used)
            details.append(f'{period}: {used:g}% used ({100 - used:g}% left)')
            if reset_time:
                details.append('Resets: ' + reset_time.astimezone().strftime('%b %d, %I:%M %p %Z'))
        windows.append({
            'name': period, 'tag': {'Weekly': 'W', '5-hour': '5h', 'Daily': 'D'}.get(period, period[:1]),
            'used': 0 if reset_passed else used,
            'left': 100 if reset_passed else 100 - used, 'reset_passed': reset_passed,
            'resets_at': reset if reset_time else None,
            'resets': None if reset_passed or not reset_time else reset_time.astimezone().strftime('%a %b %d, %I:%M %p'),
            'resets_in': until(reset_time, now) if reset_time and not reset_passed else None})
    value = max(used_values) if used_values else (0 if windows else None)
    stale = (now - stamp).total_seconds() > 3600
    details.append('Last reported: ' + stamp.astimezone().strftime('%b %d, %I:%M %p %Z'))
    if stale:
        details.append('Usage report is over an hour old.')
    details.append('Click for details and Refresh.')
    return {'label': f'Codex {value:g}%' if value is not None else 'Codex —',
            'tooltip': '\n'.join(details), 'used': value, 'windows': windows,
            'reported': stamp.astimezone().strftime('%a %b %d, %I:%M %p'),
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
        print(json.dumps(display(newest(Path.home() / '.codex' / 'sessions'), fetch_error=error)))
    except Exception:
        print(json.dumps({'label': 'Codex —', 'tooltip': 'Unable to read local Codex usage.', 'used': None,
                          'error': error}))
