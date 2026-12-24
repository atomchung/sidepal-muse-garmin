"""The rules in wrist_faces that depend on time, on the packed tool as Muse runs it."""
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from http.client import RemoteDisconnected
from urllib.error import HTTPError, URLError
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


class ReadTests(unittest.TestCase):
    """What turn says when the face on the wrist cannot be read."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        home = Path(folder.name)
        self.enterContext(patch.object(tool, 'ROOT', home/'wrist-assistant'))
        self.enterContext(patch.object(tool.Path, 'home', return_value=home))
        self.pauses = self.enterContext(patch.object(tool.time, 'sleep'))
        key = home/'.config'/'pacepal-wink'/'agent'
        key.parent.mkdir(parents=True)
        key.write_text('a'*43)
        tool.write_file(home/'wrist-assistant'/'faces'/'wink.json', json.dumps(dict(tool.HOME_ENTRY, at=int(tool.time.time()))))
        self.failures, self.asked, self.bodies = [], [], []
        self.enterContext(patch.object(tool, 'SILENT', set()))
        self.enterContext(patch.object(tool, 'build_opener', return_value=self))

    def open(self, request, timeout):
        """The relay: a paired watch that has no mood yet, after the failures that a test asks for."""
        path = request.full_url.split('/v1/muse')[1].split('?')[0]
        self.asked.append((request.get_method(), path))
        self.bodies.append(request.data)
        if self.failures:
            failure = self.failures.pop(0) if isinstance(self.failures, list) else self.failures(path)
            if isinstance(failure, Exception):
                raise failure
            if failure is not None:
                return io.BytesIO(failure)
        now = int(tool.time.time())
        return io.BytesIO(json.dumps({
            '/interactions/results': dict(results=[], watchSeenAt=now),
            '/interactions/context': dict(now=now, busy=False, lastMessage=None),
            '/interactions/express': dict(level=1, performance=None)}.get(path, {})).encode())

    def http(self, code, body=b''):
        return HTTPError('https://relay.test', code, 'x', {}, io.BytesIO(body))

    def always(self, failure):
        self.failures = lambda path: failure() if callable(failure) else failure

    def test_a_read_that_fails_for_a_moment_is_tried_again(self):
        for failure in (URLError('reset'), ConnectionResetError('reset'), RemoteDisconnected('closed'), self.http(503), b'<html>'):
            self.pauses.reset_mock()
            self.failures, self.asked = [failure]*3, []
            seen = tool.route(['turn'])
            self.assertEqual((seen['why'], seen['unavailable'], seen['problems']), ('mood_due', [], {}))
            self.assertEqual((len(self.asked), self.pauses.call_count), (7, 3))  # Four reads and three more tries.

    def test_a_request_gives_up_after_four_tries(self):
        self.failures = [RemoteDisconnected('closed')]*4
        with self.assertRaises(URLError):
            tool.request('https://relay.test/v1/muse/x')
        self.assertEqual((len(self.asked), self.pauses.call_count), (4, 3))
        self.failures = [RemoteDisconnected('closed')]
        with self.assertRaises(URLError):
            tool.request('https://relay.test/v1/muse/y')  # The relay is silent in this run, so one try is enough.
        self.assertEqual(len(self.asked), 5)
        self.failures = [RemoteDisconnected('closed')]
        tool.request('https://other.test/v1/muse/x')
        self.assertEqual(len(self.asked), 7)

    def test_a_write_that_the_relay_knows_again_is_repeated_unchanged(self):
        for method, body in (('POST', dict(requestId='a1', text='hi')), ('PUT', None)):
            self.failures, self.asked, self.bodies = [RemoteDisconnected('closed'), self.http(502)], [], []
            tool.request('https://relay.test/v1/muse/x', method, body)
            self.assertEqual(self.asked, [(method, '/x')]*3)
            self.assertEqual(self.bodies, [None if body is None else json.dumps(body).encode()]*3)

    def test_a_refusal_a_timeout_and_a_link_are_not_tried_again(self):
        write = dict(requestId='a1')
        for method, body, failure in (('GET', None, self.http(403)), ('GET', None, TimeoutError('timed out')),
                                      ('GET', None, URLError(TimeoutError('timed out'))), ('POST', write, self.http(409)),
                                      ('POST', write, TimeoutError('timed out')), ('POST', dict(code='123456'), URLError('reset'))):
            tool.SILENT.clear()
            self.failures, self.asked = [failure], []
            with self.assertRaises(URLError):
                tool.request('https://relay.test/v1/muse/x', method, body)
            self.assertEqual(len(self.asked), 1)
        self.pauses.assert_not_called()

    def test_turn_says_why_the_relay_could_not_be_read(self):
        for failure, expected in ((lambda: self.http(403), dict(error='http_403', status=403)),
                                  (lambda: self.http(500, b'{"error":"internal"}'), dict(error='internal', status=500)),
                                  (lambda: URLError('Tunnel connection failed: 403 Forbidden'),
                                   dict(error='network', detail='Tunnel connection failed: 403 Forbidden')),
                                  (lambda: TimeoutError('timed out'), dict(error='network', detail='timed out'))):
            self.always(failure)
            for op in ('turn', 'observe'):
                seen = tool.route([op])
                self.assertEqual((seen['next'], seen['why'], seen['unavailable'], seen['problems']),
                                 ('wait', 'face_unavailable', ['wink'], dict(wink=expected)))
        self.assertIn('says nothing about the watch', tool.route(['turn'])['steps'][0])

    def test_an_error_of_the_tool_is_not_blamed_on_the_relay(self):
        faces = tool.Faces()
        faces.look()
        with patch.object(faces.kits['wink'], 'run', side_effect=KeyError('mood')):
            seen = faces.collect('turn')
        self.assertEqual((seen['next'], seen['why'], seen['problems']['wink']),
                         ('wait', 'tool_error', dict(error='tool_error', detail="KeyError: 'mood'")))
        self.assertIn('This tool failed', seen['steps'][0])


if __name__ == '__main__':
    unittest.main()
