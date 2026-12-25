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


class SealTests(unittest.TestCase):
    """What leaves this process, by what the relay knows about the watch."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(tool.Path, 'home', return_value=Path(folder.name)))
        self.watch, self.sent, self.state, self.token, self.trouble = tool.new_private(), [], {}, 't'*43, None
        self.linked = {}
        self.client = tool.face_client(tool.HOME_ENTRY)
        self.client.KEY.parent.mkdir(parents=True)
        self.enterContext(patch.object(tool, 'request', side_effect=self.relay))
        self.enterContext(patch.object(tool.sys, 'stdin', io.StringIO('123456')))
        self.client.main(['pair'])

    def relay(self, url, method='GET', body=None, token=None):
        path = url.split('/v1/muse')[1]
        if path == '/link':
            self.key = body['key']
            return dict(agentToken=self.token, **self.linked)
        if method == 'POST' and self.trouble:
            raise HTTPError(url, self.trouble, '', {}, io.BytesIO())
        if method == 'POST':
            self.sent.append((path, body))
        return dict(self.state) if path == '/interactions/express' else {}

    def say(self, name):
        return self.client.call('/interactions', 'POST', dict(requestId=name, text='secret'))

    def test_words_wait_for_the_key_and_go_out_sealed_once(self):
        self.state = dict(watchCalled=False)
        self.assertEqual((self.say('a'), self.say('b')), (dict(held=True),)*2)
        self.client.call('/interactions/express', 'POST', dict(requestId='m', action='rest'))
        self.assertEqual([path for path, _ in self.sent], ['/interactions/express'])  # A mood has no words.
        self.assertTrue(self.client.call('/interactions/context')['lastMessage']['open'])
        self.sent.clear()
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        for _ in range(2):
            self.client.call('/interactions/express')
        (path, body), = self.sent
        mine = tool.public_of(self.watch)
        self.assertEqual(tool.unseal(tool.agree(self.watch, mine, self.key, self.key), body['text']), dict(text='secret'))
        self.assertNotIn('lastMessage', self.client.call('/interactions/context'))
        # A relay that names another key later does not get the words.
        keys = self.kept()['keys']
        self.state['watchKey'] = tool.public_of(tool.new_private())
        self.client.call('/interactions/express')
        self.assertEqual(self.kept()['keys'], keys)

    def kept(self):
        path, = self.client.HOME.glob('seal-*.json')
        return json.loads(path.read_text())

    def pair_again(self):
        self.token = 'u'*43
        with patch.object(tool.sys, 'stdin', io.StringIO('654321')), patch.object(tool, 'print', create=True):
            self.client.main(['pair'])

    def scan(self, key, letters=None):
        """Pair with the QR code of this watch while the relay names `key` for it."""
        self.token, self.linked = 'v'*43, dict(watchKey=key) if key else {}
        letters = letters or tool.print_of(tool.public_of(self.watch))
        with patch.object(tool.sys, 'stdin', io.StringIO('123456-'+letters)), patch.object(tool, 'print', create=True):
            self.client.main(['pair'])

    def test_a_scan_pairs_only_with_the_key_of_that_watch(self):
        mine, other = tool.public_of(self.watch), tool.public_of(tool.new_private())
        old = self.client.KEY.read_text()
        for key, letters in ((other, None), (mine, 'A'*12)):
            with self.assertRaisesRegex(ValueError, 'does not fit'):
                self.scan(key, letters)
            self.assertEqual((self.client.KEY.read_text(), 'private' in self.kept()), (old, True))
        self.scan(mine)
        self.assertIn('keys', self.kept())

    def test_a_key_swapped_after_the_scan_ends_the_pairing(self):
        for state in (dict(watchKey=tool.public_of(tool.new_private())), {}):  # Another key, or none at all.
            self.scan(None)
            self.state = dict(watchCalled=False)
            self.assertEqual(self.say('a'), dict(held=True))
            self.state = dict(watchCalled=True, **state)
            for _ in range(2):
                with self.assertRaises(HTTPError) as refusal:
                    self.client.call('/interactions/express')
                self.assertEqual(refusal.exception.code, 401)
            with self.assertRaises(HTTPError):
                self.say('b')
            kept = self.kept()
            self.assertEqual((self.sent, kept.pop('held')['body']['requestId'], kept), ([], 'a', dict(refused=True)))
        self.scan(None)  # What waited goes with the pairing that works.
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        self.client.call('/interactions/express')
        (_, body), = self.sent
        mine = tool.public_of(self.watch)
        self.assertEqual(tool.unseal(tool.agree(self.watch, mine, self.key, self.key), body['text']), dict(text='secret'))

    def test_a_message_that_waits_survives_trouble_and_another_code(self):
        self.state = dict(watchCalled=False)
        self.say('a')
        self.pair_again()  # The digits ran out before the watch came.
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        for code in (503, 429, 408, 425, 302):
            self.trouble = code
            self.client.call('/interactions/express')
            self.assertIn('held', self.kept())
        self.trouble = None
        self.client.call('/interactions/express')
        (_, body), = self.sent
        self.assertTrue(tool.is_sealed(body['text']))
        self.assertNotIn('held', self.kept())
        self.state = dict(watchCalled=False)
        self.pair_again()
        self.say('old')
        self.trouble, self.state = 422, dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        self.client.call('/interactions/express')  # Refused for good.
        self.assertNotIn('held', self.kept())

    def test_a_watch_that_paired_anew_reads_the_first_line(self):
        """Old keys are left on both sides. Neither may seal or open with them."""
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        self.client.call('/interactions/express')
        self.say('a')
        old = self.kept()['keys']
        self.watch = tool.new_private()
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        self.pair_again()
        self.client.call('/interactions/express')
        self.say('b')
        self.assertNotEqual(self.kept()['keys'], old)
        mine = tool.public_of(self.watch)
        self.assertEqual(tool.unseal(tool.agree(self.watch, mine, self.key, self.key), self.sent[-1][1]['text']), dict(text='secret'))

    def test_half_a_new_pairing_leaves_the_old_one_encrypted(self):
        self.state = dict(watchCalled=True, watchKey=tool.public_of(self.watch))
        self.client.call('/interactions/express')
        write = tool.write_file

        def crash(path, text):
            if path == self.client.KEY:
                raise KeyboardInterrupt
            write(path, text)
        with patch.object(tool, 'write_file', side_effect=crash), self.assertRaises(KeyboardInterrupt):
            self.pair_again()
        self.assertTrue(self.client.encrypted())
        self.say('a')
        self.assertTrue(tool.is_sealed(self.sent[-1][1]['text']))

    def test_lines_for_later_wait_for_the_key_too(self):
        self.state = dict(watchCalled=False)
        self.assertEqual(self.client.call('/interactions', 'POST', dict(requestId='a', later=[dict(after=5400, text='secret')])), dict(held=True))
        self.assertEqual(self.sent, [])

    def test_a_watch_or_a_relay_without_keys_gets_plain_words(self):
        for state in (dict(watchCalled=True), dict(level=1)):
            with self.subTest(state=state):
                self.sent.clear()
                self.state = state
                self.say('a')
                self.assertEqual(self.sent, [('/interactions', dict(requestId='a', text='secret'))])
                self.assertFalse(self.client.encrypted())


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
            self.assertEqual((len(self.asked), self.pauses.call_count), (8, 3))  # Five reads and three more tries.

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

    def test_the_hook_waits_while_someone_else_is_up(self):
        now = int(tool.time.time())
        def after(seconds):
            nonlocal now
            now += seconds
            return (tool.route(['hook']) or {}).get('wake', [])
        with patch.object(tool.time, 'time', side_effect=lambda: now):
            due = ['wink:check_due', 'wink:mood_due']
            # Muse hears at once what is due, also right after its computer has slept.
            self.assertEqual([after(0), after(60), after(3600)], [due, [], due])
            # Someone else, such as the schedule, has looked first. The hook gives them time to act.
            now += 3600
            tool.route(['turn'])
            self.assertEqual([after(1), after(60), after(58), after(1)], [[], [], [], ['wink:mood_due']])

    def test_every_face_hears_of_the_latest_note(self):
        noted = tool.Faces().kits['wink'].client.noted
        self.assertEqual(noted(), [])
        tool.write_file(tool.ROOT/'facts.jsonl', ''.join(json.dumps(dict(at=at, text='跑完了'))+'\n' for at in (100, 300, 200)))
        self.assertEqual(noted(), [100, 300, 200])
        # A turn shows the latest dozen. A chat that goes on for longer must not push out the first one that is due.
        tool.write_file(tool.ROOT/'facts.jsonl', ''.join(json.dumps(dict(at=at, text='跑完了'))+'\n' for at in range(1000, 1200, 9)))
        self.assertEqual(noted()[0], 1000)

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

    def write(self, op, **fields):
        with patch.object(tool.sys, 'stdin', io.StringIO(json.dumps(dict(dict(requestId='b', text='嗨', mood='teasing'), **fields)))):
            return tool.route([op])

    def test_jokes_and_a_story_stay_on_this_computer(self):
        self.failures = lambda path: b'{"id":"'+b'c'*32+b'"}' if self.asked[-1][0] == 'POST' else None
        self.assertEqual({k: v for k, v in tool.route(['turn'])['bond'].items() if k != 'how'}, dict(jokes=[], arc=None))
        for joke in ('一', '二', '三', '一', '四'):
            self.write('say', bond=dict(joke=joke))
        story = dict(topic='他把番茄種活了沒', next='問它冒芽了沒')
        self.write('ask', choices=['活', '枯'], bond=dict(arc=story))
        bond = tool.route(['turn'])['bond']
        self.assertEqual((bond['jokes'], bond['arc']), (['三', '一', '四'], dict(story, hoursLeft=48)))
        posted = b''.join(body or b'' for body in self.bodies).decode()
        self.assertFalse([word for word in ('bond', 'joke', '番茄', '冒芽') if word in posted or json.dumps(word)[1:-1] in posted])
        self.asked.clear()
        for bad in ({}, None, 'joke', dict(joke=''), dict(joke='x'*41), dict(arc=dict(next='x')), dict(arc=dict(topic='x', step=1)), dict(arc=dict(topic='x', out='算了')), dict(joke='x', mood=1)):
            with self.assertRaises(ValueError, msg=bad):
                self.write('say', bond=bad)
        self.assertEqual(self.asked, [])
        self.write('ask', choices=['活', '翻篇吧'], bond=dict(arc=dict(story, out='翻篇吧')))
        self.assertEqual(tool.shared_bond()['arc']['out'], '翻篇吧')
        self.write('say', bond=dict(arc=None))
        self.assertIsNone(tool.route(['turn'])['bond']['arc'])
        with patch.object(tool, 'keep_bond', side_effect=OSError('full')):
            self.assertEqual(self.write('say', bond=dict(joke='五'))['status'], 'accepted')

    def test_a_story_ends_with_the_choice_that_drops_it(self):
        now = int(tool.time.time())
        for answer, over in (('有', False), ('翻篇吧', True)):
            tool.write_file(Path(tool.Path.home())/'.config'/'pacepal-wink'/'history.jsonl', json.dumps(
                dict(id='q', at=now-60, text='冒芽了沒', choices=['有', '翻篇吧'], shown=True, open=False, answer=answer))+'\n')
            tool.write_file(tool.ROOT/'bond.json', json.dumps(dict(jokes=[], arc=dict(topic='番茄', out='翻篇吧', since=now-60, last=['wink', 'q']))))
            bond = tool.route(['turn'])['bond']
            self.assertEqual(bond['arc'] is None, over)
            self.assertEqual('drops it' in bond.get('ended', {}).get('why', ''), over)

    def test_a_story_ends_when_nobody_answers_or_after_two_days(self):
        now = int(tool.time.time())
        history = Path(tool.Path.home())/'.config'/'pacepal-wink'/'history.jsonl'
        asked = dict(id='q', at=now-3600, text='冒芽了沒', choices=['有', '沒'], shown=True, open=False)
        for row, since, ended in ((dict(asked, open=True), 60, None), (dict(asked, shown=False), 60, None), (dict(asked, answer='有'), 60, None),
                                  ({k: v for k, v in asked.items() if k != 'choices'}, 60, None),
                                  (asked, 60, 'did not tap'), (dict(asked, answer='有'), tool.ARC_LASTS, 'Two days')):
            tool.write_file(history, json.dumps(row)+'\n')
            tool.write_file(tool.ROOT/'bond.json', json.dumps(dict(jokes=['一'], arc=dict(topic='番茄', since=now-since, last=['wink', 'q']))))
            bond = tool.route(['turn'])['bond']
            self.assertEqual((bond['jokes'], bond['arc'] is None), (['一'], ended is not None), row)
            if ended:
                self.assertIn(ended, bond['ended']['why'])
                self.assertNotIn('ended', tool.route(['turn'])['bond'])
        for broken in ('[]', '{"jokes": 3, "arc": {"topic": 1}}', 'x', '{"arc": {"topic": "a", "since": 9999999999, "last": [[], "q"]}}',
                       '{"arc": {"topic": "a", "next": 3, "since": 9999999999, "last": ["wink", "q"]}}'):
            tool.write_file(tool.ROOT/'bond.json', broken)
            self.assertEqual({k: v for k, v in tool.route(['turn'])['bond'].items() if k != 'how'}, dict(jokes=[], arc=None))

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
