"""The rules in wrist_faces that depend on time, on the packed tool as Muse runs it."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo

SPEC = importlib.util.spec_from_file_location('sidepal', Path(__file__).parents[1]/'scripts'/'sidepal.py')
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class FaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(tool, 'ROOT', Path(folder.name)))
        self.now = 1_800_000_000
        self.enterContext(patch.object(tool.time, 'time', side_effect=lambda: self.now))
        self.faces = tool.Faces.__new__(tool.Faces)
        self.faces.__dict__.update(state={}, active='wink', paired=['wink', 'jolly'], missing=[], expired=[])

    def test_a_watch_that_never_came_counts_from_its_pairing(self):
        self.faces.state = dict(since=self.now)
        self.now += tool.AWAY-1
        self.assertTrue(self.faces.worn())
        self.now += 1
        self.assertFalse(self.faces.worn())
        self.faces.state['seen'] = dict(wink=self.now, jolly=0)
        self.assertTrue(self.faces.worn())

    def test_an_outage_is_told_after_half_an_hour_and_any_answer_ends_it(self):
        def outage(minutes, missing=('wink', 'jolly')):
            self.now += minutes*60
            self.faces.missing = list(missing)
            return self.faces.unreachable()
        self.assertEqual([outage(0), outage(29), outage(1)], [False, False, True])
        self.assertFalse(outage(1, ['jolly']))
        self.assertEqual([outage(1), outage(29), outage(1)], [False, False, True])
        self.faces.expired = ['wink', 'jolly']  # A refusal is an answer, so the count starts over.
        self.assertFalse(outage(1, []))
        self.assertFalse(outage(1))

    def test_a_relay_may_describe_more_than_the_tool_knows(self):
        entry = dict(url='https://relay.test', ref='wink-main', face=dict(tool.WINK, button=True))
        self.assertEqual(tool.check_entry(entry)['face'], tool.WINK)
        with self.assertRaises(ValueError):
            tool.check_entry(dict(entry, face=dict(tool.WINK, actions={})))

    def test_facts_survive_the_hour_that_comes_twice(self):
        where = ZoneInfo('America/New_York')
        first = int(datetime(2026, 11, 1, 5, 50, tzinfo=timezone.utc).timestamp())   # 01:50 before the clocks go back.
        with patch.object(tool, 'facts', return_value=[dict(at=first, text='跑完了')]):
            self.assertEqual(tool.current_facts(where, first+20*60), ['01:50 跑完了'])
            self.assertEqual(tool.current_facts(where, first-60), [])


if __name__ == '__main__':
    unittest.main()
