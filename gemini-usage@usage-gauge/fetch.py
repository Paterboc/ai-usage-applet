#!/usr/bin/env python3
"""Ask the Antigravity CLI for Gemini quota and cache it.

Runs only the read-only `agy usage` command; no model call, and this script
never reads credentials itself.
"""
import json
import os
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

CACHE = Path.home() / '.cache' / 'usage-gauge'
OUT = CACHE / 'gemini.json'


def epoch(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (AttributeError, ValueError):
        return None


def parse(text):
    """The 'Gemini Models' windows from `agy usage --json`, as percent used."""
    groups = json.loads(text)['command']['data']['groups']
    result = {}
    for group in groups:
        if group.get('name') != 'Gemini Models':
            continue
        for bucket in group.get('buckets') or []:
            left = bucket.get('remaining_fraction')
            if bucket.get('window') and isinstance(left, (int, float)):
                result[bucket['window']] = {'used_percentage': 100 * (1 - left),
                                            'resets_at': epoch(bucket.get('reset_time'))}
    if not result:
        raise RuntimeError('No Gemini usage in agy output')
    return result


def fetch(timeout=20):
    agy = shutil.which('agy') or str(Path.home() / '.local/bin/agy')
    CACHE.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([agy, 'usage', '--json'], cwd=CACHE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, timeout=timeout, check=True)
    return parse(done.stdout)


def main():
    limits = fetch()
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps({'reported_at': time.time(), 'rate_limits': limits}))
    os.replace(tmp, OUT)


if __name__ == '__main__':
    main()
