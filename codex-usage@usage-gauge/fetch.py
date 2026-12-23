#!/usr/bin/env python3
"""Ask the Codex app server for live rate limits and cache them.

Sends only initialize and the read-only account/rateLimits/read request; no
model call, and this script never reads credentials itself.
"""
import json
import os
import shutil
import signal
import subprocess
import threading
import time
from pathlib import Path

CACHE = Path.home() / '.cache' / 'usage-gauge'
OUT = CACHE / 'codex.json'


def window(data):
    if not isinstance(data, dict) or not isinstance(data.get('usedPercent'), (int, float)):
        return None
    return {'used_percent': data['usedPercent'], 'window_minutes': data.get('windowDurationMins'),
            'resets_at': data.get('resetsAt')}


def fetch(timeout=20):
    codex = shutil.which('codex') or str(Path.home() / '.local/bin/codex')
    CACHE.mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen([codex, 'app-server'], cwd=CACHE, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                               start_new_session=True)

    def send(message):
        process.stdin.write(json.dumps(message) + '\n')
        process.stdin.flush()

    # A silent CLI blocks the read below. Kill its whole group: a child (codex is a wrapper) holds stdout too.
    timer = threading.Timer(timeout, os.killpg, (process.pid, signal.SIGKILL))
    timer.start()
    try:
        send({'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'usage-gauge', 'version': '1'}}})
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if message.get('id') == 1:
                send({'method': 'initialized'})
                send({'id': 2, 'method': 'account/rateLimits/read', 'params': None})
            elif message.get('id') == 2:
                if 'error' in message:
                    raise RuntimeError(str(message['error']))
                result = message.get('result') or {}
                limits = (result.get('rateLimitsByLimitId') or {}).get('codex') or result.get('rateLimits') or {}
                return {'primary': window(limits.get('primary')), 'secondary': window(limits.get('secondary'))}
        raise RuntimeError('No reply from the Codex app server')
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
