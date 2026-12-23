#!/usr/bin/env python3
"""Run: python3 -B test_gemini.py"""
import json
import os
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'gemini-usage@usage-gauge'))
import fetch
import usage

NOW = datetime(2030, 1, 1, tzinfo=timezone.utc)


def reply(*buckets):
    groups = [{'name': 'Claude and GPT models', 'buckets': [{'window': '5h', 'remaining_fraction': 0}]},
              {'name': 'Gemini Models', 'buckets': list(buckets)}]
    return json.dumps({'command': {'data': {'groups': groups}}})


def windows(text):
    return usage.display(fetch.parse(text), NOW)['windows']


class Gemini(unittest.TestCase):
    def test_remaining_becomes_used_and_other_group_is_ignored(self):
        five, week = windows(reply(
            {'window': 'weekly', 'remaining_fraction': 0.25, 'reset_time': '2030-01-08T00:00:00Z'},
            {'window': '5h', 'remaining_fraction': 0.9, 'reset_time': '2030-01-01T05:00:00Z'}))
        self.assertEqual((five['name'], round(five['used'])), ('5-hour', 10))
        self.assertEqual((week['name'], round(week['used'])), ('Weekly', 75))
        self.assertEqual(week['resets_at'], datetime(2030, 1, 8, tzinfo=timezone.utc).timestamp())

    def test_missing_reset_time_gives_no_countdown(self):
        [week] = windows(reply({'window': 'weekly', 'remaining_fraction': 1}))
        self.assertEqual((week['used'], week['resets_at'], week['resets']), (0, None, None))

    def test_missing_five_hour_window(self):
        self.assertEqual([w['name'] for w in windows(reply({'window': 'weekly', 'remaining_fraction': 0.5}))],
                         ['Weekly'])

    def test_garbage_is_rejected_so_the_cache_is_kept(self):
        for text in ('', 'Sign in required', '[]', '{"status": "ERROR"}', reply()):
            with self.subTest(text=text), self.assertRaises(Exception):
                fetch.parse(text)

    def test_passed_reset_shows_nothing_used(self):
        [week] = windows(reply({'window': 'weekly', 'remaining_fraction': 0.1, 'reset_time': '2029-12-31T00:00:00Z'}))
        self.assertEqual((week['used'], week['reset_passed'], week['resets']), (0, True, None))

    def test_used_is_clamped_to_0_100(self):
        five, week = windows(reply({'window': '5h', 'remaining_fraction': -0.5},
                                   {'window': 'weekly', 'remaining_fraction': 1.5}))
        self.assertEqual((five['used'], week['used']), (100, 0))

    def test_reset_is_shown_in_local_time(self):
        old = os.environ.get('TZ')
        os.environ['TZ'] = 'Etc/GMT-3'  # UTC+3 (POSIX signs are inverted)
        time.tzset()
        try:
            [week] = windows(reply({'window': 'weekly', 'remaining_fraction': 1, 'reset_time': '2030-01-08T00:00:00Z'}))
        finally:
            os.environ.pop('TZ') if old is None else os.environ.update(TZ=old)
            time.tzset()
        self.assertEqual(week['resets'], 'Tue Jan 08, 03:00 AM')

    def test_data_over_an_hour_old_is_stale_and_errors_are_passed_on(self):
        limits = fetch.parse(reply({'window': 'weekly', 'remaining_fraction': 1}))
        for age, stale in ((59, False), (61, True)):
            out = usage.display(limits, NOW, NOW - timedelta(minutes=age), 'boom')
            self.assertEqual((out['stale'], out['error'], bool(out['reported'])), (stale, 'boom', True))


if __name__ == '__main__':
    unittest.main()
