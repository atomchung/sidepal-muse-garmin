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
        from wrist_core import MOOD_AHEAD, MOOD_FRESH, MOOD_MINIMUM, next_reason, required_action, satisfies
        idle = dict(now=1000, busy=False)
        self.assertEqual(required_action(idle), 'mood')
        self.assertEqual(required_action(dict(now=1000, busy=True), dict(expiresAt=1600)), 'mood')
        self.assertIsNone(required_action(idle, dict(expiresAt=1601)))
        # While the assistant is awake a mood gets old before it ends. One of unknown age counts to its end.
        for age, due in ((MOOD_FRESH-601, None), (MOOD_FRESH-600, 'mood'), (MOOD_FRESH+60, 'mood')):
            self.assertEqual(required_action(idle, dict(startedAt=1000-age, expiresAt=90000)), due, age)
        self.assertEqual(required_action(idle, dict(startedAt=990, expiresAt=1600)), 'mood')
        self.assertIsNone(required_action(idle, dict(startedAt=None, expiresAt=90000)))
        self.assertTrue(MOOD_AHEAD < MOOD_FRESH < 5*3600 < MOOD_MINIMUM)  # The schedule in SKILL.md wakes it every five hours.
        self.assertIsNone(required_action(dict(now=1000)))
        self.assertEqual(next_step({'busy':True},[],required='mood'),'perform')
        self.assertEqual(next_step({'busy':True},[{}],required='mood'),'process_results')
        self.assertEqual(next_step({'busy':False},[],True,'mood'),'wait')
        self.assertEqual(next_reason({'busy':True},[],required='mood'),'mood_due')
        self.assertFalse(satisfies('mood','act',dict(duration=MOOD_MINIMUM)))
        self.assertFalse(satisfies('mood','act',dict(gesture='tease')))
        self.assertFalse(satisfies('mood','act',dict(action='rest',duration=MOOD_MINIMUM-1)))
        self.assertTrue(satisfies('mood','act',dict(action='rest',duration=MOOD_MINIMUM)))
        self.assertFalse(satisfies('mood','say',dict(action='rest',duration=MOOD_MINIMUM)))
        for due in ('message','reply','news'):
            self.assertTrue(satisfies(due,'say',{}) and not satisfies(due,'skip',{}))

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

    def test_what_happens_now_comes_before_what_was_written_ahead(self):
        from wrist_core import CHECK_GAP, MESSAGE_GAP, NEWS_SETTLED, message_due, next_reason, next_step
        def state(age, **fields):
            last = dict(at=50000-age, shown=False, open=True, **({'prepared': True} if fields.pop('prepared', False) else {}))
            return dict(dict(now=50000, busy=True, lastMessage=last), **fields)
        # A line written ahead is no word of an assistant that is here, whether it was seen or not.
        self.assertEqual(message_due(state(1, prepared=True)), 'message')
        self.assertIsNone(message_due(state(1)))
        # Something noted after the last message is news, also while that message waits and however soon it came.
        # Notes settle first. A chat that goes on and on does not put off the first one.
        fresh = 50000-NEWS_SETTLED
        for age, notes, due in ((1000, [fresh], 'news'), (1000, [fresh+1], None), (1000, [], None), (1000, [49000], 'news'),
                                (1000, [48999], None), (1000, [48000], None), (1000, [48000, fresh+1], None),
                                (1000, [48000, *range(49100, 50000, 90)], 'news')):
            self.assertEqual(message_due(state(age, notes=notes)), due, (age, notes))
        self.assertEqual(message_due(state(1000, notes=[fresh], prepared=True)), 'news')
        self.assertEqual(message_due(dict(now=50000, busy=False, lastMessage=None, notes=[fresh])), 'news')
        self.assertEqual(message_due(state(1000, notes=[fresh], lastAnsweredAt=49500)), 'reply')
        self.assertIsNone(message_due(dict(now=50000, busy=False, notes=[fresh])))
        self.assertEqual((next_step(state(1), [], required='news'), next_reason(state(1), [], required='news')), ('speak', 'news_due'))
        self.assertTrue(60 < NEWS_SETTLED < CHECK_GAP < MESSAGE_GAP)  # Whoever noted it gets time to say it first.

    def test_lines_written_ahead(self):
        from wrist_core import LATER_FIRST, LATER_LAST, LATER_LIMIT, LATER_PLAN, LATER_STEP, MESSAGE_GAP, WINK, check_later
        limits = dict(text=24, choice=5)
        line, ask = dict(after=LATER_FIRST, text='Dusk'), dict(after=LATER_FIRST+LATER_STEP, text='Still up?', choices=['Y', 'N'])
        full = [dict(line, after=LATER_FIRST+n*LATER_STEP) for n in range(LATER_LIMIT)]
        for good in ([line], [line, dict(ask, replies=['Ha.', None], reactions=[None, 'relax'])], full,
                     [dict(line, action='rest', expression='sleepy', after=LATER_LAST)]):
            check_later(good, limits, 24, WINK)
        # An assistant that is awake speaks before the first of them is due.
        self.assertGreater(LATER_FIRST, MESSAGE_GAP)
        # When nobody opens the chat, they fill the five hours until the schedule wakes it.
        times = [0, *LATER_PLAN, 5*3600]
        self.assertLess(max(b-a for a, b in zip(times, times[1:])), 5400)
        for bad in (None, {}, [], [line]*2, [ask, line], full+[dict(line, after=LATER_LAST)], [dict(line, after=LATER_FIRST-1)],
                    [dict(line, after=LATER_LAST+1)], [dict(line, after='2700')], [dict(line, after=True)], [dict(text='Dusk')],
                    [dict(after=LATER_FIRST)], ['Dusk'], [dict(line, more='x')], [dict(line, look='day')], [dict(line, later=[line])],
                    [dict(line, text='')], [dict(line, text='x'*25)], [dict(ask, choices=['Y'])], [dict(line, replies=['a', 'b'])]):
            with self.subTest(bad), self.assertRaises(ValueError):
                check_later(bad, limits, 24, WINK)
        with self.assertRaises(ValueError):
            check_later([dict(line, expression='smile')], limits, 24, PLAIN)

    def test_when_a_line_written_ahead_goes_out(self):
        from wrist_core import AWAY, CHECK_GAP, LATER_KEPT, prepared_line
        later = [dict(after=2700), dict(after=4500), dict(after=10000)]
        def line(now, ended=600, seen=None):
            return prepared_line(later, 0, ended, now-300 if seen is None else seen, now)
        self.assertEqual([line(at) for at in (2699, 2700, 4500, 4500+LATER_KEPT-1, 4500+LATER_KEPT, 9999, 10000)],
                         [None, 0, 1, 1, None, None, 2])
        # One that would have to leave again at once stays away, so a question can still be answered.
        self.assertEqual([line(at) for at in (4500-CHECK_GAP, 4500-CHECK_GAP+1, 4499)], [0, None, None])
        # Whoever is awake has a quarter of an hour after the message is over, or after an answer.
        self.assertEqual([line(4500, ended) for ended in (4500-CHECK_GAP, 4500-CHECK_GAP+1)], [1, None])
        # A watch that was away has to call once before.
        self.assertEqual([line(4500, seen=seen) for seen in (4500-AWAY+1, 4500-AWAY)], [1, None])

    def test_a_long_press_waits_a_day(self):
        from wrist_core import GREETING_KEPT, greeting_offer
        def offer(age, **fields):
            intent = dict(revision=3, value=dict(intent='greet', occurredAt=100000-age), expiresAt=100000-age+GREETING_KEPT)
            return greeting_offer(dict(dict(now=100000, busy=False, intent=intent), **fields), [])
        self.assertEqual((offer(125)['requestId'], offer(125)['minutesAgo']), ('greet-3', 2))
        self.assertEqual(offer(GREETING_KEPT-60)['minutesAgo'], GREETING_KEPT//60-1)
        self.assertEqual(offer(-30)['minutesAgo'], 0)  # Its clock runs ahead.
        self.assertIsNone(offer(GREETING_KEPT))
        self.assertIsNone(offer(60, greetingHandled=True))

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
        self.assertEqual(unsupported(full, dict(text='x', later=[dict(expression='smile'), dict(expression='lava')]))[0], 'expression')
        self.assertEqual(display_profile(PLAIN)['toolLimits']['hold'], 0)
        self.assertLessEqual({name for _, name in LOOK_HOURS}, set(LOOKS))
        before = abilities(1)
        self.assertEqual((set(full['expressions'])-set(before['expressions']), set(LOOKS)-set(before['looks'])),
                         ({'melt', 'play_dead', 'peek_dead'}, {'eve'}))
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
