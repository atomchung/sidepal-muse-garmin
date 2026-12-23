import unittest
from wrist_core import WINK, available_gestures, next_step, resolve_gesture


# A face whose actions carry their own expression, with only what is required.
PLAIN = dict(target='Plain', ref='plain-main', moods=True, text=20, choice=3,
             actions=dict(wave='Waves.', nod='Nods.', jump='Jumps.', nap='Sleeps.', walk='Walks.'),
             gestures=dict(greet=dict(action='wave'), tease=dict(action='nod'), celebrate=dict(action='jump'),
                           relax=dict(action='nap'), leave=dict(action='walk')))

class CoreTests(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(next_step({'busy':True},[{}],True),'process_results')
        self.assertEqual(next_step({'busy':False},[],True),'wait')
        self.assertEqual(next_step({'busy':True},[]),'wait')
        self.assertEqual(next_step({},[]),'wait')
        self.assertEqual(next_step({'busy':False},[]),'ready')
        with self.assertRaises(ValueError):
            next_step({'busy':False},None)

    def test_required_action(self):
        from wrist_core import next_reason, required_action, satisfies
        idle = dict(now=1000, busy=False)
        self.assertEqual(required_action(idle), 'mood')
        self.assertEqual(required_action(dict(now=1000, busy=True), dict(expiresAt=1600)), 'mood')
        self.assertIsNone(required_action(idle, dict(expiresAt=1601)))
        self.assertIsNone(required_action(dict(now=1000)))
        self.assertEqual(next_step({'busy':True},[],required='mood'),'perform')
        self.assertEqual(next_step({'busy':True},[{}],required='mood'),'process_results')
        self.assertEqual(next_step({'busy':False},[],True,'mood'),'wait')
        self.assertEqual(next_reason({'busy':True},[],required='mood'),'mood_due')
        self.assertFalse(satisfies('mood','act',dict(duration=7200)))
        self.assertFalse(satisfies('mood','act',dict(gesture='tease')))
        self.assertFalse(satisfies('mood','say',dict(action='rest',duration=7200)))
        self.assertTrue(satisfies('message','say',{}) and not satisfies('message','skip',{}))

    def test_message_due(self):
        from wrist_core import MESSAGE_GAP, message_due, next_reason, required_action
        def seen(age, shown=False, is_open=False, **fields):
            return dict(dict(now=5000, busy=is_open, lastMessage=dict(at=5000-age, shown=shown, open=is_open)), **fields)
        # Displayed or expired, and half an hour old.
        for state, due in ((seen(MESSAGE_GAP, shown=True), 'message'), (seen(MESSAGE_GAP, shown=True, is_open=True), 'message'),
                           (seen(MESSAGE_GAP), 'message'), (seen(MESSAGE_GAP-1, shown=True), None), (seen(3500, is_open=True), None),
                           (dict(now=5000, busy=False, lastMessage=None), 'message'), (dict(now=5000, busy=False), None),
                           # A picked option gets a reply at once, also when a newer question went out before the tap arrived.
                           (seen(60, shown=True, lastAnsweredAt=4950), 'reply'), (seen(60, is_open=True, lastAnsweredAt=4950), 'reply'),
                           (seen(60, shown=True, lastAnsweredAt=4900), None)):
            self.assertEqual(message_due(state), due, state)
        due, unseen = seen(MESSAGE_GAP, shown=True, is_open=True), seen(3500, is_open=True)
        self.assertEqual(required_action(due, dict(expiresAt=9000)), 'message')
        self.assertIsNone(required_action(unseen, dict(expiresAt=9000)))
        self.assertEqual(required_action(due), 'mood')
        self.assertEqual((next_step(unseen, []), next_reason(unseen, [])), ('ready', 'message_waiting'))
        self.assertEqual((next_step(due, [], required='message'), next_reason(due, [], required='message')), ('speak', 'message_due'))
        self.assertEqual(next_reason(seen(60, shown=True, is_open=True), []), 'ready')
        self.assertEqual(next_reason(due, [], True, 'message'), 'quiet_hours')

    def test_levels(self):
        import re
        from pathlib import Path
        from wrist_core import (ACTIONS, EXPRESSIONS, HOLD_LIMIT, LEVEL, LOOKS, LOOK_HOURS, SINCE, abilities,
                                display_profile, unsupported)
        self.assertLessEqual(set(SINCE), {*ACTIONS, *EXPRESSIONS, *LOOKS, 'more', 'hold'})
        self.assertEqual(max(SINCE.values()), LEVEL)
        full, least = abilities(LEVEL), abilities(0)
        self.assertEqual((full['actions'], full['looks'], full['hold']), (ACTIONS, LOOKS, HOLD_LIMIT))
        self.assertEqual((least['looks'], least['hold'], least['more']), ({}, 0, 0))
        self.assertEqual(set(least['actions']), set(ACTIONS)-{'dash', 'nuzzle', 'feed'})
        for gesture in WINK['gestures'].values():
            self.assertIsNone(unsupported(least, gesture))
        self.assertEqual(unsupported(least, dict(hold=[dict(action='feed', expression='smile')]))[0], 'action')
        self.assertEqual(unsupported(full, dict(stages=[dict(action='idle', expression=['smile'])]))[0], 'expression')
        self.assertEqual(display_profile(PLAIN)['toolLimits']['hold'], 0)
        self.assertEqual({name for _, name in LOOK_HOURS}, set(LOOKS))
        self.assertEqual(sorted(hour for hour, _ in LOOK_HOURS), [hour for hour, _ in LOOK_HOURS])
        # The number the watch sends. The copy in a face has only the python part.
        sync = Path(__file__).resolve().parents[1]/'watch/Sync.mc'
        if sync.is_file():
            self.assertEqual(re.findall(r'&level=(\d+)"', sync.read_text()), [str(LEVEL)])

    def test_missing_asset(self):
        self.assertEqual(set(available_gestures(PLAIN,['wave'])),{'greet'})
        with self.assertRaises(ValueError):
            resolve_gesture(PLAIN,['wave'],{'gesture':'tease'})

    def test_portability(self):
        self.assertEqual(set(PLAIN['gestures']),set(WINK['gestures']))
        for face in (PLAIN, WINK):
            mapping = face['gestures']
            activities=[v['action'] for v in mapping.values()]
            for key, expected in mapping.items():
                data={'gesture':key,'choices':['OK','No']}
                self.assertEqual(resolve_gesture(face,activities,data),dict(expected,choices=['OK','No']))
                self.assertEqual(data['gesture'],key)

    def test_branch_gestures(self):
        from wrist_core import dialogue, RELAY_LIMITS, REACTIONS
        question = dict(text='Stay?', choices=['Y','N'])
        for mapping in (PLAIN['gestures'], WINK['gestures']):
            self.assertEqual(set(mapping), set(REACTIONS))
        for name in REACTIONS:
            body = dict(question, reactions=[name,None])
            self.assertEqual(dialogue(body, RELAY_LIMITS, 20), body)
            with self.assertRaises(ValueError):
                dialogue(body, RELAY_LIMITS)
        for bad in ([None,None], ['tease'], ['tease','unknown'], 'leave', [1,None], [{},None], None):
            with self.assertRaises(ValueError):
                dialogue(dict(question,reactions=bad), RELAY_LIMITS, 20)
        with self.assertRaises(ValueError):
            dialogue(dict(text='Hello',reactions=['greet',None]), RELAY_LIMITS, 20)


class QuietTests(unittest.TestCase):
    def test_reason(self):
        from wrist_core import next_reason
        self.assertEqual(next_reason({'busy':True},[{}],True),'results_pending')
        self.assertEqual(next_reason({'busy':True},[],True),'message_open')
        self.assertEqual(next_reason({'busy':False},[],True),'quiet_hours')
        self.assertEqual(next_reason({},[]),'state_unknown')
        self.assertEqual(next_reason({'busy':False},[]),'ready')

    def test_window(self):
        from wrist_core import in_quiet, quiet_window
        night = quiet_window('00:00-08:30')
        self.assertEqual(night, (0, 510))
        self.assertTrue(in_quiet(night, 0))
        self.assertTrue(in_quiet(night, 509))
        self.assertFalse(in_quiet(night, 510))
        late = quiet_window('22:30-07:00')
        self.assertTrue(in_quiet(late, 23*60))
        self.assertTrue(in_quiet(late, 6*60))
        self.assertFalse(in_quiet(late, 12*60))
        for bad in ('8:00-9:00', '24:00-01:00', '07:00-07:00', '07:00', None, '07:00-08:00 '):
            with self.assertRaises(ValueError):
                quiet_window(bad)


class Choices(unittest.TestCase):
    def test_a_line_has_none_and_a_question_two(self):
        from wrist_core import dialogue
        line, limits = dict(text='Found it'), dict(text=24, choice=5)
        ask = dict(line, choices=['A', 'B'], replies=['Fine.', None])
        self.assertEqual(dialogue(line, limits, 24, 'say'), line)
        self.assertEqual(dialogue(ask, limits, 24, 'ask'), ask)
        # Without an op, as a relay checks what arrives.
        self.assertEqual((dialogue(line, limits, 24), dialogue(ask, limits, 24)), (line, ask))
        for op, fields in (('say', ask), ('act', ask), ('ask', line), *((op, dict(line, choices=c)) for op in ('say', 'ask', None)
                           for c in (['Tell'], [], ['A', 'a'], ['A', 'B', 'C'], 'AB', None))):
            with self.subTest(op=op, fields=fields), self.assertRaises(ValueError):
                dialogue(fields, limits, 24, op)
