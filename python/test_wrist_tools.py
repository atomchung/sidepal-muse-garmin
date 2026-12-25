"""Tool tests against a fake client and relay: no network, watch or simulator."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.message import Message
from io import BytesIO
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

fake = types.ModuleType('wink_muse')
fake.REF, fake.BASE = 'wink-main', 'https://test.invalid/v1/muse'
fake.main = lambda args: None
sys.modules.setdefault('wink_muse', fake)
import wrist_tools as kit  # noqa: E402
from wrist_core import WINK  # noqa: E402

ID = 'a'*32
TZ8 = timezone(timedelta(hours=8))


def at(hour, minute=0):
    return int(datetime(2026, 12, 21, hour, minute, tzinfo=TZ8).timestamp())


def mood(ends, began=None):
    return dict(action='rest', expression='sleepy', expiresAt=ends, startedAt=began)


def refusal(status, body, retry=None):
    headers = Message()
    if retry is not None:
        headers['Retry-After'] = str(retry)
    return HTTPError('https://test.invalid', status, 'refused', headers, BytesIO(json.dumps(body).encode()))


class Relay:
    """Answers the routes the tool uses and records every call."""
    def __init__(self):
        self.state = dict(now=at(14), busy=False, lastMessage=dict(at=at(13, 55), shown=True, open=False), lastQuestion=None)
        self.results = []
        self.messages = []
        self.caps = dict(canBranch=True, canReact=True, level=kit.LEVEL, performance=mood(at(23, 59)))
        self.sent = []
        self.refuse = None
        self.calls = []

    def __call__(self, path, method='GET', body=None, auth=True):
        self.calls.append((method, path))
        if path.startswith('/interactions/context'):
            return dict(self.state)
        if path.startswith('/interactions/results'):
            return dict(results=list(self.results))
        if path.startswith('/interactions/history'):
            return dict(messages=list(self.messages))
        if path == '/interactions/express' and method == 'GET':
            return dict(self.caps)
        if method == 'POST':
            if self.refuse:
                raise self.refuse
            self.sent.append(body)
            return dict(id=ID, expiresAt=self.state['now']+1800)
        if method == 'PUT' and path.endswith('/ack'):
            return dict(acknowledged=True)
        raise AssertionError(path)


class ToolTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))/'.config'/'pacepal-wink'
        home.mkdir(parents=True)
        (home/'agent').write_text('token')
        self.relay = Relay()
        for name, value in dict(REF='wink-main', HOME=home, KEY=home/'agent', call=self.relay).items():
            self.enterContext(patch.object(kit.client, name, value, create=True))
        kit.looked()

    def journal(self):
        return kit.recent(0)

    def test_turn_offers_what_the_face_can_show(self):
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], turn['target']), ('ready', 'ready', 'Wink'))
        self.assertEqual(set(turn['options']), {'say', 'ask', 'act', 'ask_with_follow_up', 'mood', 'scenes'})
        self.assertIn('skip', turn['steps'][0])
        self.assertIsNone(turn['required'])
        for name in ('say', 'ask', 'ask_with_follow_up'):
            self.assertIn('laugh', turn['options'][name]['json']['expression'], name)
        for name, item in turn['options'].items():
            with self.assertRaises(ValueError, msg=name):
                kit.writes(item['run'], item['json'])
        self.relay.caps = dict(level=kit.LEVEL, performance=mood(at(23, 59)))
        self.assertEqual(set(kit.run('turn')['options']), {'say', 'ask', 'act', 'mood', 'scenes'})

    def test_a_missing_or_ending_mood_comes_first(self):
        plan = dict(requestId='m', action='rest', expression='sleepy', duration=kit.MOOD_MINIMUM)
        for performance in (None, mood(at(14, 10)), mood(at(13))):
            self.relay.caps['performance'] = performance
            turn = kit.run('turn')
            self.assertEqual((turn['next'], turn['why'], turn['required']), ('perform', 'mood_due', 'mood'))
            self.assertEqual(set(turn['options']), {'mood', 'scenes', 'say', 'ask', 'ask_with_follow_up'})
            self.assertTrue(all(turn['options'][name]['json']['mood'] == '<vibe>' for name in ('say', 'ask', 'ask_with_follow_up')))
            for op, fields in (('skip', dict(reason='quiet')), ('say', dict(requestId='s', text='hi')),
                               ('say', dict(plan, text='hi')),
                               ('say', dict(requestId='s', text='hi', mood=dict(vibe='teasing', duration=kit.MOOD_MINIMUM-1))),
                               ('act', dict(requestId='g', gesture='tease')), ('act', dict(plan, duration=kit.MOOD_MINIMUM-1)),
                               ('act', dict(requestId='t', stages=[dict(action='rest', expression='blank', duration=60)]))):
                with self.assertRaises(kit.Refused, msg=op) as caught:
                    kit.run(op, fields)
                info = kit.explain(caught.exception)
                self.assertEqual(info['error'], 'mood_due')
                self.assertIn('options.mood', info['next'])
        self.assertFalse([c for c in self.relay.calls if c[0] == 'POST'])
        self.assertEqual(self.journal(), [])
        self.assertEqual(kit.run('act', plan)['status'], 'accepted')
        self.relay.caps['performance'] = mood(at(14, 26))
        self.assertEqual(kit.run('turn')['next'], 'ready')
        self.assertTrue(kit.run('skip', dict(reason='enough'))['recorded'])

    def test_one_command_brings_the_mood_and_the_line(self):
        self.relay.caps['performance'], self.relay.state['lastMessage']['at'] = None, at(13)
        turn = kit.run('turn')
        self.assertEqual((turn['why'], turn['required']), ('mood_due', 'mood'))
        self.assertIn('say or ask with "mood"', turn['steps'][1])
        line = dict(requestId='both', turn=turn['options']['say']['json']['turn'], text='你終於來了', expression='eyeroll')
        self.assertEqual(kit.run('say', dict(line, mood='sulking'))['requestId'], 'both')
        mood_sent, said = self.relay.sent
        self.assertEqual([path for method, path in self.relay.calls if method == 'POST'], ['/interactions/express', '/interactions'])
        self.assertEqual((mood_sent['requestId'], len(mood_sent['hold'])), ('mood-both', 3))
        self.assertEqual(mood_sent['stages'], [dict(action='retreat', expression='grumpy', duration=5400), dict(action='approach', expression='raise_brow', duration=5400),
                                               dict(action='rest', expression='resigned', duration=10800)])
        self.assertEqual((said['text'], said['expression']), ('你終於來了', 'eyeroll'))
        self.assertFalse({'mood', 'vibe', 'turn'} & {*mood_sent, *said})
        self.assertEqual([(row['op'], row.get('vibe')) for row in self.journal()], [('act', 'sulking'), ('say', None)])
        # The next ones are other vibes, though Muse may still choose the same.
        for n, name in enumerate(('teasing', 'curious', 'curious', 'sulking')):
            offered = kit.run('turn')['options']['mood']
            self.assertEqual({'sulking', 'teasing', 'curious'}-offered['vibes'].keys(), {'sulking', *('teasing', 'curious')[:n]})
            self.assertNotIn('sulking', offered['json']['vibe'])
            kit.run('act', dict(requestId='next'+str(n), vibe=name))
        kit.run('act', dict(requestId='plan', stages=[dict(vibe='cheering', duration=3600), dict(vibe='dozing', duration=16200)]))
        self.assertEqual({*kit.VIBES['wink-main']}-kit.run('turn')['options']['mood']['vibes'].keys(), {'cheering', 'sulking', 'curious'})
        # A command that is wrong anywhere sends nothing.
        self.relay.sent.clear()
        for bad in (dict(mood='furious'), dict(mood=dict(expression='smile')), dict(mood=dict(vibe='teasing', text='hi')), dict(mood='<vibe>'),
                    dict(mood=dict(vibe='teasing', requestId='x')), dict(mood='teasing', text='x'*99), dict(mood=None), dict(mood=['teasing'])):
            with self.assertRaises(ValueError, msg=bad):
                kit.run('say', dict(line, **bad))
        with self.assertRaises(ValueError):
            kit.run('act', dict(requestId='a', vibe='teasing', mood='sulking'))
        self.assertEqual(self.relay.sent, [])

    def test_a_follow_up_that_stays_silent_on_both_sides_is_none(self):
        ask = dict(requestId='q', text='要不要', choices=['好', '不要'], replies=['好喔', None], reactions=[None, None])
        later = [dict(after=3600, text='那個', choices=['有', '沒'], replies=[None, None])]
        body = kit.build('ask', dict(ask, later=later))[1]
        self.assertEqual((body['replies'], 'reactions' in body, 'replies' in body['later'][0]), (['好喔', None], False, False))
        self.assertIn('celebrate', kit.run('turn')['options']['ask_with_follow_up']['json']['reactions'][0])
        for bad in (['laugh', None], [None], 'greet'):
            with self.assertRaises(ValueError) as caught:
                kit.build('ask', dict(ask, reactions=bad))
            self.assertIn('gesture', kit.explain(caught.exception)['next'])

    def test_a_mood_that_arrived_before_does_not_hold_up_the_line(self):
        line = dict(requestId='q', text='嗨', mood='chilling')
        taken = {'/interactions/express'}

        def call(path, method='GET', *rest):
            if method == 'POST' and path in taken:
                raise refusal(409, dict(error='request_id_conflict'))
            return self.relay(path, method, *rest)
        with patch.object(kit.client, 'call', call):
            self.assertEqual(kit.run('say', line)['requestId'], 'q')
            self.assertEqual([body['requestId'] for body in self.relay.sent], ['q'])
            self.assertEqual([row['op'] for row in self.journal()], ['say'])
            with self.assertRaises(kit.Refused):  # A mood that comes alone is told.
                kit.run('act', dict(requestId='q', vibe='chilling'))
            taken = {'/interactions'}
            with self.assertRaises(kit.Refused):
                kit.run('say', line)
            # The name of the mood is taken by another one: that is no earlier try.
            taken = set()
            kit.run('act', dict(requestId='mood-x', vibe='teasing'))
            taken, self.relay.sent = {'/interactions/express'}, []
            with self.assertRaises(kit.Refused) as caught:
                kit.run('say', dict(line, requestId='x'))
            self.assertEqual((caught.exception.info['error'], self.relay.sent), ('request_id_conflict', []))
            kit.run('say', dict(line, requestId='x', mood='teasing'))

    def test_the_faces_of_the_last_lines_are_not_offered(self):
        for n, face in enumerate(('smile', 'wink', 'smile', 'laugh', 'eyeroll')):
            kit.run('say', dict(requestId='f'+str(n), text='嗨', expression=face))
        kit.run('act', dict(requestId='m', action='rest', expression='sleepy', duration=kit.MOOD_MINIMUM))
        self.relay.caps['performance'] = None
        options = kit.run('turn')['options']
        left_out = {'smile', 'laugh', 'eyeroll'}
        for name in ('say', 'ask', 'ask_with_follow_up'):
            offered = options[name]['json']['expression'].strip('<>').removeprefix('one of: ').split(', ')
            self.assertEqual({*kit.abilities(kit.LEVEL)['expressions']}-{*offered}, left_out)
        self.assertIn('smile', options['mood']['own']['json']['expression'])  # A mood may still take any.
        kit.run('say', dict(requestId='anyway', text='嗨', expression='smile', mood='teasing'))

    def test_a_vibe_is_a_mood_that_muse_may_change(self):
        def sent(op='act', **fields):
            return kit.writes(op, dict(requestId='v', **fields))[0][3]
        for level in range(kit.LEVEL+1):
            ready = kit.vibes(kit.abilities(level))
            self.assertEqual({sum(stage['duration'] for stage in one['stages']) for one in ready.values()}, {21600}, level)
            self.assertGreaterEqual(len(ready), 8)
        self.assertGreaterEqual(21600, kit.MOOD_MINIMUM)  # Each of them is long enough for a mood that is due.
        self.assertEqual(ready.keys(), kit.VIBES['wink-main'].keys())
        self.assertEqual(kit.vibes(kit.abilities(1))['chilling']['stages'],  # Without the pose that an older watch cannot draw.
                         [dict(action='idle', expression='smile', duration=5400), dict(action='rest', expression='sleepy', duration=16200)])
        changed = sent(vibe='teasing', expression='laugh', look='pool', hold=[dict(action='play', expression='smile')])
        self.assertEqual([(s['action'], s['expression'], s.get('look')) for s in changed['stages']],
                         [('approach', 'laugh', 'pool'), ('play', 'wink', None), ('idle', 'smile', None)])
        self.assertEqual((len(changed['hold']), changed.keys()&{'vibe', 'look', 'expression'}), (1, set()))
        own = sent(vibe='teasing', expression='laugh', look='pool', duration=3600, hold=[dict(action='play', expression='smile')])
        self.assertEqual((own['action'], own['expression'], own['look'], own['duration'], len(own['hold'])), ('approach', 'laugh', 'pool', 3600, 1))
        day = sent(stages=[dict(vibe='curious', duration=5400), dict(vibe='dozing', duration=16200, look='night'),
                           dict(action='rest', expression='blank', duration=60)])
        self.assertEqual([(s['action'], s['expression'], s['duration']) for s in day['stages']],
                         [('seek', 'surprised', 5400), ('rest', 'sleepy', 16200), ('rest', 'blank', 60)])
        self.assertEqual((day['stages'][1]['look'], day['hold'][0]), ('night', dict(action='approach', expression='raise_brow')))
        self.assertNotIn('hold', sent(stages=[dict(action='rest', expression='blank', duration=60), dict(vibe='teasing', duration=60)]))
        for bad in (dict(vibe='teasing', stages=[dict(vibe='curious', duration=60)]), dict(stages=[dict(vibe='curious')]),
                    dict(vibe=['teasing']), dict(vibe='teasing', gesture='tease')):
            with self.assertRaises(ValueError, msg=bad):
                sent(**bad)
        # An older watch gets the vibes it can draw, with the answers it can draw.
        self.relay.caps['level'] = 1
        offered = kit.run('turn')['options']['mood']['vibes']
        self.assertNotIn('playing_dead', offered)
        kit.run('act', dict(requestId='old', vibe='chilling'))
        self.assertEqual(self.relay.sent[-1]['hold'], [dict(action='seek', expression='smile'), dict(action='play', expression='wink')])
        with self.assertRaises(ValueError) as caught:
            kit.run('act', dict(requestId='dead', vibe='playing_dead'))
        info = kit.explain(caught.exception)
        self.assertEqual((info['error'], 'playing_dead' in info['allowed'], 'teasing' in info['allowed']), ('unsupported_vibe', False, True))

    def test_two_long_enough_stages_satisfy_the_mood(self):
        self.relay.caps['performance'] = None
        stages = [dict(action='seek', expression='raise_brow', duration=2700), dict(action='rest', expression='blank', duration=kit.MOOD_MINIMUM-2700)]
        self.assertEqual(kit.run('act', dict(requestId='st', stages=stages))['status'], 'accepted')

    def test_more_travels_with_a_message_only(self):
        say=dict(requestId='more',text='先別急著回。',more='他那封信是昨晚寫的，語氣重是因為趕車。明早再回，你會少打兩段。',expression='deadpan')
        route,body=kit.build('say',say)
        self.assertEqual((route,body['more']),('/interactions',say['more']))
        self.assertEqual(kit.build('ask',dict(say,choices=['好','不要']))[1]['more'],say['more'])
        for op,bad in (('say',dict(say,more='字'*91)),('say',dict(say,more='')),('say',dict(say,duration=3600)),
                       ('act',dict(requestId='m',action='idle',more='只有這段'))):
            with self.assertRaises(ValueError):
                kit.build(op,bad)
        offered=kit.options(dict(replies=True,reactions=True))
        self.assertTrue(all('90' in offered[k]['more'] and 'more' not in offered[k]['json'] for k in ('say','ask','ask_with_follow_up')))
        self.assertNotIn('more',offered['act'])

    def test_a_line_has_no_choices_and_a_question_two(self):
        options = kit.run('turn')['options']
        self.assertNotIn('choices', options['say']['json'])
        self.assertEqual(len(options['ask']['json']['choices']), 2)
        line = dict(requestId='b', text='我找到一個東西。', expression='wink')
        for op, choices in (('say', ['說來聽聽']), ('say', ['好', '不要']), ('ask', ['說來聽聽']), ('ask', []),
                            ('ask', ['好', '好']), ('ask', ['A', 'a']), ('ask', ['A', 'B', 'C']), ('ask', '好')):
            with self.assertRaises(ValueError, msg=(op, choices)) as caught:
                kit.run(op, dict(line, choices=choices))
            told = kit.explain(caught.exception)
            self.assertEqual(told['error'], 'invalid_choices')
            self.assertIn('no single button', told['next'])
        with self.assertRaises(ValueError):
            kit.run('ask', line)
        self.assertEqual(kit.run('say', line)['status'], 'accepted')

    def test_a_look_goes_with_a_mood_only(self):
        turn = kit.run('turn')
        self.assertEqual(set(turn['options']['mood']['look']['choices']), {'day', 'eve', 'night', 'vinyl', 'pool'})
        self.assertNotIn('look', turn['options']['mood']['json'])
        self.assertTrue(turn['watch']['look'].startswith('auto'))
        plan = dict(requestId='l', action='idle', expression='grumpy', duration=3600, look='vinyl')
        self.assertEqual(kit.build('act', plan)[1]['look'], 'vinyl')
        stage = dict(action='rest', expression='blank', duration=3600)
        kit.build('act', dict(requestId='t', stages=[dict(stage, look='pool'), stage]))
        for bad in (dict(plan, look='lava'), dict(plan, look=None), dict(plan, look=['vinyl']),
                    dict(requestId='l', action='idle', expression='smile', look='vinyl'),
                    dict(requestId='t', stages=[dict(stage, look='lava')])):
            with self.assertRaises(ValueError, msg=bad):
                kit.build('act', bad)
        kit.run('act', plan)
        self.assertEqual(self.journal()[-1]['look'], 'vinyl')
        self.relay.caps['performance'] = dict(mood(at(23)), look='vinyl')
        self.assertEqual(kit.run('turn')['watch']['look'], 'vinyl')

    def test_what_the_user_did_with_the_character(self):
        self.assertNotIn('played', kit.run('turn')['watch'])
        self.relay.caps['played'] = dict(pokes=3, feeds=0, calls=1, saw=['crab'], at=at(13, 50))
        turn = kit.run('turn')
        told = turn['watch']['played']
        self.assertEqual((told['new'], list(told['saw']), told['minutesAgo']), (dict(pokes=3, calls=1, saw=['crab']), ['crab'], 10))
        self.assertTrue(any('watch.played' in step for step in turn['steps']))
        kit.run('say', dict(requestId='s', text='你剛一直戳我', expression='eyeroll'))
        self.assertNotIn('new', kit.run('turn')['watch']['played'])
        self.relay.caps['played']['pokes'] = 5
        self.relay.caps['played'].update(saw=['crab', 'whale'], at=at(13, 55))
        self.assertEqual(kit.run('turn')['watch']['played']['new'], dict(pokes=2, saw=['whale']))
        self.relay.caps['played'].update(pokes=1, calls=0)  # The next day.
        self.assertEqual(kit.run('turn')['watch']['played']['new'], dict(pokes=1, saw=['crab', 'whale']))
        # The crab passes a second time on the day that Muse wrote: only the time of the report changes.
        self.relay.caps['played'] = same = dict(pokes=3, feeds=0, calls=1, saw=['crab'], at=at(13, 59))
        self.assertNotIn('new', kit.run('turn')['watch']['played'])
        same['at'] = at(13, 50)+86400  # A whole day later, by chance with the same counts.
        self.assertEqual(kit.run('turn')['watch']['played']['new'], dict(pokes=3, calls=1, saw=['crab']))
        # With the user's time zone, midnight decides, also when there is more of everything than on the day before.
        kit.save_settings(dict(timezone='+08:00'))
        same.update(pokes=5, at=at(23, 59))
        self.assertEqual(kit.run('turn')['watch']['played']['new'], dict(pokes=2))
        same['at'] = at(23, 59)+120
        self.assertEqual(kit.run('turn')['watch']['played']['new'], dict(pokes=5, calls=1, saw=['crab']))

    def test_a_watch_that_does_not_call_after_its_code(self):
        self.relay.caps['watchCalled'] = False
        self.assertNotIn('watch_silent', kit.hook_events())
        with patch.object(kit, 'paired_at', lambda: int(kit.time.time())-kit.NO_CALL):
            self.assertIn('watch_silent', kit.hook_events())
            self.relay.caps['watchCalled'] = True
            self.assertNotIn('watch_silent', kit.hook_events())

    def test_the_scene_the_user_last_saw(self):
        def told():
            turn = kit.run('turn')
            return turn['watch'].get('lastSeen'), any('watch.lastSeen' in step for step in turn['steps'])
        # A watch that does not say where the character is changes nothing.
        self.assertEqual(told(), (None, False))
        for look in (None, dict(name='lava', at=at(13))):
            self.relay.caps['look'] = look
            self.assertEqual(told(), (None, False))
        self.relay.caps['look'] = dict(name='vinyl', at=at(13, 30))
        scene = dict(look='vinyl', what='Spinning record, a cream fish with headphones', minutesAgo=30)
        self.assertEqual(told(), (scene, True))
        # It is not what Muse chose, and a clock that runs ahead is no time in the future.
        self.assertTrue(kit.run('turn')['watch']['look'].startswith('auto'))
        self.relay.caps['look'] = dict(name='vinyl', at=at(15))
        self.assertEqual(told()[0]['minutesAgo'], 0)

    def test_long_presses_belong_to_a_mood(self):
        hold = [dict(action='nuzzle', expression='smile'), dict(action='feed', expression='raise_brow')]
        plan = dict(requestId='h', action='idle', expression='grumpy', duration=3600, hold=hold)
        self.assertEqual(kit.build('act', plan)[1]['hold'], hold)
        stage = dict(action='rest', expression='blank', duration=3600)
        self.assertEqual(kit.build('act', dict(requestId='t', stages=[stage], hold=hold))[1]['hold'], hold)
        kit.build('act', dict(plan, hold=hold[:1]*kit.display_profile(WINK)['toolLimits']['hold']))
        for bad in ([], hold*5, hold[0], [dict(hold[0], duration=3)], [dict(action='idle')], [dict(hold[0], action='fly')], None):
            with self.assertRaises(ValueError, msg=bad):
                kit.build('act', dict(plan, hold=bad))
            with self.assertRaises(ValueError, msg=bad):
                kit.build('act', dict(requestId='t', stages=[stage], hold=bad))
        with self.assertRaises(ValueError):
            kit.build('act', dict(requestId='h', action='idle', hold=hold))
        turn = kit.run('turn')
        self.assertIn('1 to 8', turn['options']['mood']['hold'])
        self.assertEqual(set(turn['options']['mood']['own']['json']['hold'][0]), {'action', 'expression'})
        self.assertEqual(turn['limits']['hold'], 8)
        kit.run('act', plan)
        self.assertEqual(self.journal()[-1]['hold'], hold)

    def test_turn_offers_only_what_this_watch_knows(self):
        shows = kit.run('turn')['watch']['shows']
        self.assertEqual((shows['expressions'], list(shows['actions']), shows['looks']),
                         tuple(list(WINK[k]) for k in ('expressions', 'actions', 'looks')))
        # A watch that never reported a level gets what every face can do.
        del self.relay.caps['level']
        turn = kit.run('turn')
        self.assertEqual((turn['limits']['more'], turn['limits']['hold'], turn['watch']['shows']['looks']), (0, 0, []))
        self.assertEqual(turn['watch']['shows']['expressions'], [name for name in WINK['expressions'] if name not in WINK['since']])
        self.assertNotIn('feed', json.dumps(turn['options']))
        self.assertFalse({'look', 'hold'} & {*turn['options']['mood'], *turn['options']['mood']['json'], *turn['options']['scenes']['json']})
        self.assertNotIn('more', turn['options']['say'])
        plan = dict(requestId='n', action='rest', expression='sleepy', duration=3600)
        for fields, error, allowed in ((dict(plan, action='feed'), 'unsupported_action', 'idle'),
                                       (dict(plan, look='pool'), 'unsupported_look', None),
                                       (dict(plan, hold=[dict(action='idle', expression='smile')]), 'unsupported_hold', None),
                                       (dict(plan, expression='shy'), 'unsupported_expression', 'smile')):
            with self.assertRaises(ValueError) as caught:
                kit.run('act', fields)
            info = kit.explain(caught.exception)
            self.assertEqual(info['error'], error)
            self.assertEqual(info['allowed'][:1] == [] if allowed is None else allowed in info['allowed'], True, info)
        self.assertFalse([c for c in self.relay.calls if c[0] == 'POST'])
        for gesture in kit.run('catalog')['gestures']:
            kit.run('act', dict(requestId=gesture, gesture=gesture))

    def test_a_relay_refusal_passes_the_allowed_names_on(self):
        self.relay.refuse = refusal(422, dict(error='unsupported_look', allowed=['day', 'night']))
        with self.assertRaises(kit.Refused) as caught:
            kit.run('act', dict(requestId='p', action='rest', expression='sleepy', duration=3600, look='pool'))
        info = kit.explain(caught.exception)
        self.assertEqual((info['error'], info['allowed']), ('unsupported_look', ['day', 'night']))
        self.assertIn('allowed', info['next'])

    def test_an_unseen_message_may_stay_or_go(self):
        self.relay.state.update(busy=True, lastMessage=dict(at=at(13, 10), shown=False, open=True))
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], turn['required']), ('ready', 'message_waiting', None))
        self.assertIn('has not been displayed', turn['steps'][0])
        self.assertIs(turn['watch']['lastMessage']['shown'], False)
        self.assertEqual(set(turn['options']), {'say', 'ask', 'ask_with_follow_up', 'mood', 'scenes'})  # A short cue would replace it.
        self.assertTrue(kit.run('skip', dict(reason='等他先看上一句'))['recorded'])
        # The same words go out again under a new requestId.
        for key in ('one', 'two'):
            self.assertEqual(kit.run('ask', dict(requestId=key, text='週報哪天寄？', choices=['今天', '明天'], expression='raise_brow'))['status'], 'accepted')

    def test_results_and_quiet_hours_come_before_the_mood(self):
        self.relay.caps['performance'] = None
        self.relay.results = [dict(id=ID, status='expired')]
        self.assertEqual(kit.run('turn')['next'], 'process_results')
        with self.assertRaises(kit.Refused):
            kit.run('skip', dict(reason='later'))
        self.relay.results = []
        kit.run('settings', dict(quiet='13:00-15:00', timezone='+08:00'))
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], turn['required']), ('wait', 'quiet_hours', None))
        self.assertTrue(kit.run('skip', dict(reason='night'))['recorded'])
        kit.run('settings', {})
        self.relay.state = dict(now=at(14))
        self.assertEqual(kit.run('turn')['why'], 'state_unknown')

    def test_hook_reports_each_event_once_and_repeats_a_due_mood(self):
        self.assertIsNone(kit.run('hook'))
        self.relay.caps['performance'] = None
        self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        self.assertIsNone(kit.run('hook'))
        self.relay.results = [dict(id=ID, status='answered', answer=dict(label='好'))]
        self.assertEqual(kit.run('hook')['wake'], [ID])
        later = kit.time.time() + kit.REMIND_AFTER
        with patch.object(kit.time, 'time', return_value=later):
            self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        self.relay.results = []
        self.relay.caps['performance'] = mood(at(20))
        self.assertIsNone(kit.run('hook'))
        self.relay.caps['performance'] = None
        self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        with patch.object(kit.client, 'call', side_effect=URLError('offline')):
            self.assertIsNone(kit.run('hook'))
        kit.client.KEY.unlink()
        self.assertIsNone(kit.run('hook'))

    def test_events_of_a_face_that_did_not_answer_stay_known(self):
        path = kit.client.HOME/'events.json'
        self.assertEqual(kit.fresh_events(path, ['wink:mood_due', 'lulu:'+ID]), ['wink:mood_due', 'lulu:'+ID])
        self.assertEqual(kit.fresh_events(path, ['lulu:'+ID], ['wink']), [])
        self.assertEqual(kit.fresh_events(path, ['wink:mood_due', 'lulu:'+ID]), [])
        self.assertEqual(kit.fresh_events(path, ['lulu:'+ID]), [])
        self.assertEqual(kit.fresh_events(path, ['wink:mood_due', 'lulu:'+ID]), ['wink:mood_due'])

    def test_what_is_due_is_left_to_whoever_is_up(self):
        path, events = kit.client.HOME/'events.json', ['wink:mood_due', 'wink:'+ID]
        self.assertEqual(kit.fresh_events(path, events, attended=True), ['wink:'+ID])  # An answer never waits.
        self.assertEqual(kit.fresh_events(path, events), ['wink:mood_due'])  # Nobody acted on it.
        with patch.object(kit.time, 'time', return_value=kit.time.time()+kit.REMIND_AFTER):
            self.assertEqual(kit.fresh_events(path, events, attended=True), [])
            self.assertEqual(kit.fresh_events(path, events), ['wink:mood_due'])

    def test_a_new_pairing_inherits_nothing(self):
        self.relay.caps['performance'] = None
        self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        kit.note(dict(op='act', action='wave', requestId='old', id=ID))
        def redeem(args, key='new'):
            self.assertEqual(args, ['pair'])
            if key:
                kit.client.KEY.write_text(key)
            raise URLError('offline')
        with patch.object(kit.client, 'main', side_effect=lambda args: redeem(args, None), create=True):
            with self.assertRaises(SystemExit):
                kit.cli(['pair'])  # The code was not redeemed: the old pairing keeps its history.
        self.assertEqual([row['requestId'] for row in kit.recent() if row['op'] == 'act'], ['old'])
        out = io.StringIO()
        with patch.object(kit.client, 'main', side_effect=redeem, create=True), patch('sys.stdout', out):
            kit.cli(['pair'])  # Redeemed, but the first status read failed.
        self.assertTrue(json.loads(out.getvalue())['paired'])
        self.assertEqual(kit.run('hook')['wake'], ['check_due', 'mood_due'])

    def test_hook_prints_nothing_without_news(self):
        for performance, lines in ((mood(at(23, 59)), 0), (None, 1)):
            self.relay.caps['performance'] = performance
            out = io.StringIO()
            with patch('sys.stdout', out):
                kit.cli(['hook'])
            self.assertEqual(len(out.getvalue().splitlines()), lines)

    def test_placeholders_block_sending(self):
        kit.build('say', dict(requestId='r', text='hi'))
        for fields in (dict(requestId='r', text='<hi>'), dict(requestId='<id>', text='hi'),
                       dict(requestId='r', text='hi', choices=['ok', '<no>'])):
            with self.assertRaises(ValueError) as caught:
                kit.build('ask' if 'choices' in fields else 'say', fields)
            self.assertIn('placeholder', str(caught.exception))

    def test_a_filled_template_sends_and_is_journaled(self):
        mood = dict(requestId='mood-1', action='rest', expression='sleepy', duration=3600)
        self.assertEqual(kit.run('act', mood)['status'], 'accepted')
        entry = self.journal()[-1]
        self.assertEqual((entry['op'], entry['id'], entry['duration'], entry['target']), ('act', ID, 3600, 'Wink'))
        self.assertIn(('POST', '/interactions/express'), self.relay.calls)

    def test_results_are_journaled_once_and_acked(self):
        self.relay.results = [dict(id=ID, status='answered', answer=dict(label='好'))]
        for _ in range(2):
            turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why']), ('process_results', 'results_pending'))
        self.assertEqual([e['label'] for e in self.journal() if e['op'] == 'result'], ['好'])
        kit.run('ack', item=ID)
        self.assertEqual(self.journal()[-1]['op'], 'ack')
        self.assertEqual(turn['recent'][-1]['op'], 'result')

    def test_an_answer_may_follow_when_a_question_has_run_out(self):
        self.relay.results = [dict(id=ID, status='expired')]
        for _ in range(2):
            kit.run('turn')
        self.relay.results = [dict(id=ID, status='answered', answer=dict(index=0, label='好'))]
        for _ in range(2):
            kit.run('turn')
        self.assertEqual([(e['status'], e['label']) for e in self.journal() if e['op'] == 'result'], [('expired', None), ('answered', '好')])

    def test_a_question_that_ran_out_does_not_hide_a_long_press(self):
        kit.run('turn')
        self.relay.results = [dict(id=ID, status='expired')]
        self.relay.state['intent'] = dict(value=dict(intent='greet', occurredAt=self.relay.state['now']-60), revision=3,
                                          expiresAt=self.relay.state['now']+3000)
        self.assertIn('greet-3', kit.hook_events())
        self.assertIsNone(kit.run('turn')['greeting'])  # First the result, then the press.
        self.relay.state['greetingHandled'] = True
        self.assertNotIn('greet-3', kit.hook_events())

    def test_quiet_hours(self):
        kit.run('settings', dict(quiet='00:00-08:30', timezone='+08:00'))
        self.assertEqual(kit.run('settings'), dict(quiet='00:00-08:30', timezone='+08:00'))
        greet = dict(value=dict(intent='greet', occurredAt=at(1)-60), revision=3, expiresAt=at(1)+3000)
        self.relay.state.update(now=at(1), intent=greet)
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], turn['greeting']), ('wait', 'quiet_hours', None))
        self.assertEqual(turn['quiet']['localTime'], '01:00')
        self.assertIn('Quiet hours 00:00-08:30', turn['steps'][0])
        self.relay.results = [dict(id=ID, status='expired')]
        self.assertEqual(kit.run('turn')['next'], 'process_results')
        self.relay.results = []
        self.relay.state.update(now=at(8, 45), intent=dict(greet, expiresAt=at(9)))
        greet['value']['occurredAt'] = at(8, 40)
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['greeting']['requestId']), ('ready', 'greet-3'))
        self.assertIn('long-pressed the watch 5 minutes ago. Reply with requestId greet-3', ' '.join(turn['steps']))
        kit.run('settings', {})
        self.assertIsNone(kit.run('turn')['quiet'])
        for bad in (dict(quiet='00:00-08:30'), dict(quiet='8-9', timezone='+08:00'),
                    dict(timezone='Mars/Base'), dict(quiet='00:00-08:30', timezone='+08:00', tz='x')):
            with self.assertRaises(ValueError, msg=bad):
                kit.run('settings', bad)

    def test_named_timezone(self):
        try:
            kit.zone('Asia/Taipei')
        except ValueError:
            self.skipTest('no tz database on this machine')
        kit.run('settings', dict(quiet='22:00-07:00', timezone='Asia/Taipei'))
        self.relay.state['now'] = at(23)
        self.assertEqual(kit.run('observe')['why'], 'quiet_hours')

    def test_relay_refusal_keeps_code_and_next_step(self):
        self.relay.refuse = refusal(429, dict(error='question_frequency_limit'), retry=120)
        ask = dict(requestId='q-1', text='走走？', choices=['好', '等等'])
        with self.assertRaises(kit.Refused) as caught:
            kit.run('ask', ask)
        info = kit.explain(caught.exception)
        self.assertEqual((info['error'], info['status'], info['retryAfter']), ('question_frequency_limit', 429, 120))
        self.assertIn('rate limited', info['next'])
        self.assertEqual(self.journal()[-1]['error'], 'question_frequency_limit')
        self.relay.refuse = refusal(409, dict(error='request_rejected'))
        with self.assertRaises(kit.Refused) as caught:
            kit.run('ask', ask)
        self.assertEqual(kit.explain(caught.exception)['next'], kit.STATUS_HINTS[409])

    def cli(self, args, stdin=''):
        out = io.StringIO()
        with patch('sys.stdin', io.StringIO(stdin)), patch('sys.stdout', out):
            try:
                kit.cli(args)
            except SystemExit as exc:
                return json.loads(exc.code)
        return json.loads(out.getvalue())

    def test_cli_reports_errors_as_json(self):
        self.assertEqual(self.cli(['nope'])['error'], 'invalid_input')
        self.assertEqual(self.cli(['ask'], '{oops')['error'], 'invalid_input_json')
        self.assertEqual(self.cli(['turn'])['next'], 'ready')
        self.relay.refuse = refusal(409, dict(error='interaction_in_progress'))
        info = self.cli(['ask'], json.dumps(dict(requestId='q', text='走？', choices=['好', '等'])))
        self.assertEqual((info['error'], info['status']), ('interaction_in_progress', 409))
        with patch.object(kit.client, 'call', side_effect=FileNotFoundError(2, 'missing', str(kit.client.KEY))):
            self.assertEqual(self.cli(['turn'])['error'], 'not_paired')
        with patch.object(kit.client, 'call', side_effect=URLError('timed out')):
            self.assertEqual(self.cli(['turn'])['error'], 'network')

    def test_skip_waits_for_pending_results(self):
        self.relay.results = [dict(id=ID, status='expired')]
        with self.assertRaises(kit.Refused) as caught:
            kit.run('skip', dict(reason='later'))
        self.assertEqual(kit.explain(caught.exception)['error'], 'results_pending')

    def test_skip_records_silence(self):
        self.assertTrue(kit.run('skip', dict(reason='剛回過話'))['recorded'])
        self.assertEqual(self.journal()[-1]['reason'], '剛回過話')
        for bad in ({}, dict(reason=' '), dict(reason='x'*201), dict(reason='ok', extra=1), None):
            with self.assertRaises(ValueError):
                kit.run('skip', bad)
        kit.client.KEY.unlink()
        self.assertFalse(kit.run('skip', dict(reason='unpaired'))['recorded'])

    def test_journal_is_bounded(self):
        self.enterContext(patch.object(kit, 'JOURNAL_LIMIT', 20))
        for n in range(25):
            kit.note(dict(op='skip', reason=str(n)))
        rows = self.journal()
        self.assertEqual((len(rows), rows[0]['reason']), (20, '5'))
        self.assertEqual(len(kit.recent()), kit.RECENT)

    def test_observe_keeps_its_fields(self):
        seen = kit.run('observe')
        self.assertEqual(set(seen), {'target', 'display', 'canReact', 'canBranch', 'state', 'results',
                                     'performance', 'greeting', 'next', 'why', 'required', 'quiet', 'level', 'look', 'played', 'called'})
        self.relay.state['busy'] = True  # An open message can be replaced.
        self.assertEqual(kit.run('observe')['why'], 'ready')
        del self.relay.state['lastMessage']  # A relay that does not say so keeps the open one.
        self.assertEqual(kit.run('observe')['why'], 'message_open')

    def test_wink_speaks_once_the_last_message_was_seen(self):
        say = dict(requestId='s', text='你今天走得比我游得快。', expression='raise_brow')
        self.relay.state['lastMessage']['at'] = at(13, 30)
        self.assertEqual(kit.run('hook')['wake'], ['message_due'])
        self.assertIsNone(kit.run('hook'))
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], turn['required']), ('speak', 'message_due', 'message'))
        self.assertEqual(set(turn['options']), {'say', 'ask', 'ask_with_follow_up'})
        with self.assertRaises(kit.Refused) as caught:
            kit.run('skip', dict(reason='quiet'))
        self.assertEqual(kit.explain(caught.exception)['error'], 'message_due')
        # A mood is still welcome, and any message settles it.
        kit.run('act', dict(requestId='m', action='play', expression='laugh', duration=60))
        self.assertEqual(kit.run('say', say)['status'], 'accepted')
        # The mood comes first when both are due.
        self.relay.caps['performance'] = None
        self.assertEqual(kit.run('turn')['why'], 'mood_due')
        self.relay.caps['performance'] = mood(at(23, 59))
        kit.run('settings', dict(quiet='13:00-15:00', timezone='+08:00'))
        self.assertEqual(kit.run('turn')['why'], 'quiet_hours')
        for op, fields in (('say', say), ('ask', dict(say, choices=['好', '不要']))):
            with self.assertRaises(kit.Refused) as caught:
                kit.run(op, fields)
            self.assertEqual(kit.explain(caught.exception)['error'], 'quiet_hours')

    def test_one_hook_does_everything(self):
        clock = [at(14)]
        self.enterContext(patch.object(kit.time, 'time', side_effect=lambda: clock[0]))
        def wake(minutes):
            clock[0] += minutes*60
            return (kit.run('hook') or {}).get('wake')
        kit.run('turn')
        self.assertEqual((wake(14), wake(1), wake(1), wake(13), wake(1)), (None, ['check_due'], None, None, ['check_due']))  # Missed once.
        kit.run('turn')
        self.assertIsNone(wake(5))
        # Whatever Muse does in between counts as a look.
        for op, fields in (('skip', dict(reason='剛說過')), ('act', dict(requestId='a', gesture='tease'))):
            kit.run(op, fields)
            self.assertEqual((wake(14), wake(1)), (None, ['check_due']))
            kit.run('turn')
        # A mood or message that stays due is repeated after 5 minutes.
        self.relay.state['lastMessage']['at'] = at(13, 30)
        self.assertEqual((wake(1), wake(4), wake(1)), (['message_due'], None, ['message_due']))
        self.relay.state['lastMessage']['at'] = at(13, 55)
        # An answer wakes at once, an expiry waits for the check.
        self.relay.results = [dict(id='b'*32, status='expired')]
        self.assertIsNone(wake(1))
        self.relay.results.append(dict(id=ID, status='answered', answer=dict(label='好')))
        self.assertEqual(wake(1), [ID])
        self.assertIn('reply on the watch now', ' '.join(kit.run('turn')['steps']))

    def test_one_look_serves_the_mood_that_ends_before_the_next(self):
        now = self.relay.state['now']
        for left, due in ((kit.MOOD_AHEAD, 'mood'), (kit.MOOD_AHEAD+1, None)):
            self.relay.caps['performance'] = mood(now+left)
            self.assertEqual(kit.run('turn')['required'], due)
            self.assertIsNone(kit.run('hook'))  # Too early to wake Muse for it.
        # One that would play for hours is replaced at a certain age by a Muse that is awake.
        for age, due in ((kit.MOOD_FRESH-kit.MOOD_AHEAD-1, None), (kit.MOOD_FRESH-kit.MOOD_AHEAD, 'mood')):
            self.relay.caps['performance'] = mood(at(23, 59), now-age)
            self.assertEqual(kit.run('turn')['required'], due)
            self.assertIsNone(kit.run('hook'))
        self.relay.caps['performance'] = mood(at(23, 59), now-kit.MOOD_FRESH+kit.MOOD_MARGIN)
        self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        self.relay.caps['performance'] = mood(at(23, 59))
        self.assertIsNone(kit.run('hook'))
        self.relay.caps['performance'] = mood(now+kit.MOOD_MARGIN)
        self.assertEqual(kit.run('hook')['wake'], ['mood_due'])
        self.assertGreater(kit.MOOD_FRESH, kit.MOOD_AHEAD)

    def test_a_watch_that_is_away_wakes_nobody_except_for_what_the_user_did(self):
        self.relay.caps['performance'] = None
        (kit.client.HOME/'looked').unlink()
        self.assertEqual(kit.hook_events(worn=False), [])
        self.assertEqual(kit.hook_events(), ['check_due', 'mood_due'])
        self.relay.results = [dict(id=ID, status='answered', answer=dict(label='好'))]
        self.assertEqual(kit.hook_events(worn=False), [ID])

    def test_quiet_hours_do_not_even_ask_the_relay(self):
        kit.run('settings', dict(quiet='23:00-08:30', timezone='+08:00'))
        self.relay.caps['performance'] = None
        self.relay.results = [dict(id=ID, status='answered', answer=dict(label='好'))]
        with patch.object(kit.time, 'time', return_value=at(8, 29)):
            self.relay.calls.clear()
            self.assertIsNone(kit.run('hook'))
            self.assertEqual(self.relay.calls, [])
        with patch.object(kit.time, 'time', return_value=at(8, 30)):
            self.assertEqual(kit.run('hook')['wake'], [ID, 'mood_due'])

    def test_an_answer_gets_a_reply_at_once(self):
        self.relay.state.update(lastAnsweredAt=at(13, 59))
        self.relay.results = [dict(id=ID, status='answered', answer=dict(label='好'))]
        self.assertEqual(kit.run('hook')['wake'], [ID, 'reply_due'])
        self.assertEqual(kit.run('turn')['next'], 'process_results')
        self.relay.results = []
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why']), ('speak', 'reply_due'))
        with self.assertRaises(kit.Refused) as caught:
            kit.run('skip', dict(reason='later'))
        self.assertEqual(kit.explain(caught.exception)['error'], 'reply_due')
        self.relay.state['lastMessage'] = dict(at=at(14), shown=False, open=True)
        self.assertEqual(kit.run('turn')['why'], 'message_waiting')

    def test_every_message_can_bring_lines_for_the_time_when_muse_sleeps(self):
        options = kit.run('turn')['options']
        for name in ('say', 'ask', 'ask_with_follow_up'):
            later = options[name]['json']['later']
            self.assertEqual([line['after'] for line in later], [*kit.LATER_PLAN], name)
            self.assertEqual(later[0], dict(after=3600, text='<for that time>', expression='<expression>'))
            self.assertIn('later', options[name])
        self.assertIn('{} to {}, '.format(kit.LATER_FIRST, kit.LATER_LAST), options['say']['later'])
        # Only the words are missing from the template.
        full = [dict(line, text='天黑了。', expression='sleepy') for line in options['say']['json']['later']]
        self.assertEqual(kit.build('say', dict(requestId='f', text='嗨', later=full))[1]['later'], full)
        self.assertFalse(any('later' in options[name]['json'] for name in ('act', 'mood', 'scenes')))
        line = dict(after=2700, text='天黑了。', expression='sleepy')
        ask = dict(after=5400, text='還醒著？', choices=['醒著', '快睡'], replies=['我也是。', None], reactions=[None, 'relax'])
        say = dict(requestId='s', text='我去外面走走。', expression='wink', later=[line, ask])
        self.assertEqual(kit.run('say', say)['status'], 'accepted')
        self.assertEqual(self.relay.sent[-1]['later'], [line, ask])
        self.assertEqual(self.journal()[-1]['later'], 2)
        kit.build('ask', dict(say, choices=['好', '不要']))
        for change, error in ((dict(later=[line, line]), 'invalid_later'), (dict(later=[dict(line, after=600)]), 'invalid_later'),
                              (dict(later=[]), 'invalid_later'), (dict(later=[dict(line, text='字'*25)]), None),
                              (dict(later=[dict(line, expression='lava')]), 'unsupported_expression'),
                              (dict(later=[dict(line, after='<seconds>')]), None), (dict(duration=3600), None)):
            with self.assertRaises(ValueError, msg=change) as caught:
                kit.build('say', dict(say, **change))
            if error:
                self.assertEqual(kit.explain(caught.exception)['error'], error)
        with self.assertRaises(ValueError):
            kit.build('act', dict(requestId='a', action='idle', later=[line]))
        # The watch has to know what a later line brings.
        self.relay.caps['canReact'] = False
        with self.assertRaises(ValueError):
            kit.run('say', dict(say, requestId='t'))
        self.assertEqual(len(self.relay.sent), 1)

    def test_nothing_is_written_ahead_for_quiet_hours(self):
        def offered(hour, minute=0):  # The last one leaves the user some time before the night.
            self.relay.state.update(now=at(hour, minute), lastMessage=dict(at=at(hour, minute)-60, shown=True, open=False))
            say = kit.run('turn')['options']['say']['json']
            return [(line['after'], line['text'][5:10]) for line in say.get('later', [])]
        kit.run('settings', dict(quiet='23:00-08:30', timezone='+08:00'))
        self.assertEqual(offered(14), [(3600, '15:00'), (7200, '16:00'), (11400, '17:10'), (16200, '18:30')])
        self.assertEqual(offered(20, 30), [(3600, '21:30'), (7200, '22:30')])
        self.assertEqual(offered(21, 50), [(3300, '22:45')])
        self.assertEqual(offered(22), [(2700, '22:45')])
        self.assertEqual(offered(22, 1), [])
        self.assertIn('Quiet hours begin in 3540 seconds.', kit.run('turn')['options']['mood']['note'])
        say = dict(requestId='s', text='晚安。', later=[dict(after=3600, text='還沒睡？')])
        with patch.object(kit.time, 'time', return_value=at(21, 59)):
            kit.build('say', say)
        with patch.object(kit.time, 'time', return_value=at(22)), self.assertRaises(ValueError) as caught:
            kit.build('say', say)
        self.assertEqual(kit.explain(caught.exception)['error'], 'later_in_quiet_hours')

    def test_muse_wakes_up_and_says_what_is_true_now(self):
        self.relay.state['lastMessage'] = dict(at=at(13, 59), shown=False, open=True, prepared=True)
        self.assertEqual(kit.run('hook')['wake'], ['message_due'])
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why']), ('speak', 'message_due'))
        self.assertIn('While you slept', turn['steps'][0])
        with self.assertRaises(kit.Refused) as caught:
            kit.run('skip', dict(reason='剛說過'))
        self.assertIn('While you slept', kit.explain(caught.exception)['next'])
        kit.run('settings', dict(timezone='+08:00'))
        base = dict(prepared=True, shown=True, open=False)
        self.relay.messages = [dict(base, id='1'*32, at=at(11), text='天黑了。'),
                               dict(base, id='2'*32, at=at(12), text='還醒著？', choices=['醒著', '快睡'], answer='快睡')]
        told = kit.run('turn')['history']
        self.assertEqual(told['days']['2026-12-21'], ['11:00 天黑了。 (prepared) (shown)', '12:00 還醒著？ [醒著/快睡] (prepared) → 快睡'])
        self.assertIn('(prepared)', told['key'])

    def test_what_muse_notes_in_a_chat_reaches_the_watch(self):
        noted = []
        self.enterContext(patch.object(kit.client, 'noted', lambda: noted, create=True))
        self.relay.state['lastMessage'] = dict(at=at(13, 50), shown=False, open=True)
        self.assertEqual(kit.run('turn')['why'], 'message_waiting')
        noted.append(at(13, 58))
        self.assertEqual(kit.run('hook')['wake'], ['news_due'])
        self.assertIsNone(kit.run('hook'))
        turn = kit.run('turn')
        self.assertEqual((turn['next'], turn['why'], set(turn['options'])), ('speak', 'news_due', {'say', 'ask', 'ask_with_follow_up'}))
        self.assertIn('It is in today', turn['steps'][0])
        with self.assertRaises(kit.Refused) as caught:
            kit.run('skip', dict(reason='剛說過'))
        self.assertEqual(kit.explain(caught.exception)['error'], 'news_due')
        self.assertEqual(kit.run('say', dict(requestId='n', text='五公里？腿還在嗎。'))['status'], 'accepted')
        self.relay.state['lastMessage'] = dict(at=at(14), shown=False, open=True)
        self.assertEqual(kit.run('turn')['why'], 'message_waiting')
        # In quiet hours nobody is woken for it, and a watch that is away cannot show it.
        noted.append(at(14, 5))
        self.relay.state['now'] = at(14, 10)
        self.assertEqual((kit.hook_events(worn=False), kit.hook_events()), ([], ['news_due']))
        with patch.object(kit.time, 'time', return_value=at(14, 10)):
            kit.run('settings', dict(quiet='14:00-15:00', timezone='+08:00'))
            self.assertIsNone(kit.run('hook'))

    def test_older_words_never_take_the_place_of_newer_ones(self):
        noted, last = [at(13)], dict(id='1'*32, at=at(13, 55), shown=True, open=False)
        self.enterContext(patch.object(kit.client, 'noted', lambda: noted, create=True))
        self.relay.state['lastMessage'] = last
        def template(name='say'):
            return kit.run('turn')['options'][name]['json']['turn']
        def send(turn, op='say', **fields):
            fields = dict(dict(requestId='r', text='嗨'), **fields, **({'turn': turn} if turn else {}))
            try:
                return kit.run(op, fields)['status']
            except kit.Refused as refused:
                return kit.explain(refused)['error']
        turn = template()
        self.assertEqual({template(name) for name in ('say', 'ask', 'ask_with_follow_up')}, {turn})
        self.assertNotIn('turn', kit.run('turn')['options']['mood']['json'])
        self.assertEqual((send(turn), send(turn, 'ask', choices=['好', '不要'])), ('accepted', 'accepted'))
        self.assertFalse(any('turn' in body for body in self.relay.sent))  # No relay has to know of it.
        # Another agent said something, or a chat noted something, while this one was still writing.
        self.relay.state['lastMessage'] = dict(last, id='2'*32)
        self.assertEqual((send(turn), send(turn, 'ask', choices=['好', '不要']), send(template())), ('turn_changed', 'turn_changed', 'accepted'))
        turn = template()
        noted.append(at(13, 59))
        self.assertEqual((send(turn), send(template())), ('turn_changed', 'accepted'))
        # The user answered meanwhile, and maybe another agent is already writing the reply.
        turn = template()
        self.relay.state['lastAnsweredAt'] = at(13, 50)
        self.assertEqual((send(turn), send(template())), ('turn_changed', 'accepted'))
        # A line that it wrote ahead itself goes out meanwhile. That is no reason to start again.
        turn = template()
        self.relay.state['lastMessage'] = dict(id='3'*32, at=at(14), shown=False, open=True, prepared='2'*32)
        self.assertEqual(send(turn), 'accepted')
        # The user put on another face.
        with patch.object(kit.client, 'REF', 'other-main'), patch.object(kit.client, 'FACE', dict(WINK, ref='other-main'), create=True):
            self.assertEqual(send(turn), 'turn_changed')
        # A mood may come from any turn, and so may a message that does not say from which it is.
        mood = dict(requestId='m', turn='old', action='rest', expression='sleepy', duration=60)
        self.assertEqual((kit.run('act', mood)['status'], send(None)), ('accepted', 'accepted'))

    def test_history_says_what_became_of_each_message(self):
        kit.run('settings', dict(timezone='+08:00'))
        kit.note(dict(op='say', id='e'*32, text='上一支錶說的話'))
        base = dict(shown=False, open=False)
        self.relay.messages = [
            dict(base, id='1'*32, at=at(9), text='早', choices=['早', '不早'], shown=True, answer='不早'),
            dict(base, id='2'*32, at=at(9, 15), text='喝水沒', choices=['有', '沒'], shown=True),
            dict(base, id='3'*32, at=at(9, 30), text='我在發呆。', shown=True),
            dict(base, id='4'*32, at=at(9, 45), text='沒人理我'), dict(base, id='5'*32, at=at(10), text='哈囉', open=True)]
        def count(told):
            return sum(map(len, told['days'].values()))
        told = kit.run('turn')['history']
        self.assertEqual(told['days']['2026-12-21'], [
            '09:00 早 [早/不早] → 不早', '09:15 喝水沒 [有/沒] (shown, not tapped)', '09:30 我在發呆。 (shown)',
            '09:45 沒人理我 (not shown)', '10:00 哈囉 (waiting)'])
        self.assertEqual((told['older'], count(told)), (0, 6))
        # A late report changes the line. A new pairing, or a relay that lost everything, keeps the record.
        self.relay.messages = [dict(self.relay.messages[3], shown=True)]
        with patch.object(kit.client, 'main', lambda args: None):
            kit.pair()
        self.assertIn('09:45 沒人理我 (shown)', kit.run('history')['days']['2026-12-21'])
        self.relay.messages = []
        self.assertEqual(count(kit.run('history')), 6)
        with patch.object(kit, 'HISTORY', 2):
            told = kit.run('history')
            self.assertEqual((told['older'], count(told)), (4, 2))
            self.assertIn('history 2026-12-2', told['next'])
            self.assertEqual(count(kit.run('history', item='2026-12-21')), 2)
        self.assertEqual(kit.run('history', item='2026-12-20')['days'], {})
        with self.assertRaises(ValueError):
            kit.run('history', item='yesterday')
        self.relay.caps['performance'] = None
        self.assertIn('history', kit.run('turn'))
        self.relay.results = [dict(id=ID, status='expired', answer=None)]
        self.assertNotIn('history', kit.run('turn'))  # Only when Muse is about to write a message.

    def test_two_chats_can_write_at_once(self):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: kit.note(dict(op='skip', reason=str(n))), range(40)))
        self.assertEqual(len(self.journal()), 40)

    def test_a_third_face_brings_its_own_description(self):
        """One set of actions that carry their own expression, no looks and no longer notes."""
        face = dict(target='Sample', ref='sample-main', moods=True, text=20, choice=4, replies=True,
                    actions=dict(walk='Walks.', nap='Sleeps.', cheer='Jumps.', wave='Waves.', wink='Winks.'),
                    gestures=dict(greet=dict(action='wave'), tease=dict(action='wink'), celebrate=dict(action='cheer'),
                                  relax=dict(action='nap'), leave=dict(action='walk')))
        self.relay.caps['performance'] = None
        with patch.object(kit.client, 'REF', 'sample-main'), patch.object(kit.client, 'FACE', face, create=True):
            catalog = kit.run('catalog')
            self.assertEqual((catalog['target'], catalog['gestures'], catalog['independentExpression']),
                             ('Sample', ['greet', 'tease', 'celebrate', 'relax', 'leave'], False))
            self.assertNotIn('looks', catalog['advanced'])
            turn = kit.run('turn')
            self.assertEqual((turn['why'], set(turn['options'])), ('mood_due', {'mood', 'scenes', 'say', 'ask', 'ask_with_follow_up'}))
            self.assertEqual(set(turn['options']['mood']['json']), {'requestId', 'action', 'duration'})
            self.assertEqual(set(turn['options']['say']['json']['mood']), {'action', 'duration'})
            with self.assertRaises(kit.Unsupported):
                kit.writes('act', dict(requestId='v', vibe='teasing'))
            self.assertFalse(any('look' in item or 'hold' in item for item in turn['options'].values()))
            kit.run('act', dict(requestId='m', action='nap', duration=kit.MOOD_MINIMUM))
            kit.run('act', dict(requestId='n', stages=[dict(action='nap', duration=kit.MOOD_MINIMUM-60), dict(action='walk', duration=60)]))
            self.relay.caps['performance'] = dict(action='nap', expiresAt=at(23, 59))
            turn = kit.run('turn')
            self.assertEqual((turn['next'], turn['limits']['text']), ('ready', 20))
            self.assertNotIn('expression', json.dumps(turn['options']))
            self.assertNotIn('choices', turn['options']['say']['json'])
            for op, fields in (('say', dict(text='hi', action='cheer')), ('act', dict(gesture='relax')),
                               ('ask', dict(text='hi?', choices=['a', 'b'], reactions=['greet', None]))):
                self.assertNotIn('expression', kit.build(op, dict(fields, requestId='r'))[1])
            for op, fields in (('say', dict(text='hi', expression='smile')), ('act', dict(action='idle')), ('act', dict(gesture='hug')),
                               ('say', dict(text='hi', choices=['a'])), ('say', dict(text='hi', more='x')), ('say', dict(text='x'*21)),
                               ('act', dict(action='nap', duration=60, look='day')), ('act', dict(action='nap', duration=60, hold=[dict(action='nap')])),
                               ('act', dict(stages=[dict(action='nap', expression='smile', duration=60)])),
                               ('ask', dict(text='hi?', choices=['a', 'b'], reactions=['hug', None]))):
                with self.assertRaises(ValueError, msg=(op, fields)):
                    kit.build(op, dict(fields, requestId='r'))
        wrong = [dict(text=19), dict(text=33), dict(choice=2), dict(moods=False), dict(actions={}), dict(actions=dict(Walk='x')),
                 *(dict(gestures=dict(face['gestures'], **change)) for change in (
                     dict(greet=dict(action='fly')), dict(hug=dict(action='nap')), dict(greet=dict(action='nap')),
                     dict(greet=dict(action='wave', expression='smile')))),
                 dict(gestures=dict(greet=dict(action='wave'))), dict(expressions=('smile',)), dict(expressions=('deadpan', 'joyful')),
                 dict(ref='sample'), dict(colour='red'), dict(button=True)]
        for change in wrong:
            with self.assertRaises(ValueError, msg=change), patch.object(kit.client, 'FACE', dict(face, **change), create=True):
                kit.run('catalog')


class PackedToolTest(unittest.TestCase):
    def test_the_published_tool_is_built_from_these_sources(self):
        import wrist_pack
        text = (Path(__file__).resolve().parents[1]/'scripts/sidepal.py').read_text()
        line = next(row for row in text.splitlines() if row.startswith('HOME_ENTRY = json.loads('))
        entry = json.loads(eval(line.removeprefix('HOME_ENTRY = json.loads(').removesuffix(')')))
        self.assertEqual((entry['ref'], entry['face']), ('wink-main', json.loads(json.dumps(wrist_pack.WINK))))
        self.assertEqual(text, wrist_pack.assemble(entry))


if __name__ == '__main__':
    unittest.main()
