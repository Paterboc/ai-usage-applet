#!/usr/bin/env python3
"""Run: python3 -B test_gemini.py"""
import json
import sys
import unittest
from datetime import datetime, timezone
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


if __name__ == '__main__':
    unittest.main()
