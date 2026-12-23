#!/usr/bin/env python3
"""Read the Gemini usage cache written by fetch.py (`--fetch` refreshes it
first). Never reads credentials."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

LIVE = Path.home() / '.cache' / 'usage-gauge' / 'gemini.json'


def display(limits, now=None):
    now = now or datetime.now(timezone.utc)
    windows = []
    for key, name, tag in (('5h', '5-hour', '5h'), ('weekly', 'Weekly', 'W')):
        window = limits.get(key)
        if not window:
            continue
        used = max(0, min(100, window['used_percentage']))
        reset = window.get('resets_at')
        reset_time = datetime.fromtimestamp(reset, timezone.utc) if reset is not None else None
        reset_passed = bool(reset_time and reset_time <= now)
        windows.append({
            'name': name, 'tag': tag, 'used': 0 if reset_passed else used, 'reset_passed': reset_passed,
            'resets_at': reset,
            'resets': None if reset_passed or not reset_time else reset_time.astimezone().strftime('%a %b %d, %I:%M %p')})
    return {'windows': windows}


if __name__ == '__main__':
    if '--fetch' in sys.argv:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import fetch
            fetch.main()
        except Exception as exc:
            print(f'Live fetch failed: {exc}'[:200], file=sys.stderr)
    try:
        print(json.dumps(display(json.loads(LIVE.read_text())['rate_limits'])))
    except Exception:
        print(json.dumps({'windows': []}))
