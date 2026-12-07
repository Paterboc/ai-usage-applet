#!/usr/bin/env python3
"""Status line: show plan usage and save the rate_limits snapshot for the panel gauge.

Reads only the JSON Claude Code passes on stdin; never reads credentials or
contacts the network.
"""
import json
import os
import sys
import time
from pathlib import Path

OUT = Path.home() / '.claude' / 'usage-gauge' / 'rate_limits.json'

try:
    data = json.load(sys.stdin)
except ValueError:
    data = {}

limits = data.get('rate_limits')
if isinstance(limits, dict) and any(limits.get(k) for k in ('five_hour', 'seven_day')):
    try:
        previous = json.loads(OUT.read_text()).get('rate_limits')
    except (OSError, ValueError, AttributeError):
        previous = None
    # Rewrite only on change (plus a 5-minute heartbeat) so the panel's
    # file monitor is not woken on every status line redraw.
    stale = not OUT.exists() or time.time() - OUT.stat().st_mtime > 300
    if limits != previous or stale:
        try:
            OUT.parent.mkdir(parents=True, exist_ok=True)
            tmp = OUT.with_suffix('.tmp')
            tmp.write_text(json.dumps({'reported_at': time.time(), 'rate_limits': limits}))
            os.replace(tmp, OUT)
        except OSError:
            pass

parts = [(data.get('model') or {}).get('display_name') or 'Claude']
for key, name in (('five_hour', '5h'), ('seven_day', '7d')):
    window = (limits or {}).get(key) if isinstance(limits, dict) else None
    used = window.get('used_percentage') if isinstance(window, dict) else None
    if isinstance(used, (int, float)):
        parts.append(f'{name} {max(0, min(100, used)):.0f}% used')
print(' · '.join(parts))
