"""Wrist/1 portable decision rules. No I/O, device identifiers or endpoints."""
import re
PROTOCOL = 'wrist/1'
RELAY_LIMITS = dict(text=32, choice=12, more=90)
HOLD_LIMIT = 8  # Reactions to a long press in one mood, under half a kilobyte in the watch's storage.


WRITE = ('act', 'say', 'ask')
# Everything the goldfish can do, by name. Moods, messages, long presses and the watch's own behaviour
# share these lists, whoever is in charge of the fish.
EXPRESSIONS = ('grumpy', 'surprised', 'smile', 'wink', 'laugh', 'sleepy', 'eyeroll', 'deadpan',
               'raise_brow', 'suppress_laugh', 'resigned', 'blank', 'melt', 'play_dead', 'peek_dead')
ACTIONS = dict(
    idle='Swims around the lower half.',
    dash='Swims quick laps.',
    approach='Comes up close below the time.',
    seek='Bobs and blows bubbles.',
    play='Spins around.',
    rest='Sinks low and dozes.',
    retreat='Backs away and gets small.',
    nuzzle='Turns to the user, comes close, nuzzles and swims back. The expression shows afterwards.',
    feed='Eats a pellet. The expression shows afterwards.',
)
# Background, fish colour and accessory in one name.
LOOKS = dict(
    day='Plain sea in daylight. The user has just got up, or you want to end an earlier look.',
    eve='Evening sea at sunset. The user winds down after the day, or tells you about a sunset or a walk home.',
    night='Night sea. The user says they are going to bed or taking a nap. Suits sleepy.',
    pool='Swimming pool, a yellow fish in a swim ring and sunglasses. The user is off or happy: work is done, a deadline is met, a weekend, a holiday, good news, after a workout they told you about.',
    vinyl='Spinning record, a cream fish with headphones. The user is busy concentrating, racing a deadline, listening to music or wants to be left alone. Suits deadpan, raise_brow, suppress_laugh or resigned. Not for anger.',
)
# What the watch wears from each hour of the day while Muse has not chosen a look.
LOOK_HOURS = ((6, 'day'), (17, 'eve'), (19, 'night'))
# What drifts past by itself while the screen is lit. The watch names what it showed today.
SIGHTS = dict(whale='A whale glided past far behind; the character hid on the sea floor.',
              school='A school of small fish came through; the character swam along.',
              crab='A crab walked in, showed its claws and left; the character kept its distance.',
              jelly='A jellyfish rose and sank; the character watched it.',
              bottle='A message in a bottle drifted past; the character pushed it with its nose.')
# A watch reports its level with every sync. Raise it, here and in Sync.mc, when a face learns a name.
LEVEL = 2
SINCE = dict(dash=1, nuzzle=1, feed=1, day=1, night=1, pool=1, vinyl=1, more=1, hold=1,
             melt=2, play_dead=2, peek_dead=2, eve=2)


REACTIONS = ('greet', 'tease', 'celebrate', 'relax', 'leave')
# Ready-made moods by face: what the user sees, the poses in turn, and the answers to long presses in turn. Muse picks a
# new one when the first pose is over; the ones after it play on while Muse sleeps. Only the tool knows them. The watch
# and the relay get the names they stand for, so a new one needs neither a new face nor a new relay.
VIBES = {'wink-main': dict(
    playing_dead=('Floats belly up and hopes the user falls for it.', 'rest/play_dead rest/peek_dead idle/deadpan', 'rest/peek_dead rest/play_dead play/laugh'),
    sulking=('Backs off in a huff and wants to be coaxed.', 'retreat/grumpy approach/raise_brow rest/resigned', 'retreat/eyeroll idle/deadpan nuzzle/resigned'),
    teasing=('Comes up close and holds back a laugh.', 'approach/suppress_laugh play/wink idle/smile', 'seek/wink play/laugh retreat/raise_brow'),
    peeking=('Presses up to the glass and jumps back when noticed.', 'approach/raise_brow retreat/surprised idle/smile', 'retreat/surprised approach/wink seek/smile'),
    cheering=('Spins around, happy for the user.', 'play/laugh idle/smile rest/sleepy', 'dash/laugh play/smile nuzzle/wink'),
    chilling=('Drifts about with nothing to do.', 'idle/smile rest/melt rest/sleepy', 'seek/smile rest/melt play/wink'),
    focused=('Keeps the user company without a word.', 'idle/deadpan rest/blank idle/smile', 'approach/wink rest/blank seek/smile'),
    dozing=('Sinks low and nods off.', 'rest/sleepy', 'idle/sleepy approach/resigned rest/melt'),
    curious=('Follows bubbles and whatever drifts by.', 'seek/surprised approach/raise_brow rest/sleepy', 'approach/raise_brow dash/laugh seek/smile'))}
