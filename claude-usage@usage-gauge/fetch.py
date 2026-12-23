#!/usr/bin/env python3
"""Ask Claude Code for live plan usage (the /usage data) and cache it.

Uses only Claude Code's read-only get_usage control request; no model call,
and this script never reads credentials itself.
"""
import json
import os
import shutil
import signal
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

CACHE = Path.home() / '.cache' / 'usage-gauge'
OUT = CACHE / 'claude.json'


def epoch(value):
    if isinstance(value, (int, float)):
        return value
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).timestamp()
    except (AttributeError, ValueError):
        return None


def window(data):
    if not isinstance(data, dict) or not isinstance(data.get('utilization'), (int, float)):
        return None
    return {'used_percentage': data['utilization'], 'resets_at': epoch(data.get('resets_at'))}


def fetch(timeout=20):
    claude = shutil.which('claude') or str(Path.home() / '.local/bin/claude')
    CACHE.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen(
        [claude, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose'],
        cwd=CACHE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        start_new_session=True)
    # A silent CLI blocks the read below. Kill its whole group: a child (codex is a wrapper) holds stdout too.
    timer = threading.Timer(timeout, os.killpg, (process.pid, signal.SIGKILL))
    timer.start()
    try:
        process.stdin.write(json.dumps({'type': 'control_request', 'request_id': 'usage-gauge',
                                        'request': {'subtype': 'get_usage'}}) + '\n')
        process.stdin.flush()
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get('type') != 'control_response':
                continue
            reply = message.get('response') or {}
            if reply.get('subtype') != 'success':
                raise RuntimeError(reply.get('error') or 'get_usage failed')
            limits = (reply.get('response') or {}).get('rate_limits')
            if not isinstance(limits, dict):
                raise RuntimeError('No plan usage available')
            result = {key: window(limits.get(key)) for key in ('five_hour', 'seven_day')}
            result['models'] = [
                {'name': item.get('display_name') or 'Model', 'used_percentage': item['utilization'],
                 'resets_at': epoch(item.get('resets_at'))}
                for item in limits.get('model_scoped') or []
                if isinstance(item, dict) and isinstance(item.get('utilization'), (int, float))]
            return result
        raise RuntimeError('No reply from Claude Code')
    finally:
        timer.cancel()
        try:
            process.stdin.close()
        except OSError:
            pass
        process.terminate()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()


def main():
    limits = fetch()
    tmp = OUT.with_suffix('.tmp')
    tmp.write_text(json.dumps({'reported_at': time.time(), 'rate_limits': limits}))
    os.replace(tmp, OUT)


if __name__ == '__main__':
    main()
