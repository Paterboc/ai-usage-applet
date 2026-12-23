#!/usr/bin/env python3
"""Run: python3 -B test_fetch_hang.py"""
import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent


class SilentCli(unittest.TestCase):
    def test_fetch_gives_up_on_a_silent_cli(self):
        for name in ('claude', 'codex'):
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                spec = importlib.util.spec_from_file_location(f'{name}_fetch', ROOT / f'{name}-usage@usage-gauge' / 'fetch.py')
                fetch = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(fetch)
                # The sleep is a child of the script, like the real codex wrapper: it keeps stdout open.
                fake = Path(tmp) / name
                fake.write_text('#!/bin/sh\nsleep 30\necho\n')
                fake.chmod(0o755)
                path = tmp + os.pathsep + os.environ['PATH']
                with mock.patch.dict(os.environ, PATH=path), mock.patch.object(fetch, 'CACHE', Path(tmp)):
                    start = time.monotonic()
                    with self.assertRaisesRegex(RuntimeError, 'No reply'):
                        fetch.fetch(timeout=1)
                    took = time.monotonic() - start
                print(f'{name}: gave up after {took:.2f}s')
                self.assertLess(took, 5)


if __name__ == '__main__':
    unittest.main()
