#!/usr/bin/env python3
"""Read usage reports only; never read credentials or contact the network."""
import json
import math
from datetime import datetime, timezone
from pathlib import Path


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


def display(report, now=None):
    if not report:
        return {'label': 'Codex —', 'tooltip': 'No local Codex usage report available.', 'remaining': None}
    now = now or datetime.now(timezone.utc)
    stamp, limits = report
    details = ['Codex allowance remaining']
    remaining = []
    expired = False
    for key in ('primary', 'secondary'):
        window = limits.get(key)
        if not isinstance(window, dict):
            continue
        used = window.get('used_percent')
        if not isinstance(used, (int, float)) or not math.isfinite(used):
            continue
        left = max(0, min(100, 100 - used))
        minutes = window.get('window_minutes')
        period = {10080: 'Weekly', 300: '5-hour', 1440: 'Daily'}.get(minutes, key.capitalize())
        reset = window.get('resets_at')
        reset_time = datetime.fromtimestamp(reset, timezone.utc) if isinstance(reset, (int, float)) else None
        if reset_time and reset_time <= now:
            expired = True
            details.append(f'{period}: awaiting a usage report after reset')
        else:
            remaining.append(left)
            details.append(f'{period}: {left:g}% remaining ({used:g}% used)')
        if reset_time:
            details.append('Resets: ' + reset_time.astimezone().strftime('%b %d, %I:%M %p %Z'))
    value = min(remaining) if remaining and not expired else None
    details.append('Last reported: ' + stamp.astimezone().strftime('%b %d, %I:%M %p %Z'))
    if (now - stamp).total_seconds() > 3600:
        details.append('Usage report is over an hour old.')
    details.append('Updates when local Codex reports change; 5-minute fallback. Click to refresh.')
    return {'label': f'Codex {value:g}%' if value is not None else 'Codex —',
            'tooltip': '\n'.join(details), 'remaining': value}


if __name__ == '__main__':
    try:
        print(json.dumps(display(latest_report(Path.home() / '.codex' / 'sessions'))))
    except Exception:
        print(json.dumps({'label': 'Codex —', 'tooltip': 'Unable to read local Codex usage.', 'remaining': None}))