VIBE_LASTS, VIBE_POSE = 21600, 5400  # All poses together, and each but the last.
COMMON_LIMITS = dict(text=20, choice=3, count=2)  # What every face has room for.

# One face, as plain data. A new face puts its own in the client module as FACE; see docs/new-face.md.
# moods is always True: the watch holds a lasting mood and a newer message replaces the open one.
WINK = dict(
    target='Wink', ref='wink-main', label='金魚', moods=True, device='fr57047mm',
    text=24, choice=5, textWidthPx=300, choiceWidthPx=88,  # Tool policy, not pixel guarantees.
    replies=True, more=RELAY_LIMITS['more'], hold=HOLD_LIMIT,
    expressions=EXPRESSIONS, actions=ACTIONS, looks=LOOKS, lookHours=LOOK_HOURS, sights=SIGHTS, since=SINCE,
    gestures=dict(
        greet=dict(action='approach', expression='smile'),
        tease=dict(action='seek', expression='suppress_laugh'),
        celebrate=dict(action='play', expression='laugh'),
        relax=dict(action='rest', expression='sleepy'),
        leave=dict(action='retreat', expression='eyeroll')))
FACE_KEYS = set(WINK)
NAME = re.compile('[a-z][a-z0-9_]{0,31}')


def check_face(face):
    """Refuse a face description that breaks docs/expression-spec.md or that the tool could not use. Returns it."""
    def names(value):
        return all(isinstance(n, str) and NAME.fullmatch(n) for n in value)

    def valid():
        actions, expressions = face['actions'], face.get('expressions', ())
        return (not set(face)-FACE_KEYS and re.fullmatch('[A-Z][A-Za-z]{0,23}', face['target'])
                and re.fullmatch('[a-z][a-z0-9-]{0,40}-main', face['ref'])
                and all(type(face[k]) is int and COMMON_LIMITS[k] <= face[k] <= RELAY_LIMITS[k] for k in ('text', 'choice'))
                and face.get('more', 0) in (0, RELAY_LIMITS['more']) and 0 <= face.get('hold', 0) <= HOLD_LIMIT
                and actions and names(actions) and names(expressions)
                and all(names(face.get(k, ())) for k in ('looks', 'sights'))
                and all(isinstance(t, str) and t for d in (actions, *(face.get(k, {}) for k in ('looks', 'sights'))) for t in d.values())
                and (not expressions or 'deadpan' in expressions and set(expressions) <= set(EXPRESSIONS))
                and set(face['gestures']) == set(REACTIONS)
                and len({(g['action'], g.get('expression')) for g in face['gestures'].values()}) == len(REACTIONS)
                and all(set(g) <= {'action', 'expression'} and g['action'] in actions
                        and g.get('expression') in (expressions or (None,)) for g in face['gestures'].values()))
    try:
        ok = isinstance(face, dict) and face.get('moods') is True and valid()
    except (KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        raise ValueError('Invalid FACE')
    return face


def face_of(client):
    """The face a client module belongs to: its own FACE, or the one built in."""
    own = getattr(client, 'FACE', None)
    if own is not None:
        if check_face(own)['ref'] != client.REF:
            raise ValueError('FACE and REF differ')
        return own
    if client.REF == WINK['ref']:
        return WINK
    raise ValueError('Unknown target')


def display_profile(face):
    return dict(device=face.get('device', 'fr57047mm'), textWidthPx=face.get('textWidthPx', 300),
                choiceWidthPx=face.get('choiceWidthPx', 76), textLines=2, choiceLines=2,
                toolLimits=dict(text=face['text'], choice=face['choice'], count=2,
                                more=face.get('more', 0), hold=face.get('hold', 0)),
                standardRelayLimits=RELAY_LIMITS.copy(), replyDepth=int(face.get('replies', False)))


def abilities(level, face=WINK):
    """What a watch of this level can show. A watch that never reported one is level 0."""
    since = face.get('since', {})

    def known(names):
        return [name for name in names if since.get(name, 0) <= level]

    def limit(name):
        return face.get(name, 0) if known((name,)) else 0
    def told(name):
        return {k: face.get(name, {})[k] for k in known(face.get(name, {}))}
    return dict(expressions=known(face.get('expressions', ())), actions=told('actions'), looks=told('looks'),
                more=limit('more'), hold=limit('hold'))


def vibes(can, face=WINK):
    """The ready-made moods this watch can draw, each as its stages and hold. can comes from abilities."""
    def pose(text):
        action, expression = text.split('/')
        return dict(action=action, expression=expression) if action in can['actions'] and expression in can['expressions'] else None
    ready = {}
    for name, (_, own, held) in VIBES.get(face['ref'], {}).items():
        hold = [p for p in map(pose, held.split()) if p][:can['hold']]
        first, *rest = own.split()
        if pose(first):  # Without it, the mood is another one.
            stages = [dict(p, duration=VIBE_POSE) for p in map(pose, (first, *rest)) if p]
            stages[-1]['duration'] = VIBE_LASTS-VIBE_POSE*(len(stages)-1)
            ready[name] = dict(stages=stages, **({'hold': hold} if hold else {}))
    return ready


def unsupported(can, fields):
    """The first thing in a write that this watch cannot show: its field and what is allowed instead."""
    for part in (fields, *fields.get('stages', ()), *fields.get('hold', ()), *fields.get('later', ())):
        for field in ('expression', 'action', 'look'):
            if field in part and (not isinstance(part[field], str) or part[field] not in can[field+'s']):
                return field, list(can[field+'s'])
    for field in ('more', 'hold'):
        if field in fields and not can[field]:
            return field, []
    return None


SEALED_LIMIT = 4000


def is_sealed(text):
    """Whether these are words that wrist_seal.py has encrypted for the watch."""
    return isinstance(text, str) and re.fullmatch(r's1\.[A-Za-z0-9+/]{120,'+str(SEALED_LIMIT-8)+'}={0,2}', text) is not None


def dialogue(fields, limits, reply_limit=0, op=None):
    """Return only dialogue fields. Choice order also indexes optional local lines."""
    def valid(value, maximum):
        return (isinstance(value, str) and 0 < len(value) <= maximum
                and value.strip() == value and value.isprintable())

    message = {k: fields[k] for k in ('text', 'more', 'choices', 'replies', 'reactions') if k in fields}
    if is_sealed(message.get('text')):  # Only the tool and the watch can read it, so the tool has checked the words.
        if message.keys() & {'more', 'replies'} or message.get('choices', ['1', '2']) != ['1', '2']:
            raise ValueError('invalid_sealed')
        limits, reply_limit = dict(limits, text=SEALED_LIMIT, choice=1), reply_limit or 1
    if 'choices' in message and 'text' not in message:
        raise ValueError('question_requires_text')
    if 'text' in message or op in ('say', 'ask'):
        if op == 'act' or not valid(message.get('text'), limits['text']):
            raise ValueError('invalid_text')
    if 'more' in message:  # Read on the watch by holding the bubble. Zero where a face has no such page.
        if 'text' not in message or not limits.get('more') or not valid(message['more'], limits['more']):
            raise ValueError('invalid_more')
    if 'choices' in message or op == 'ask':
        choices = message.get('choices')
        # A line has none and a question two, on every face.
        if (op in ('act', 'say') or not isinstance(choices, list) or len(choices) != 2
                or not all(valid(c, limits['choice']) for c in choices)
                or len({c.lower() for c in choices}) != len(choices)):
            raise ValueError('invalid_choices')
    if 'replies' in message:
        lines = message['replies']
        if ('choices' not in message or not reply_limit or not isinstance(lines, list)
                or len(lines) != len(message['choices']) or not any(lines)
                or not all(line is None or valid(line, reply_limit) for line in lines)):
            raise ValueError('invalid_replies')
    if 'reactions' in message:
        gestures = message['reactions']
        if ('choices' not in message or not reply_limit or not isinstance(gestures, list)
                or len(gestures) != len(message['choices']) or not any(gestures)
                or not all(g is None or (isinstance(g, str) and g in REACTIONS) for g in gestures)):
            raise ValueError('invalid_reactions')
    return message


# The assistant's computer goes to sleep a few minutes after its last use, and the hook sleeps with it. On a day when nobody
# opens the chat, only the schedule wakes it, every five hours. So whatever it sends also covers the time until then, and
# whatever it says while awake comes before what it wrote ahead.
CHECK_GAP = 900          # Outside quiet hours the assistant looks at the watch this often.
MOOD_MARGIN = 600        # The hook wakes the assistant for a mood that is due within this many seconds.
MOOD_AHEAD = CHECK_GAP + MOOD_MARGIN  # Once awake it replaces one that is due before the next look, which saves a wake-up.
MOOD_FRESH = 5400        # An assistant that is awake replaces a mood of this age. Longer than MOOD_AHEAD, or it is due again at once.
MOOD_MINIMUM = 19800     # A required mood lasts until the schedule's next turn. What comes after MOOD_FRESH plays only while the assistant sleeps.
MESSAGE_GAP = 1800       # It speaks again this long after a message that is no longer waiting.
NEWS_SETTLED = 120       # It goes on from something it noted this long afterwards, so that several notes make one message.
LATER_LIMIT = 4          # Lines that one message may carry for the time when the assistant sleeps.
LATER_FIRST = MESSAGE_GAP + CHECK_GAP  # None goes out earlier. An assistant that is awake has spoken by then.
LATER_STEP = MESSAGE_GAP  # The least time between two of them.
LATER_LAST = 21600
LATER_PLAN = (3600, 7200, 11400, 16200)  # When they come, unless the assistant picks other times.
LATER_KEPT = 3600        # One that finds no watch within this time is dropped. On the watch it waits as long as any message.
GREETING_KEPT = 86400    # A long press waits this long for an answer.
ANSWER_KEPT = 86400      # The watch offers a question only until it runs out, but may be offline when the user answers.
AWAY = 2700              # A watch that has not fetched for this long is off, so nothing new is made for it.


SPOKEN = ('message', 'reply', 'news')


def waiting(state):
    """Whether the latest message still waits for its first display."""
    last = state.get('lastMessage')
    return bool(last and last['open'] and not last['shown'])


def message_due(state):
    """What the character has to say now: 'reply' once the user picked an option, 'news' when the assistant noted
    something after its last message, 'message' when no message waits to be seen and the last one is MESSAGE_GAP old,
    or None. A line written ahead does not count as speaking. Only a relay where a new message replaces the open
    one reports lastMessage. notes: when the assistant noted something."""
    now, last, answered = (state.get(k) for k in ('now', 'lastMessage', 'lastAnsweredAt'))
    if 'lastMessage' not in state or type(now) is not int:
        return None
    if type(answered) is int and (last is None or answered > last['at']):
        return 'reply'
    news = [at for at in state.get('notes', ()) if last is None or at >= last['at']]
    if news and now - min(news) >= NEWS_SETTLED:  # The first one counts, or a long chat would put it off for good.
        return 'news'
    if last and last.get('prepared'):
        return 'message'
    if waiting(state):
        return None
    return 'message' if last is None or now - last['at'] >= MESSAGE_GAP else None


def required_action(state, performance=None, margin=MOOD_MARGIN):
    """What the character needs now: 'mood', one of SPOKEN or None. A mood travels beside messages, so an
    open question does not block it. It is due when it ends or reaches MOOD_FRESH."""
    now = state.get('now')
    if not isinstance(state.get('busy'), bool) or type(now) is not int:
        return None
    ends, began = (performance.get(k) if isinstance(performance, dict) else None for k in ('expiresAt', 'startedAt'))
    if type(ends) is not int or min(ends, began + MOOD_FRESH if type(began) is int else ends) - now <= margin:
        return 'mood'
    return message_due(state)


def satisfies(required, op, fields):
    """Whether one write gives the character what it needs. A due message does not hold back an act."""
    if required in SPOKEN:
        return op in WRITE
    if op != 'act':
        return False
    if 'stages' in fields:
        return sum(stage['duration'] for stage in fields['stages']) >= MOOD_MINIMUM
    return bool(fields.keys() & {'action', 'expression'}) and fields.get('duration', 0) >= MOOD_MINIMUM


def next_step(state, results, quiet=False, required=None):
    """A pending result still needs processing during quiet hours. A required mood
    comes before any message. An open message blocks the next one, except at a relay that lets
    the new one replace it and therefore reports lastMessage."""
    if not isinstance(results, list) or not isinstance(state, dict):
        raise ValueError('Missing observation')
    if results:
        return 'process_results'
    if quiet:
        return 'wait'
    if required:
        return 'speak' if required in SPOKEN else 'perform'
    busy = state.get('busy')
    return 'ready' if busy is False or (busy is True and 'lastMessage' in state) else 'wait'


def next_reason(state, results, quiet=False, required=None):
    """One code for why next_step chose its step."""
    step = next_step(state, results, quiet, required)
    if step == 'process_results':
        return 'results_pending'
    if step in ('perform', 'speak'):
        return required+'_due'
    if step == 'ready':
        return 'message_waiting' if waiting(state) else 'ready'
    if 'lastMessage' not in state and state.get('busy') is True:
        return 'message_open'
    return 'quiet_hours' if quiet else 'state_unknown'


QUIET = re.compile(r'([01][0-9]|2[0-3]):([0-5][0-9])-([01][0-9]|2[0-3]):([0-5][0-9])')


def quiet_window(text):
    """Parse 'HH:MM-HH:MM' into start and end minutes of the day. The window may cross midnight."""
    match = QUIET.fullmatch(text) if isinstance(text, str) else None
    if not match or match.groups()[:2] == match.groups()[2:]:
        raise ValueError('quiet must look like 23:00-07:00')
    h1, m1, h2, m2 = (int(g) for g in match.groups())
    return h1*60 + m1, h2*60 + m2


def in_quiet(window, minute):
    start, end = window
    return start <= minute < end if start < end else (minute >= start or minute < end)


def available_gestures(face, activities):
    return {k: v.copy() for k, v in face['gestures'].items()
            if v['action'] in activities}


def resolve_gesture(face, activities, fields):
    if 'gesture' not in fields:
        return fields.copy()
    gesture = fields['gesture']
    mapping = available_gestures(face, activities)
    if not isinstance(gesture, str) or gesture not in mapping:
        raise ValueError('Unsupported gesture')
    if {'action', 'expression', 'duration'}.intersection(fields):
        raise ValueError('Use gesture alone')
    result = fields.copy()
    del result['gesture']
    result.update(mapping[gesture])
    return result


def pair_keys(face):
    """What names one pose: an action, and an expression where the face draws it separately."""
    return {'action', 'expression'} if face.get('expressions') else {'action'}


def stage_seconds(stages, face=WINK):
    """Explicit durations, bounded to fit one cached watch response. A stage may name a look."""
    pair = pair_keys(face)
    if not isinstance(stages, list) or not 1 <= len(stages) <= 6:
        raise ValueError('Provide 1 to 6 stages')
    total = 0
    for stage in stages:
        if (not isinstance(stage, dict) or set(stage)-{'look'} != pair | {'duration'}
                or type(stage['duration']) is not int or stage['duration'] < 1):
            raise ValueError('Each stage needs {}, and positive whole seconds'.format(' and '.join(sorted(pair))))
        total += stage['duration']
    if total > 86400:
        raise ValueError('Plan exceeds one day')
    return total


def check_hold(hold, face=WINK):
    """One action and expression for each long press in turn. The watch keeps them and starts over after the last."""
    if (not isinstance(hold, list) or not 1 <= len(hold) <= HOLD_LIMIT
            or any(not isinstance(item, dict) or set(item) != pair_keys(face) for item in hold)):
        raise ValueError('hold takes 1 to {} items, each with only {}'.format(HOLD_LIMIT, ' and '.join(sorted(pair_keys(face)))))


def check_later(later, limits, reply_limit=0, face=WINK):
    """Lines for the time when the assistant sleeps. Each says how many seconds after the message it comes, and is
    otherwise a say or an ask without a longer note."""
    allowed = {'after', 'text', 'choices', 'replies', 'reactions'} | pair_keys(face)
    earliest = LATER_FIRST
    if not isinstance(later, list) or not 1 <= len(later) <= LATER_LIMIT:
        raise ValueError('invalid_later')
    for line in later:
        if (not isinstance(line, dict) or set(line) - allowed or type(line.get('after')) is not int
                or not earliest <= line['after'] <= LATER_LAST):
            raise ValueError('invalid_later')
        dialogue(line, limits, reply_limit, 'ask' if 'choices' in line else 'say')
        earliest = line['after'] + LATER_STEP


def prepared_line(later, written, ended, seen, now):
    """Which line of `later` the watch gets now, as an index, or None. written: when their message came in. ended:
    when that message was over, or the user's latest answer if that came after it. seen: the watch's previous call."""
    due = [n for n, line in enumerate(later) if written + line['after'] <= now]
    if (not due or now >= written + later[due[-1]]['after'] + LATER_KEPT
            or any(now > written + line['after'] - CHECK_GAP for line in later[due[-1]+1:])  # The next one is close.
            or now < ended + CHECK_GAP   # An assistant that is awake is about to speak for itself.
            or now - seen >= AWAY):      # It learns only from this call that the watch is back.
        return None
    return due[-1]


def greeting_offer(state, results):
    """Offer a single ordinary act/say/ask per explicit, still-current greeting. Results come first."""
    if next_step(state, results) != 'ready' or state.get('greetingHandled'):
        return None
    intent = state.get('intent')
    if not isinstance(intent, dict) or not isinstance(intent.get('value'), dict):
        return None
    value = intent['value']
    now, expiry = state.get('now'), intent.get('expiresAt')
    revision, when = intent.get('revision'), value.get('occurredAt')
    if (value.get('intent') != 'greet' or any(type(n) is not int for n in (now, expiry, revision, when))
            or revision < 1 or not now - GREETING_KEPT < when <= now + 60 or now >= expiry):
        return None
    return dict(requestId='greet-'+str(revision), occurredAt=when, minutesAgo=max(0, now - when)//60, expiresAt=expiry)


PLAYED = ('pokes', 'feeds', 'calls')  # Holds on the character, food dropped in, holds on the water. Today, by the watch's own day.


def read_visit(query, face, now):
    """What a watch says when it calls: where its wearer last saw the character, and what they did with it
    today. query: its parameters as plain text. Each is None when it says nothing or
    names what the face does not have, which is no reason to hold back a message. Counts and names only: nothing here
    comes from a sensor, and no face may add such a thing."""
    def when(key):
        return min(int(query[key]), now) if re.fullmatch('[0-9]{1,10}', query.get(key, '')) else None
    at = when('lookAt')
    told = dict(look=dict(name=query['look'], at=at) if query.get('look') in face.get('looks', {}) and at is not None else None)
    counts, at = re.fullmatch(r'([0-9]{1,4})\.([0-9]{1,4})\.([0-9]{1,4})', query.get('played', '')), when('playedAt')
    saw = [name for name in face.get('sights', {}) if name in query.get('saw', '').split('.')]
    told['played'] = dict(zip(PLAYED, map(int, counts.groups())), saw=saw, at=at) if counts and at is not None else None
    return told
