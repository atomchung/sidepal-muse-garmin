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
WIDE = 0x2100  # From here on useDeviceFont in WristText.mc takes the font of the watch: Chinese, Japanese, Korean, symbols.
REPLY_LIMIT = 24  # replyLine in WristInteraction.mc drops a longer one.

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
FACE_KEYS = set(WINK) | {'letters'}
NAME = re.compile('[a-z][a-z0-9_]{0,31}')


def alphabetic(text):
    """Whether these are narrow letters only, so that more of them fit where a face says so in its letters."""
    return isinstance(text, str) and all(ord(c) < WIDE for c in text)


def check_face(face):
    """Refuse a face description that breaks docs/expression-spec.md or that the tool could not use. Returns it."""
    def names(value):
        return all(isinstance(n, str) and NAME.fullmatch(n) for n in value)

    def valid():
        actions, expressions = face['actions'], face.get('expressions', ())
        return (not set(face)-FACE_KEYS and re.fullmatch('[A-Z][A-Za-z]{0,23}', face['target'])
                and re.fullmatch('[a-z][a-z0-9-]{0,40}-main', face['ref'])
                and all(type(face[k]) is int and COMMON_LIMITS[k] <= face[k] <= RELAY_LIMITS[k] for k in ('text', 'choice'))
                and ('letters' not in face or set(face['letters']) == {'text', 'choice'} and all(
                    type(n) is int and face[k] <= n <= RELAY_LIMITS[k] for k, n in face['letters'].items()))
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
                                more=face.get('more', 0), hold=face.get('hold', 0),
                                **({'letters': dict(face['letters'])} if 'letters' in face else {})),
                standardRelayLimits=RELAY_LIMITS.copy(), replyDepth=int(face.get('replies', False)))


def letters_note(face):
    """What Muse has to know about the letters of this face, in one sentence."""
    return ('Words without any Chinese, Japanese, Korean or emoji may be longer: text up to {} characters, each choice {}, each reply {}.'
            .format(face['letters']['text'], face['letters']['choice'], max(face['text'], min(face['letters']['text'], REPLY_LIMIT))))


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
    letters = limits.get('letters', {})

    def valid(value, maximum, narrow=0):
        return (isinstance(value, str) and 0 < len(value) <= (max(maximum, narrow) if alphabetic(value) else maximum)
                and value.strip() == value and value.isprintable())

    message = {k: fields[k] for k in ('text', 'more', 'choices', 'replies', 'reactions') if k in fields}
    if is_sealed(message.get('text')):  # Only the tool and the watch can read it, so the tool has checked the words.
        if message.keys() & {'more', 'replies'} or message.get('choices', ['1', '2']) != ['1', '2']:
            raise ValueError('invalid_sealed')
        limits, letters, reply_limit = dict(limits, text=SEALED_LIMIT, choice=1), {}, reply_limit or 1
    if 'choices' in message and 'text' not in message:
        raise ValueError('question_requires_text')
    if 'text' in message or op in ('say', 'ask'):
        if op == 'act' or not valid(message.get('text'), limits['text'], letters.get('text', 0)):
            raise ValueError('invalid_text')
    if 'more' in message:  # Read on the watch by holding the bubble. Zero where a face has no such page.
        if 'text' not in message or not limits.get('more') or not valid(message['more'], limits['more']):
            raise ValueError('invalid_more')
    if 'choices' in message or op == 'ask':
        choices = message.get('choices')
        # A line has none and a question two, on every face.
        if (op in ('act', 'say') or not isinstance(choices, list) or len(choices) != 2
                or not all(valid(c, limits['choice'], letters.get('choice', 0)) for c in choices)
                or len({c.lower() for c in choices}) != len(choices)):
            raise ValueError('invalid_choices')
    if 'replies' in message:
        lines = message['replies']
        if ('choices' not in message or not reply_limit or not isinstance(lines, list)
                or len(lines) != len(message['choices']) or not any(lines)
                or not all(line is None or valid(line, reply_limit, min(letters.get('text', 0), REPLY_LIMIT)) for line in lines)):
            raise ValueError('invalid_replies')
    if 'reactions' in message:
        gestures = message['reactions']
        if ('choices' not in message or not reply_limit or not isinstance(gestures, list)
                or len(gestures) != len(message['choices']) or not any(gestures)
                or not all(g is None or (isinstance(g, str) and g in REACTIONS) for g in gestures)):
            raise ValueError('invalid_reactions')
    return message


# The assistant's computer goes to sleep a few minutes after its last use, and the hook sleeps with it. On a day when nobody
# opens the chat, only the schedule wakes it, once an hour. So whatever it sends also covers the time until then, with room
# for missed hours, and whatever it says while awake comes before what it wrote ahead.
CHECK_GAP = 900          # Outside quiet hours the assistant looks at the watch this often.
MOOD_MARGIN = 600        # The hook wakes the assistant for a mood that is due within this many seconds.
MOOD_AHEAD = CHECK_GAP + MOOD_MARGIN  # Once awake it replaces one that is due before the next look, which saves a wake-up.
MOOD_FRESH = 5400        # An assistant that is awake replaces a mood of this age. Longer than MOOD_AHEAD, or it is due again at once.
MOOD_MINIMUM = 19800     # A required mood outlasts a few missed wake-ups of the hourly schedule. What comes after MOOD_FRESH plays only while the assistant sleeps.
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


# The downloaded assistant and the relay use the same decision and message format.
NOTE_LIMIT, SUMMARY_LIMIT, ARC_SECONDS = 240, 360, 48*3600


def turn_key(ref, state, results):
    """An answer or another writer changes the draft. A note, clock tick or display does not."""
    import hashlib
    import json
    last = state.get('lastMessage') or {}
    answers = sorted((row['id'], row['answer']['label']) for row in results if row.get('answer'))
    changes = [ref, last.get('prepared') or last.get('id'), state.get('lastAnsweredAt'), answers]
    return hashlib.sha256(json.dumps(changes).encode()).hexdigest()[:20]


def live_bond(bond, row, now):
    """Project an ended story out of a read. Persist this only with the next write."""
    arc = bond.get('arc')
    if not arc:
        return bond
    ignored = row.get('choices') and row.get('shown') and 'answer' not in row and not row.get('open')
    dropped = arc.get('out') and row.get('answer') == arc['out']
    if ignored or dropped or now >= arc['since'] + ARC_SECONDS:
        return dict(bond, arc=None)
    return bond


def changed_bond(bond, change, face, item, now):
    result = dict(bond)
    if 'joke' in change:
        joke = change['joke'].strip()
        result['jokes'] = [*(j for j in bond.get('jokes', ()) if j != joke), joke][-3:]
    if 'arc' in change:
        old, arc = bond.get('arc'), change['arc']
        since = old['since'] if old and arc and old['topic'] == arc['topic'] else now
        result['arc'] = arc and dict(arc, since=since, last=[face, item])
    return result


def companion_turn(ref, seen, rows, journal, facts, bond, where, timezone, outcome):
    """Only facts needed to decide this turn. Rows are oldest first, pending answers stay separate."""
    from datetime import datetime, timedelta
    state, results = seen['state'], seen['results']
    now = state['now']
    local = lambda at: datetime.fromtimestamp(at, where)
    clock = local(now)
    hush = bool(seen['quiet'] and seen['quiet']['active'])
    pending = {r['id'] for r in results}
    sent = {r['id']: r['at'] for r in rows if r.get('id') in pending} if pending else {}
    inbox = []
    for result in results:
        item = dict(question=result.get('text'), status=result['status'])
        if result['id'] in sent:
            item['question_sent_at'] = local(sent[result['id']]).strftime('%Y-%m-%d %H:%M')
        answer = result.get('answer')
        if answer:
            item['answer'] = {k: answer[k] for k in ('label','plannedReply','plannedReaction') if k in answer}
            # An offline watch can deliver an answer hours after the press.
            if answer.get('answeredAt') is not None:
                item['answer']['relay_received_at'] = local(answer['answeredAt']).strftime('%Y-%m-%d %H:%M')
        inbox.append(item)
    press = None if hush else greeting_offer(state, [])
    if press:
        press = {k: press[k] for k in ('requestId', 'minutesAgo')}
    # Play is an invitation. An answer, new fact or the regular speech deadline still takes precedence.
    due = None if hush else ('reply' if any(r.get('answer') for r in results) else message_due(state))
    mood = not hush and seen['required'] == 'mood'
    if press:
        press['canGesture'] = not (due or mood or (state.get('lastMessage') or {}).get('open'))
    since = (clock-timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0).timestamp()
    today = [r for r in facts if since <= r['at'] <= now]
    summary = next((r['text'] for r in reversed(today) if r.get('summary') and local(r['at']).date() == clock.date()), None)
    def line(row):
        return ' '.join(filter(None, (local(row['at']).strftime('%m-%d %H:%M'), row['text'],
                                     '['+'/'.join(row['choices'])+']' if row.get('choices') else '',
                                     '(prepared)' if row.get('prepared') else '', outcome(row))))
    recent = [r for r in rows[-12:] if r.get('id') not in pending]
    # A busy evening can crowd out the one thing the wearer chose. Keep it in
    # chronological order for one more local day, never as a new request.
    if len(rows) > 12 and not any(r.get('answer') for r in recent):
        # Use the relay's original order even for two questions in the same
        # second. A late delivery cannot make an older choice more recent.
        awaiting = {r['id'] for r in results if r.get('answer')}
        choice = next((r for r in reversed(rows) if r.get('answer') or r.get('id') in awaiting), None)
        if (choice and choice.get('id') not in pending and awaiting <= sent.keys()
                and choice['at'] <= now and local(choice['at']).date() >= clock.date() - timedelta(days=1)):
            recent = [choice] + recent[-11:]
    history = [line(r) for r in recent]
    notes = dict(summary=summary, today=[line(r) for r in today if not r.get('summary')][-12:], jokes=bond.get('jokes', []))
    # Keep whole facts, newest first in the budget. Never truncate answers.
    while sum(map(len, notes['today'])) > 1350:
        notes['today'].pop(0)
    arc = bond.get('arc')
    if arc:
        notes['arc'] = dict(topic=arc['topic'], next=arc.get('next'), hoursLeft=-(-(arc['since']+ARC_SECONDS-now)//3600))
    look, played = seen.get('look'), seen.get('played')
    avoid = {k: [r[k] for r in journal if k in r and 'error' not in r][-3:] for k in ('vibe','expression')}
    return dict(turn_id=turn_key(ref, state, results), local_time=clock.strftime('%Y-%m-%d %a %H:%M'), timezone=timezone,
                quiet=seen['quiet'] and seen['quiet']['window'], quiet_now=hush,
                next='wait' if hush else 'reply' if due == 'reply' else 'speak' if due else 'perform' if mood else 'optional',
                required=due, mood_due=mood, waiting=waiting(state), inbox=inbox, greeting=press, notes=notes,
                history=history, avoid=avoid, watch=dict(level=seen['level'], replies=seen['canBranch'], reactions=seen['canReact'],
                    look=look and look.get('name'), mood={k:v for k,v in (seen.get('performance') or {}).items() if k in ('action','expression','look')},
                    interactions=played and {k:played[k] for k in (*PLAYED,'saw') if k in played}))


def choice_reactions(part, available):
    """Keep authored gestures in option order. Give unassigned sides distinct offline moves."""
    if not isinstance(part, dict) or not part.get('choices') or len(available) < 2:
        return part
    pair = part.get('reactions', [None, None])
    if not isinstance(pair, list) or len(pair) != 2 or any(
            g is not None and (not isinstance(g, str) or g not in available) for g in pair):
        raise ValueError('invalid_reactions')
    first, second = pair
    if first is None:
        first = next(g for g in available if g != second)
    if second is None or second == first:
        second = next(g for g in available if g != first)
    return dict(part, reactions=[first, second])


def watch_plan(fields, turn, can, face):
    """Turn a single update into existing checked message/mood commands. No writes here."""
    if fields.get('turn_id') != turn['turn_id']:
        raise ValueError('turn_changed')
    if turn['quiet_now']:
        raise ValueError('quiet_hours')
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_:-]{0,63}', fields.get('requestId', '')):
        raise ValueError('invalid_request_id')
    greeting = turn.get('greeting')
    if (greeting and fields['requestId'] != greeting['requestId']) or (
            not greeting and re.fullmatch(r'greet-[0-9]+', fields['requestId'])):
        raise ValueError('greeting_changed')
    content = {k:v for k,v in fields.items() if k not in ('turn_id','note','summary','bond')}
    speech = 'text' in content
    if not speech and turn['required']:
        raise ValueError('message_due')
    if not set(content) & {'text','vibe','stages','action','expression','look','hold','duration'}:
        raise ValueError('empty_update')
    if speech and turn.get('watch', {}).get('reactions'):
        available = available_gestures(face, can['actions'])
        content = choice_reactions(content, available)
        if isinstance(content.get('later'), list):
            content['later'] = [choice_reactions(line, available) for line in content['later']]
    # A brief gesture need not replace hours of existing mood or reset the speech clock.
    if (greeting and not speech and not turn['mood_due'] and 'bond' not in fields
            and set(content) & {'action','expression'} and not set(content)-{'requestId','action','expression'}):
        if not greeting.get('canGesture', True):
            raise ValueError('message_waiting')
        return 'act', content, None
    mood = {k:content.pop(k) for k in ('vibe','duration','stages','hold','look') if k in content}
    if 'stages' in mood and ('vibe' in mood or 'duration' in mood):
        raise ValueError('invalid_sequence')
    filled = None
    if 'stages' not in mood:
        if not mood.get('vibe') and not mood.get('duration') and (turn['mood_due'] or mood or not speech):
            ready = vibes(can, face)
            if ready:
                previous = turn['avoid']['vibe'][-1:]
                filled = next((k for k in ('curious','focused','teasing',*ready) if k in ready and k not in previous), next(iter(ready)))
                mood['vibe'] = filled
            else:
                filled = next(iter(can['actions']))
                mood.update(action=filled, duration=VIBE_LASTS)
        if mood:
            for key in ('action', 'expression'):
                # The first swim after a line must not reverse an explicit approach or retreat.
                if key in content and (not speech or 'vibe' not in mood or key == 'action'):
                    mood[key] = content[key]
            if 'duration' in mood and 'vibe' not in mood:
                mood.setdefault('action', next(iter(can['actions'])))
    if not speech:
        if set(content)-{'requestId','action','expression'} or 'bond' in fields or ('stages' in mood and len(content)>1):
            raise ValueError('message_fields_require_text')
        return 'act', dict(mood, requestId=content['requestId']), filled
    if mood:
        content['mood'] = mood
    return 'ask' if 'choices' in content else 'say', content, filled


"""Words that only the assistant and the watch can read. The relay between them stores and forwards what it cannot open.

Each side makes a P-256 key pair when they pair and hands over the public half through the relay. ECDH and HMAC-SHA256
give both the same keys. A message is encrypted with AES-256-CBC, then authenticated with HMAC-SHA256. Only the
standard library, because nobody can install packages where the assistant runs. watch/Seal.mc is the other end.

The relay passes the public keys on, so one that is changed to swap them during a pairing could read along. The letters
in the QR code of the watch give that away: they stand for its key and do not come through the relay. Digits typed by
hand leave them out. What is already stored, and a pairing made before the change, stay closed either way.
"""
import base64
import hashlib
import hmac
import secrets


MARK = 's1.'
BLOCK, STEP, TAG = 16, 64, 16  # Words are filled up to a multiple of STEP bytes, which hides how long they are.
WORDS = ('text', 'more', 'choices', 'replies')

PRIME = 2**256-2**224+2**192+2**96-1
ORDER = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
CURVE_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
BASE = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


def add_points(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1]+b[1]) % PRIME == 0:
            return None
        slope = (3*a[0]*a[0]-3)*pow(2*a[1], -1, PRIME)
    else:
        slope = (b[1]-a[1])*pow(b[0]-a[0], -1, PRIME)
    x = (slope*slope-a[0]-b[0]) % PRIME
    return x, (slope*(a[0]-x)-a[1]) % PRIME


def multiply(number, point):
    result = None
    while number:
        if number & 1:
            result = add_points(result, point)
        point, number = add_points(point, point), number >> 1
    return result


def new_private():
    return base64.b64encode((1+secrets.randbelow(ORDER-1)).to_bytes(32, 'big')).decode()


def public_of(private):
    """64 bytes in base64: x, then y, each with its highest byte first."""
    x, y = multiply(int.from_bytes(base64.b64decode(private), 'big'), BASE)
    return base64.b64encode(x.to_bytes(32, 'big')+y.to_bytes(32, 'big')).decode()


def read_public(key):
    """The point, refused when it is not on the curve: such a key could make a secret that others can guess."""
    raw = base64.b64decode(key, validate=True) if isinstance(key, str) else b''
    point = int.from_bytes(raw[:32], 'big'), int.from_bytes(raw[32:], 'big')
    if (len(raw) != 64 or max(point) >= PRIME
            or (point[1]*point[1]-point[0]**3+3*point[0]-CURVE_B) % PRIME):
        raise ValueError('invalid_public_key')
    return point


def print_of(key):
    """Twelve letters that stand for a public key. The watch shows them inside its QR code, past the relay."""
    digest = hmac.digest(b'sidepal code 1', base64.b64decode(key), 'sha256')
    return base64.b32encode(digest[:10]).decode()[:12]


def agree(private, watch, assistant, theirs):
    """The three keys of one pairing. theirs is the public key of the other side: watch or assistant."""
    x = multiply(int.from_bytes(base64.b64decode(private), 'big'), read_public(theirs))[0]
    root = hmac.digest(b'sidepal words 1', x.to_bytes(32, 'big'), 'sha256')
    both = base64.b64decode(watch)+base64.b64decode(assistant)
    return {name: base64.b64encode(hmac.digest(root, name.encode()+both+b'\x01', 'sha256')).decode()
            for name in ('encrypt', 'check', 'start')}


def make_box():
    box, p, q = [0]*256, 1, 1
    while True:
        p ^= (p << 1 ^ (0x1b if p & 128 else 0)) & 255
        for shift in (1, 2, 4):
            q ^= q << shift & 255
        q ^= 9 if q & 128 else 0
        spread = q*0x101
        box[p] = (q ^ spread >> 7 ^ spread >> 6 ^ spread >> 5 ^ spread >> 4) & 255 ^ 0x63
        if p == 1:
            box[0] = 0x63
            return bytes(box)


BOX = make_box()
UNBOX = bytes(BOX.index(n) for n in range(256))
ROWS = [(n+4*(n % 4)) % 16 for n in range(16)]  # Where each byte of a block comes from when its rows shift.
UNROWS = [ROWS.index(n) for n in range(16)]


def times(a, b):
    """Multiply in the field of AES."""
    result = 0
    while b:
        result ^= a if b & 1 else 0
        a, b = (a << 1 ^ (0x11b if a & 128 else 0)), b >> 1
    return result


TIMES = {n: bytes(times(value, n) for value in range(256)) for n in (2, 3, 9, 11, 13, 14)}


def round_keys(key):
    words, factor = [key[n:n+4] for n in range(0, 32, 4)], 1
    while len(words) < 60:
        word = words[-1]
        if len(words) % 8 == 0:
            word = bytes(BOX[b] for b in word[1:]+word[:1])
            word, factor = bytes([word[0] ^ factor])+word[1:], times(factor, 2)
        elif len(words) % 8 == 4:
            word = bytes(BOX[b] for b in word)
        words.append(bytes(a ^ b for a, b in zip(words[-8], word)))
    return [b''.join(words[n:n+4]) for n in range(0, 60, 4)]


def xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def mix(block, factors):
    table = [TIMES.get(f) for f in factors]
    out = bytearray()
    for start in range(0, 16, 4):
        for row in range(4):
            value = 0
            for n in range(4):
                byte, lookup = block[start+n], table[(n-row) % 4]
                value ^= lookup[byte] if lookup else byte
            out.append(value)
    return bytes(out)


def encrypt_block(keys, block):
    block = xor(block, keys[0])
    for number, key in enumerate(keys[1:], 1):
        block = bytes(BOX[block[n]] for n in ROWS)
        block = xor(block if number == 14 else mix(block, (2, 3, 1, 1)), key)
    return block


def decrypt_block(keys, block):
    for number in range(14, 0, -1):
        block = xor(block, keys[number])
        block = block if number == 14 else mix(block, (14, 11, 13, 9))
        block = bytes(UNBOX[block[n]] for n in UNROWS)
    return xor(block, keys[0])


def encrypt(key, start, plain):
    keys, out = round_keys(key), [start]
    for n in range(0, len(plain), BLOCK):
        out.append(encrypt_block(keys, xor(plain[n:n+BLOCK], out[-1])))
    return b''.join(out[1:])


def decrypt(key, start, secret):
    keys, blocks = round_keys(key), [start]+[secret[n:n+BLOCK] for n in range(0, len(secret), BLOCK)]
    return b''.join(xor(decrypt_block(keys, block), before) for before, block in zip(blocks, blocks[1:]))


def seal(keys, part, name):
    """One line in the form that the relay gets: the words in one sealed text, and choices that only say there are two.
    The same line under the same name always looks the same, so that a request can be sent again."""
    if not part.keys() & set(WORDS):
        return part
    choices, replies = part.get('choices') or ['', ''], part.get('replies') or ['', '']
    lines = [part.get('text'), part.get('more') or '', *choices, *(line or '' for line in replies)]
    if not lines[0] or len(lines) != 6 or any('\n' in line for line in lines):  # One line each, or none of it leaves.
        raise ValueError('invalid_text')
    plain = '\n'.join(lines).encode()
    plain += b'\n'*(-len(plain) % STEP)
    code = {name: base64.b64decode(key) for name, key in keys.items()}
    start = hmac.digest(code['start'], name.encode()+b'\n'+plain, 'sha256')[:BLOCK]
    body = start+encrypt(code['encrypt'], start, plain)
    body += hmac.digest(code['check'], body, 'sha256')[:TAG]
    hidden = {k: v for k, v in part.items() if k not in WORDS}
    return dict(hidden, text=MARK+base64.b64encode(body).decode(), **({'choices': ['1', '2']} if 'choices' in part else {}))


def unseal(keys, text):
    """The words of one sealed text as the fields they came from. ValueError when it was changed or is not for these keys."""
    raw = base64.b64decode(text[len(MARK):], validate=True)
    body, tag = raw[:-TAG], raw[-TAG:]
    if (len(body) <= BLOCK or len(body) % BLOCK
            or not hmac.compare_digest(tag, hmac.digest(base64.b64decode(keys['check']), body, 'sha256')[:TAG])):
        raise ValueError('sealed_for_another_pairing')
    lines = decrypt(base64.b64decode(keys['encrypt']), body[:BLOCK], body[BLOCK:]).decode().split('\n')
    lines += ['']*(6-len(lines))
    return dict(text=lines[0], **({'more': lines[1]} if lines[1] else {}), **({'choices': lines[2:4]} if lines[2] else {}),
                **({'replies': [line or None for line in lines[4:6]]} if any(lines[4:6]) else {}))


def seal_body(keys, body):
    """A request with every line in it sealed. Muse picks the name of a request and may put its subject there, so
    another one goes out. The name of a greeting comes from the relay and says nothing."""
    name = body.get('requestId', '')
    body = seal(keys, body, name)
    if name and not (name.startswith('greet-') and name[6:].isascii() and name[6:].isdigit()):
        body = dict(body, requestId='r-'+hmac.digest(base64.b64decode(keys['start']), b'name\n'+name.encode(), 'sha256').hex()[:32])
    if 'later' in body:
        body['later'] = [seal(keys, line, name+'/'+str(n)) for n, line in enumerate(body['later'])]
    return body


def open_answer(keys, value):
    """What the relay said, with every sealed line in it readable again, and the answer under its own name."""
    if isinstance(value, list):
        return [open_answer(keys, item) for item in value]
    if not isinstance(value, dict):
        return value
    value = {k: open_answer(keys, v) for k, v in value.items()}
    if is_sealed(value.get('text')):
        try:
            words = unseal(keys, value['text'])
        except ValueError:
            words = dict(text='(unreadable)')
        replies, choices = words.pop('replies', None), words.get('choices')
        value = {k: v for k, v in value.items() if k not in WORDS}  # Words beside the sealed ones are not from Muse.
        value.update(words)
        answer = value.get('answer')
        if choices and isinstance(answer, str):
            value['answer'] = choices[('1', '2').index(answer)]
        elif choices and isinstance(answer, dict):
            index = (0, 1).index(answer['choiceIndex'])
            value['answer'] = dict(answer, label=choices[index],
                                   **({'plannedReply': replies[index]} if replies and replies[index] else {}))
    return value


from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError


def toolkit(client):
    """Muse wrist toolkit. Use alongside the paired wink_muse client, or build as one file."""
    from contextlib import contextmanager
    import fcntl
    import hashlib
    import json
    import os
    import re
    import sys
    import time
    from urllib.error import HTTPError, URLError

    JOURNAL_LIMIT = 2000
    RECENT = 8
    HISTORY = 60        # Messages in one turn, about two days. Every turn pays for them; history <day> reads the ones before.
    HINTS = {
        'turn_changed': 'Since the turn that this message was written from, the user answered, or you said something else, maybe in another chat, or this message did arrive. Run turn again and write from what it shows now.',
        'interaction_in_progress': 'A message is still open on the watch. Run turn and wait for its answer or expiry; do not resend.',
        'message_waiting': 'A message is still open on the watch, and a short cue without text would replace it. Use act with a duration, or send say or ask.',
        'request_id_conflict': 'This requestId was already used with other content. Resend the original content, or use a new requestId for a new message.',
        'greeting_changed': 'The greeting is no longer current. Run turn and use its greeting.requestId, or stay silent.',
        'branch_face_required': 'The watch has not reported reply support. Drop replies, or wait for the next sync.',
        'reaction_face_required': 'The watch has not reported reaction support. Drop reactions, or wait for the next sync.',
        'unsupported_expression': 'This watch does not have that expression. Choose one from allowed.',
        'unsupported_action': 'This watch does not have that action. Choose one from allowed.',
        'unsupported_look': 'This watch does not have that look. Choose one from allowed, or leave look out when allowed is empty.',
        'unsupported_more': 'The watch face installed now cannot open a longer note. Leave more out.',
        'unsupported_hold': 'The watch face installed now keeps its own reactions to a long press. Leave hold out.',
        'unsupported_vibe': 'This watch has no such vibe. Choose one from allowed, or give action, expression and duration yourself.',
        'invalid_choices': 'say takes no choices. ask takes exactly two different ones, short enough for this face. There is no single button.',
        'invalid_reactions': 'reactions takes two entries in choice order, each null or a gesture named in options.ask_with_follow_up. They are neither expressions nor actions.',
        'invalid_replies': 'replies takes two entries in choice order, each null or a line no longer than text may be.',
        'invalid_later': 'Give later as in options: each line has its own text and "after" in whole seconds from now, inside the range there and at least 1800 after the line before it.',
        'later_in_quiet_hours': 'A line written ahead would come during quiet hours. Give it a smaller "after", or leave it out.',
        'question_frequency_limit': 'Questions are rate limited. Use say or act, or stay silent; ask again after retryAfter seconds.',
        'unauthorized': 'The pairing is no longer valid. Tell the user; pair again only when they ask.',
        'not_paired': 'This face is not paired here. Tell the user; pair only when they ask.',
        'interaction_not_found': 'That item does not exist for this pairing. Run turn.',
        'no_terminal_result': 'That item has no answer or expiry yet. Keep it and run turn later.',
        'storage_unavailable': 'The relay is busy. Retry the same command later with the same requestId and content.',
    }
    STATUS_HINTS = {401: HINTS['unauthorized'], 404: 'Run turn; that item or route does not exist.',
                    409: 'The relay state changed. Run turn before writing again.', 410: 'That item is gone. Run turn.',
                    422: 'The relay rejected the content. Compare it with the options from turn.',
                    429: HINTS['question_frequency_limit'], 503: HINTS['storage_unavailable']}
    def require(ok, message):
        if not ok:
            raise ValueError(message)


    class Refused(Exception):
        """A relay refusal, already described for Muse by explain()."""
        def __init__(self, info):
            super().__init__(info['error'])
            self.info = info


    class Unsupported(ValueError):
        """A name or field the watch cannot show, with what it can show instead."""
        def __init__(self, field, allowed):
            super().__init__('Unsupported '+field)
            code='unsupported_'+field
            self.info=dict(error=code,allowed=allowed,next=HINTS[code])


    def check_supported(can, fields):
        problem=unsupported(can,fields)
        if problem:
            raise Unsupported(*problem)


    def face_data():
        return face_of(client)


    def profile():
        """What this face can show, for the catalog and for checking a write."""
        face=face_data()
        target,display=face['target'],display_profile(face)
        limits='{text} characters, choices up to {choice} each'.format(**display['toolLimits'])
        if 'letters' in face:
            limits+='. '+letters_note(face)
        pose='/'.join(sorted(pair_keys(face),reverse=True))
        advanced=dict(stages='act only, 1..6 explicit {}/duration, total <=86400s, plays in order'.format(pose),
                      duration='1..86400 seconds; allowed while a message is open',
                      later='say and ask without duration, 1..{} lines for the time when you sleep, after {}..{} seconds'.format(LATER_LIMIT,LATER_FIRST,LATER_LAST))
        if face.get('replies'):
            advanced['replies']='ask only without duration, optional array in choice order, use null for a silent side, omit for both silent, requires observe.canBranch'
        if face.get('hold'):
            advanced['hold']='act with duration or stages, 1..{} {} for the long presses that follow'.format(face['hold'],'expression/action pairs' if face.get('expressions') else 'actions')
        if face.get('looks'):
            advanced['looks']=face['looks']
        return dict(target=target, display=display, activities=face['actions'], expressions=face.get('expressions',()),
                    independentExpression=bool(face.get('expressions')), limits=limits, advanced=advanced)


    def read(op, item=None):
        route='/interactions/'
        if op in ('results','context'):
            return client.call(route+op+'?conversationRef='+client.REF)
        require(op in ('get','ack') and isinstance(item,str) and re.fullmatch('[a-f0-9]{32}',item),'Invalid operation or id')
        if op=='get':
            return client.call(route+item)
        return client.call(route+item+'/ack','PUT')


    def placeholders(value):
        """True while a template placeholder such as '<text>' is still in the JSON."""
        if isinstance(value, str):
            return value.startswith('<') and value.endswith('>')
        if isinstance(value, (list, tuple)):
            return any(placeholders(v) for v in value)
        if isinstance(value, dict):
            return any(placeholders(v) for v in value.values())
        return False


    def without_silence(part):
        """A message without the follow-ups that Muse left empty on both sides."""
        return {k:v for k,v in part.items() if k not in ('replies','reactions') or v!=[None,None]}


    def with_vibe(fields, can, face):
        """A mood with its ready-made part filled in. Whatever Muse gives beside the name of a vibe counts: a pose and a
        look for the first stage, since a look that fits now need not fit hours later, and a duration for the first pose alone."""
        ready=vibes(can,face)

        def named(part):
            if not isinstance(part['vibe'],str) or part['vibe'] not in ready:
                raise Unsupported('vibe',list(ready))
            return ready[part['vibe']]

        def first_pose(part):
            """What a vibe is at first, in a stage or for a duration of its own."""
            if not isinstance(part,dict) or 'vibe' not in part:
                return part
            pose={k:v for k,v in named(part)['stages'][0].items() if k!='duration'}
            return {**pose,**{k:v for k,v in part.items() if k!='vibe'}}
        if 'stages' in fields:
            require('vibe' not in fields,'With stages, each stage has its own vibe')
            stages=fields['stages'] if isinstance(fields['stages'],list) else []
            filled=dict(fields,stages=[first_pose(stage) for stage in stages])
            own=named(stages[0]) if stages and isinstance(stages[0],dict) and 'vibe' in stages[0] else {}
        elif 'vibe' not in fields:
            return fields
        elif 'duration' in fields:
            filled,own=first_pose(fields),named(fields)
        else:
            own=named(fields)
            first={k:fields[k] for k in ('action','expression','look') if k in fields}
            filled={k:v for k,v in fields.items() if k not in ('vibe','look','action','expression')}
            filled['stages']=[{**stage,**({} if n else first)} for n,stage in enumerate(own['stages'])]
        return {**{k:own[k] for k in ('hold',) if k in own},**filled}  # Of several stages, the user is around for the first.


    def split(op, fields):
        """One command as the writes behind it, in the order they go out: the mood a message brings along, then the message."""
        require(op in WRITE and isinstance(fields,dict),'Expected act, say or ask with JSON')
        require(not placeholders(fields),'Replace every <placeholder> from the template first')
        if 'mood' not in fields:
            return [(op,fields)]
        require(op!='act','mood goes with say or ask. An act is a mood by itself.')
        mood=dict(vibe=fields['mood']) if isinstance(fields['mood'],str) else fields['mood']
        require(isinstance(mood,dict) and not mood.keys()&{'requestId','turn','text'} and mood.keys()&{'vibe','duration','stages'},
                'mood takes the name of a vibe, or the JSON of options.mood or options.scenes without its requestId')
        return [('act',dict(mood,requestId=('mood-'+str(fields.get('requestId')))[:80])),
                (op,{k:v for k,v in fields.items() if k!='mood'})]


    def writes(op, fields, can=None, quiet_at=None):
        """Everything one command sends, checked: operation, what Muse gave, route and body. can: what this watch can show."""
        return [(name,part,*build(name,part,can,quiet_at)) for name,part in split(op,fields)]


    def preview(op, fields):
        """What one command would send, without sending it."""
        *mood,(_,_,_,body)=writes(op,fields)
        return dict(target=profile()['target'],sent=False,preview=body,**({'mood':mood[0][3]} if mood else {}))


    def build(op, fields, can=None, quiet_at=None):
        require(op in WRITE and isinstance(fields,dict),'Expected act, say or ask with JSON')
        require(not placeholders(fields),'Replace every <placeholder> from the template first')
        fields={k:v for k,v in fields.items() if k!='turn'}  # For this tool only. See moment().
        face,current = face_data(),profile()
        if op=='act':
            fields=with_vibe(fields,can or abilities(LEVEL,face),face)
        else:
            fields=without_silence(fields)
            if isinstance(fields.get('later'),list):
                fields['later']=[without_silence(part) if isinstance(part,dict) else part for part in fields['later']]
        limits=current['display']['toolLimits']
        fields = resolve_gesture(face, current['activities'], fields)
        if op=='act' and 'stages' in fields:
            require(set(fields)-{'hold'}=={'requestId','stages'} and isinstance(fields['requestId'],str)
                    and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_:-]{0,79}',fields['requestId']),
                    'Stages are a standalone act; only hold can go with them')
            stage_seconds(fields['stages'],face)
            if 'hold' in fields:
                check_hold(fields['hold'],face)
            check_supported(abilities(LEVEL,face),fields)
            return '/interactions/express',dict(fields,conversationRef=client.REF)
        allowed={'requestId','action','duration','look','hold','text','choices','replies','reactions'}
        if face.get('expressions'):
            allowed.add('expression')
        if 'duration' not in fields:
            allowed|={'more'} if op=='act' else {'more','later'}
        reply_limit=limits['text'] if current['display']['replyDepth'] and 'duration' not in fields else 0
        dialogue(fields, limits, reply_limit, op)
        if 'reactions' in fields:
            gestures=available_gestures(face, current['activities'])
            require(all(g is None or g in gestures for g in fields['reactions']), 'invalid_reactions')
        require(not fields.keys()-allowed,'Unsupported field for this tool or character')
        if 'later' in fields:
            check_later(fields['later'],limits,reply_limit,face)
            for line in fields['later']:  # Only this tool knows the quiet hours. The relay sends a line at its time.
                quiet=quiet_at(line['after']) if quiet_at else quiet_status(int(time.time())+line['after'])
                require(not (quiet and quiet['active']),'later_in_quiet_hours')
        key=fields.get('requestId')
        require(isinstance(key,str) and re.fullmatch('[a-zA-Z0-9_:-]{1,80}',key),'Provide a stable requestId')
        if op=='act':
            require('action' in fields or 'expression' in fields,'Missing action or expression')
        if 'hold' in fields:
            check_hold(fields['hold'],face)
        check_supported(abilities(LEVEL,face),fields)
        body=dict(fields,conversationRef=client.REF)
        if 'duration' in fields:
            require(('expression' in fields or 'action' in fields) and type(fields['duration']) is int
                    and 1<=fields['duration']<=86400,'Invalid performance duration')
            return '/interactions/express',body
        require(not {'look','hold'}&set(fields),'look and hold belong to a mood; add duration')
        if face.get('expressions'):
            body.setdefault('expression','deadpan')
        body['ttlSec']=3600  # The next message replaces this one. The hour only matters when none comes.
        return '/interactions',body


    def write_private(path, text):
        """Replace a file in the client's private folder in one step."""
        client.HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_name(path.name+'.tmp')
        tmp.write_text(text)
        os.replace(tmp, path)


    def load_settings():
        path = client.HOME/'settings.json'
        return json.loads(path.read_text()) if path.is_file() else {}


    def zone(name):
        """A tzinfo for an IANA name such as Asia/Tokyo or a fixed offset such as +08:00."""
        from datetime import timedelta, timezone
        match = re.fullmatch(r'([+-])([01][0-9]|2[0-3]):([0-5][0-9])', name) if isinstance(name, str) else None
        if match:
            sign = 1 if match[1] == '+' else -1
            return timezone(sign*timedelta(hours=int(match[2]), minutes=int(match[3])))
        try:
            from zoneinfo import ZoneInfo
            return ZoneInfo(name)
        except (ImportError, KeyError, ValueError, TypeError, OSError):
            raise ValueError('Unknown timezone; use an IANA name such as Asia/Tokyo or an offset such as +08:00') from None


    def save_settings(fields):
        """Store quiet hours as {"quiet": "23:00-07:00", "timezone": "Asia/Tokyo"}. {} clears them."""
        require(isinstance(fields, dict) and not fields.keys()-{'quiet', 'timezone'}, 'Settings take quiet and timezone')
        if 'quiet' in fields:
            quiet_window(fields['quiet'])
            require('timezone' in fields, 'quiet needs a timezone')
        if 'timezone' in fields:
            zone(fields['timezone'])
        write_private(client.HOME/'settings.json', json.dumps(fields, ensure_ascii=False)+'\n')
        return fields


    def quiet_status(now):
        """Quiet hours at the relay's clock, or None when none are set."""
        settings = load_settings()
        if not settings.get('quiet'):
            return None
        from datetime import datetime
        local = datetime.fromtimestamp(now if type(now) is int else int(time.time()), zone(settings['timezone']))
        return dict(window=settings['quiet'], timezone=settings['timezone'], localTime=local.strftime('%H:%M'),
                    active=in_quiet(quiet_window(settings['quiet']), local.hour*60 + local.minute))


    def until_quiet(now):
        """Seconds until quiet hours begin, or None when none are set."""
        quiet = quiet_status(now)
        if not quiet or quiet['active']:
            return quiet and 0
        minute = int(quiet['localTime'][:2])*60 + int(quiet['localTime'][3:])
        return (quiet_window(quiet['window'])[0] - minute) % 1440 * 60


    @contextmanager
    def alone():
        """One process at a time changes the files here. Muse may run this tool from several chats at once."""
        with (client.HOME/'lock').open('a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            yield


    def saved(name):
        """The rows of one of this face's files, oldest first."""
        path = client.HOME/name
        rows = []
        if path.is_file():
            for line in path.read_text().splitlines():
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        return rows


    def write_rows(name, rows):
        write_private(client.HOME/name, ''.join(json.dumps(row, ensure_ascii=False)+'\n' for row in rows))


    def recent(limit=RECENT):
        """The latest journal entries, oldest first. limit 0 returns all of them."""
        rows = saved('journal.jsonl')
        return rows[-limit:] if limit else rows


    def kept():
        """The messages this folder remembers, by id, without asking the relay."""
        rows = {row['id']: {k: row[k] for k in ('id', 'at', 'text', 'choices') if k in row} for row in recent(0)
                if row.get('op') in WRITE and row.get('id') and row.get('text') and 'error' not in row}
        rows.update((row['id'], row) for row in saved('history.jsonl'))
        return rows


    def messages():
        """Every message sent to the user's watch, oldest first, with what became of it.

        The relay knows what the watch showed and what the user picked, but forgets a pairing once a
        new one replaces it. The copy here outlives new pairings and new versions of this tool."""
        with alone():
            rows = kept()
            # Displays and answers can reach the relay long after the message did.
            after = max([row['at'] for row in rows.values() if 'shown' in row], default=0)-86400
            try:
                fresh = client.call('/interactions/history?conversationRef={}&after={}'.format(client.REF, max(0, after)))['messages']
            except (OSError, ValueError, KeyError):
                fresh = []
            rows.update((row['id'], row) for row in fresh)
            rows = sorted(rows.values(), key=lambda row: row['at'])
            if fresh:
                write_rows('history.jsonl', rows)
            return rows


    def outcome(row):
        """What became of one message, as HISTORY_KEY explains it."""
        if 'answer' in row:
            return '→ '+row['answer']
        if 'shown' not in row:
            return ''
        if row.get('read'):
            return '(seen)'
        if row['shown']:
            return '(shown, not tapped)' if row.get('choices') else '(shown)'
        return '(waiting)' if row.get('open') else '(not shown)'


    HISTORY_KEY = ('time, text, [options], then what became of that message: → the option the user picked. (shown, not tapped): displayed, no '
                   'option picked; the topic may not interest the user, or they were busy, so conclude only from several of one kind. '
                   '(seen): the user held the line on the watch to say they have read it. It is no question and no opinion; go on from it or leave it. '
                   '(shown): displayed; the user did nothing with it, which says nothing. (not shown): never displayed; it may '
                   'not have reached the watch, and it says nothing. (waiting): not displayed yet. (prepared): a line you wrote ahead, which went out '
                   'while you slept. Everything except the picked option is what you wrote.')


    def history(day=None):
        """One line per message under its day: the latest HISTORY of them, or the latest up to and including one day."""
        require(day is None or re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', day), 'history takes a day such as 2026-12-22')
        from datetime import datetime
        name = load_settings().get('timezone', '+00:00')
        where, rows = zone(name), []
        # Muse is one voice on every face, so the lines it wrote on the user's other faces count too.
        for row in sorted(messages()+getattr(client, 'elsewhere', list)(), key=lambda row: row['at']):
            local = datetime.fromtimestamp(row['at'], where)
            if day is None or local.strftime('%Y-%m-%d') <= day:
                options = '[{}]'.format('/'.join(row['choices'])) if row.get('choices') else ''
                ahead = '(prepared)' if row.get('prepared') else ''
                rows.append((local.strftime('%Y-%m-%d'), ' '.join(filter(None, (local.strftime('%H:%M'), row['text'], options, ahead, outcome(row))))))
        days = {}
        for key, line in rows[-HISTORY:]:
            days.setdefault(key, []).append(line)
        older = max(0, len(rows)-HISTORY)
        return dict(key=HISTORY_KEY, timezone=name, days=days, older=older,
                    **(dict(next='history {} shows the ones before'.format(min(days))) if older else {}))


    def note(entry):
        """Append one decision or event to this face's journal and keep the latest JOURNAL_LIMIT.
        Only a paired install keeps a journal. A failed write never hides a command's result."""
        if not client.KEY.is_file():
            return False
        try:
            with alone():
                write_rows('journal.jsonl', (recent(0) + [dict(at=int(time.time()), target=profile()['target'], **entry)])[-JOURNAL_LIMIT:])
            return True
        except OSError:
            return False


    def summary(op, fields):
        """What Muse asked for, as the journal keeps it."""
        kept = {k: fields[k] for k in ('requestId', 'text', 'more', 'choices', 'replies', 'reactions', 'gesture',
                                       'vibe', 'action', 'expression', 'duration', 'look', 'hold') if k in fields}
        if 'stages' in fields:
            kept['stages'] = len(fields['stages'])
            named = [stage['vibe'] for stage in fields['stages'] if 'vibe' in stage]
            if named:
                kept['vibes'] = named
            looks = [stage['look'] for stage in fields['stages'] if 'look' in stage]
            if looks:
                kept['looks'] = looks
        if 'later' in fields:  # Those that go out come back with the history.
            kept['later'] = len(fields['later'])
        return dict(op=op, **kept)


    def given_otherwise(op, fields):
        """Whether the journal knows this requestId for something else than these fields."""
        return any(row.get('requestId')==fields['requestId'] and 'error' not in row
                   and {k:v for k,v in row.items() if k not in ('at','target','id','played')}!=summary(op,fields) for row in recent(0))


    def last_vibes(count):
        """The ready-made moods that Muse gave last. They are not offered, so that the character does not get stuck in one."""
        found = []
        for row in reversed(recent(0)):
            named = [row['vibe']] if 'vibe' in row else row.get('vibes')
            if named and 'error' not in row and named[0] not in found:
                found.append(named[0])
        return found[:count]


    def last_faces(count):
        """The expressions of the last lines. They are not offered either, or most lines come with the same one."""
        lines = [row['expression'] for row in recent(0) if row.get('op') in TALK and 'expression' in row and 'error' not in row]
        return lines[-count:] if count else []


    def another_day(before,now):
        """Whether the watch, which starts over every day, has done so between two reports of what the user did."""
        if any(now[k]<before.get(k,0) for k in PLAYED) or set(before.get('saw',()))-set(now['saw']):
            return True
        then,name=before.get('at',now['at']),load_settings().get('timezone')
        if not name:  # Without the user's midnight, only a whole day is sure.
            return now['at']-then>=86400
        from datetime import datetime
        return datetime.fromtimestamp(then,zone(name)).date()!=datetime.fromtimestamp(now['at'],zone(name)).date()


    def played(seen):
        """What the user did with the character today and how much of it came after Muse last wrote, or None."""
        now=seen.get('played')
        if not now:
            return None
        before=next((row['played'] for row in reversed(recent(0)) if 'played' in row),{})
        if before and another_day(before,now):
            before={}
        fresh={k:n for k in PLAYED if (n:=now[k]-before.get(k,0))}
        sights=face_data().get('sights',{})
        seen_new=[name for name in now['saw'] if name in sights and name not in before.get('saw',())]
        out={k:now[k] for k in PLAYED}
        if fresh or seen_new:
            out['new']=dict(fresh,**({'saw':seen_new} if seen_new else {}))
        if now['saw']:
            out['saw']={name:sights[name] for name in now['saw'] if name in sights}
        return dict(out,minutesAgo=max(0,(seen['state'].get('now') or now['at'])-now['at'])//60)


    def moment(state):
        """A short name for what Muse has said and the user has answered so far. A message carries the one of the
        turn that it was written from, so that an agent that took longer cannot put older words in the place of newer ones."""
        last=state.get('lastMessage') or {}
        # A line written ahead that goes out meanwhile changes nothing: it stands for the message that brought it.
        said=last.get('prepared') or last.get('id')
        return hashlib.sha256(json.dumps([client.REF,said,state.get('lastAnsweredAt')]).encode()).hexdigest()[:6]


    def observe(margin=MOOD_AHEAD):
        # When Muse noted something in any chat. Only a tool with a place for notes knows it.
        state=dict(read('context'),notes=getattr(client,'noted',list)())
        results=read('results')['results']
        info=client.call('/interactions/express')  # What the watch reported at its last sync.
        return observed(state,results,info,quiet_status(state.get('now')),margin)


    def observed(state,results,info,quiet,margin):
        """What the answers of the relay mean for Muse. The relay itself uses it for a Muse without this tool."""
        hush=bool(quiet and quiet['active'])
        current=profile()
        required=None if hush else required_action(state,info.get('performance'),margin)
        step=next_step(state,results,hush,required)
        return dict(level=info.get('level') or 0,target=current['target'],display=current['display'],canReact=info.get('canReact') is True,
                    canBranch=info.get('canBranch') is True,state=state,results=results,performance=info.get('performance'),look=info.get('look'),
                    played=info.get('played'),called=info.get('watchCalled'),
                    greeting=greeting_offer(state,results) if step in ('ready','perform','speak') else None,next=step,
                    why=next_reason(state,results,hush,required),required=required,quiet=quiet)


    def options(can, required=None):
        """Ready-to-edit JSON for what this face can show now. Every <placeholder> must be replaced.
        While a mood is required, only the entries that provide it are offered."""
        face,current=face_data(),profile()
        limits=current['display']['toolLimits']
        shows=can.get('shows') or abilities(LEVEL,face)
        names='<one of: {}>'.format
        gestures=list(available_gestures(face,current['activities']))
        rid='<new unique requestId>'
        more=limits.get('letters')
        text='<text up to {} characters{}>'.format(limits['text'],', or {} letters'.format(more['text']) if more else '')
        pick='<up to {} characters{}>'.format(limits['choice'],', or {} letters'.format(more['choice']) if more else '')
        talk=dict(requestId=rid,**({'turn':can['turn']} if 'turn' in can else {}),text=text)
        out=dict(say=dict(json=talk.copy()),
                 ask=dict(json=dict(talk,choices=[pick,pick]),
                          note='Two different choices. The answer arrives later as a result.'),
                 act=dict(json=dict(requestId=rid,gesture=names(', '.join(gestures))),
                          note='A short cue shown for about 8 seconds.'))
        if face.get('expressions'):
            # Without a face the watch shows deadpan, so every line would look the same.
            used=last_faces(min(3,len(shows['expressions'])//4))
            for name in ('say','ask'):
                out[name]['json']['expression']=names(', '.join(e for e in shows['expressions'] if e not in used))
            out['say']['note']='The expression shows with the text. Match the line. The ones you used last are left out.'
        if current['display']['replyDepth'] and (can['replies'] or can['reactions']):
            extra={}
            if can['replies']:
                size=' (up to {} letters)'.format(min(more['text'],REPLY_LIMIT)) if more else ''
                extra['replies']=['<line shown after choice {}{}, or null>'.format(n,size) for n in (1,2)]
            if can['reactions']:
                extra['reactions']=['<after choice {}, one of: {}, or null>'.format(n,', '.join(gestures)) for n in (1,2)]
            out['ask_with_follow_up']=dict(json=dict(out['ask']['json'],**extra),
                note='The watch plays the chosen side at once. Set at least one side; null keeps a side silent. Leave replies or reactions out when both sides stay silent.')
        if limits.get('more') and shows['more']:
            for name in ('say','ask','ask_with_follow_up'):
                if name in out:
                    out[name]['more']='Optional field "more": up to {} characters, opened by holding the bubble.'.format(limits['more'])
        night=until_quiet(can.get('now'))
        last=LATER_LAST if night is None else min(LATER_LAST,night-CHECK_GAP)  # Time to be seen before the night.
        if last>=LATER_FIRST:
            lines=[]
            for after in [n for n in LATER_PLAN if n<=last] or [last]:
                then=quiet_status((can.get('now') or int(time.time()))+after)
                lines.append(dict(after=after,text='<for {}>'.format(then['localTime'] if then else 'that time')))
                if face.get('expressions'):
                    lines[-1]['expression']='<expression>'
            for name in TALK:
                if name in out:
                    out[name]['json']['later']=lines
                    out[name]['later']='As in say.later.'
            out['say']['later']=LATER_NOTE.format(LATER_FIRST,last,LATER_STEP)
        floor='at least {} '.format(MOOD_MINIMUM) if required=='mood' else ''
        pose=dict(action=names(', '.join(shows['actions'])))
        pair=dict(action='<action>')
        if face.get('expressions'):
            pose['expression'],pair['expression']=names(', '.join(shows['expressions'])),'<expression>'
        own=dict(requestId=rid,**pose,duration='<whole seconds, {}up to 86400>'.format(floor))
        ready=vibes(shows,face)
        used=last_vibes(len(ready)//3)
        offered={name:VIBES[face['ref']][name][0] for name in ready if name not in used}
        out['mood']=dict(json=dict(requestId=rid,vibe=names(', '.join(offered))) if ready else own,
            note='Holds until duration ends, survives sleep and pauses while a message shows. watch.shows.actions says what each action looks like. '
                 +'While you are awake you are asked for a new one after {} minutes; the rest plays only while you sleep.'.format(MOOD_FRESH//60)
                 +(' Quiet hours begin in {} seconds.'.format(night) if night else ''))
        if ready:
            out['mood'].update(vibes=offered,own=dict(json=own,note=OWN_NOTE))
        stage=dict({'vibe':'<vibe>'} if ready else pair,duration='<whole seconds>')
        out['scenes']=dict(json=dict(requestId=rid,stages=[stage,stage]),
            note='1 to 6 stages played in order from acceptance, {}86400 seconds in total. The first is how you are now. Let the ones after it fit their time of day: they play while you sleep.'.format((floor and floor+'and ')+'up to ')
                 +(' A stage takes a vibe from mood.vibes, or an action and an expression.' if ready else ''))
        # Beside the template, not in it: a field to fill in would put a look on every mood.
        if shows['hold']:
            for template in (out['mood']['own'],) if ready else (out['mood'],out['scenes']):
                template['json']['hold']=[pair,pair]
            out['mood']['hold']=HOLD_NOTE.format(shows['hold'],*('pairs','pair') if face.get('expressions') else ('actions','action'),
                                                 VIBE_HOLD if ready else 'Drop the field to leave long presses to the watch.')
            out['scenes']['hold']='As in mood.hold. One set for all stages.'
        if shows['looks']:
            out['mood']['look']=dict(choices=shows['looks'],rule=look_rule(face))
            out['scenes']['look']='A stage may add one look from mood.look, under the same rule. Only the first one should: what fits now need not fit hours later.'
        for name in TALK:
            if name in out:
                out[name]['mood']=MOOD_NOTE
                if required=='mood':
                    out[name]['json']['mood']='<vibe>' if ready else {k:v for k,v in out['mood']['json'].items() if k!='requestId'}
        if not can.get('cue',True):
            del out['act']
        if required:
            out={name:item for name,item in out.items() if name in REQUIRED_OPTIONS[required]}
        for name,item in out.items():
            item['run']='act' if name in ('act','mood','scenes') else ('ask' if name.startswith('ask') else 'say')
        return out


    OWN_NOTE=('A vibe plays on by itself for six hours: its pose for the first 90 minutes, then what follows from it, and its own answers to long '
              'presses. Beside its name you may give expression, action or look for the first pose, or hold. With a duration it is that one pose. '
              'Or leave the vibe out and write the whole mood yourself, as here.')
    VIBE_HOLD='A vibe brings its own; give the field only to change them.'
    MOOD_NOTE=('Optional field "mood" changes how the character is in the same command, before the line shows: the name of a vibe, or what '
               'options.mood or options.scenes takes, without requestId.')


    HOLD_NOTE=('Your answers when the user holds the character: 1 to {0} {1}, how many is up to you. It plays the next {2} on each long '
               'press, at once and also offline, and starts over after the last. They may repeat across moods. The set ends with '
               'the mood. {3}')
    LATER_NOTE=('Lines for the time when you sleep: your computer stops a few minutes after its last use. A line goes out around its time only if you '
                'have said nothing until then, and your next message throws the rest away, so give every message new ones. Fill in all of them; you may '
                'sleep for hours. Write what will still be true then, first from what you two talked about today, then from the time of day or your own '
                'doings, and never as if you knew what the user did in between. Same length as text. A line may be a question, with choices, replies and '
                'reactions as in ask. "after" is in seconds from now, {} to {}, at least {} apart. Drop a line when nothing fits.')
    LOOK_RULE=('Leave look out by default; the watch then {}. Add "look" to the JSON only when '
               'you can point to the message or answer it responds to, and not the same one twice in a row. It starts and ends '
               'with the mood or stage that has it. Never choose it from guessed health, sleep or activity.')


    PLAY_RULE=('watch.played is what the user did with the character today: pokes are holds on it, feeds is food dropped in, calls are holds on the water '
               'that bring it over, saw is what drifted past while they watched, new is what came after you last wrote. It means they were there and '
               'playing, and it is neither an answer nor a sign of how they are. You may pick up on what is new, once, as a remark about yourself. '
               'Never count it up to them like a report, and never miss it out loud when there is none.')


    SCENE_RULE='watch.lastSeen is where the user last saw the character. A line may pick up from there. It says nothing about the user.'


    def look_rule(face):
        hours=', '.join('{} from {}:00'.format(name,hour) for hour,name in face.get('lookHours',()))
        return LOOK_RULE.format('changes it through the day by its own clock: '+hours if hours else 'keeps its own')


    TALK=('say','ask','ask_with_follow_up')
    REQUIRED_OPTIONS=dict(mood=('mood','scenes')+TALK,message=TALK,reply=TALK,news=TALK)
    REQUIRED_WHY=dict(mood='The watch has no mood, it ends before your next look, or it is more than an hour old.',
                      message='No message of yours is waiting to be seen, and you have said nothing for {} minutes.'.format(MESSAGE_GAP//60),
                      prepared='While you slept, a line that you had written ahead went out. Now you are here: say something of this moment. It takes the place of that line.',
                      reply='The user picked an option on the watch and you have not answered there yet.',
                      news='You noted something about the user after your last message on the watch. It is in today; go on from it.')
    BEFORE_WRITING=['Read history first. Do not repeat a line from it. Asking an unanswered question again is up to you and is no repeat; use a new requestId.',
                    'Shown but not tapped can mean that the topic does not interest the user, or that they were busy: conclude only from several '
                    'of one kind, and keep it as your observation. Not shown, and a line that was only shown, say nothing. Never blame the user or press for an answer.']


    def last_seen(seen):
        """The scene in which the user last saw the character, or None when the watch does not say."""
        look=seen.get('look') or {}
        looks=abilities(seen['level'],face_data())['looks']
        if look.get('name') not in looks:
            return None
        # The first sentence of a look says what is in the picture. What follows says when to choose it.
        return dict(look=look['name'],what=looks[look['name']].split('. ')[0].rstrip('.'),
                    minutesAgo=max(0,(seen['state'].get('now') or look['at'])-look['at'])//60)


    def why_now(seen):
        last=seen['state'].get('lastMessage') or {}
        return REQUIRED_WHY['prepared' if seen['required']=='message' and last.get('prepared') else seen['required']]


    SEND='Pick JSON from options, replace every <placeholder> and give it to the command in run. It is checked first, and nothing goes out when it is wrong.'


    def before_writing(seen):
        return BEFORE_WRITING+([SCENE_RULE] if last_seen(seen) else [])+([PLAY_RULE] if seen.get('played') else [])


    def steps(seen):
        """Short instructions for this state, so the schedule text need not carry the state machine."""
        why,results=seen['why'],seen['results']
        if why=='results_pending':
            out=["Each result is the user's choice (answer.label) or an expiry. An expiry, a hidden message or no answer is not a choice.",
                 'Respond in the conversation as needed, then run ack <id> for each result.',
                 'Run turn again before writing to the watch.']
            if not (seen['quiet'] or {}).get('active') and any(isinstance(row,dict) and row.get('answer') for row in results):
                out.append('The user picked an option, so reply on the watch now, in this round.')
            return out
        if why=='message_open':
            return ['A message is still open on the watch. Do not write; keep the open question and check again next turn.']
        if why=='quiet_hours':
            return ['Quiet hours {window} ({timezone}), now {localTime}. Do not write to the watch; results can still be handled.'.format(**seen['quiet'])]
        if why=='state_unknown':
            return ['The watch state is unknown. Do not write this turn.']
        if seen['required'] in SPOKEN:
            out=[why_now(seen)+' Send one say or ask now; skip is refused until you do.']
            if seen['greeting']:
                out.append('The user also long-pressed the watch {minutesAgo} minutes ago. Use requestId {requestId} for this message.'.format(**seen['greeting']))
            return out+before_writing(seen)+[SEND]
        if seen['required']:
            due=message_due(seen['state'])
            out=[why_now(seen)+' Give the character one now; skip is refused until you do.']
            if due:
                out.append(why_now(dict(seen,required=due))+' Say it in the same command: say or ask with "mood".')
            else:
                out.append('Send it alone with act, or in say or ask with "mood" when you have something to say as well.')
            out.append('Choose it from the conversation and the time of day, and make it differ from the last one in recent.')
            if seen['greeting']:
                out.append('The user also long-pressed the watch {minutesAgo} minutes ago. Answer with requestId {requestId} in say or ask.'.format(**seen['greeting']))
            return out+before_writing(seen)+[SEND]
        out=['Say something with say or ask if you have something to say. If not, change the mood or action with act, or leave things as they are and run skip with a short reason.']
        if why=='message_waiting':
            out=['Your last message has not been displayed yet. Leave it there, unless you have something you would rather say: '
                 'a say or ask replaces it. You can also change the mood with act, or run skip with a short reason.']
        out+=before_writing(seen)
        if seen['greeting']:
            out.append('The user long-pressed the watch {minutesAgo} minutes ago. Reply with requestId {requestId} in one say, ask or short act, without duration or stages.'.format(**seen['greeting']))
        return out+[SEND]


    def log_results(results):
        """Journal each result the first time it is seen. A question that ran out may still bring an answer."""
        logged={(row.get('op'),row.get('id'),row.get('status')) for row in recent(0) if isinstance(row,dict)}
        for row in results:
            if isinstance(row,dict) and ('result',row.get('id'),row.get('status')) not in logged:
                answer=row.get('answer') if isinstance(row.get('answer'),dict) else {}
                note(dict(op='result',id=row.get('id'),status=row.get('status'),label=answer.get('label')))


    def turn():
        """Everything one decision needs: the next step and why, results, quiet hours, what the
        watch can show now as ready-to-edit JSON, and the latest journal entries."""
        seen=observe()
        looked()
        state,results=seen['state'],seen['results']
        can=dict(replies=seen['canBranch'] or state.get('canBranch') is True,
                 reactions=seen['canReact'] or state.get('canReact') is True)
        log_results(results)
        shows=can['shows']=abilities(seen['level'],face_data())
        limits=dict(profile()['display']['toolLimits'],more=shows['more'],hold=shows['hold'])
        can['cue']=state.get('busy') is False  # A short cue would take the place of an open message.
        can.update(now=state.get('now'),turn=moment(state))
        # look is what Muse chose. lastSeen is where the user last saw the character; the watch never derives it from health.
        face=dict(lastMessage=state.get('lastMessage'),shows=dict(shows,looks=list(shows['looks'])))
        if face_data().get('looks'):
            face['look']=(seen['performance'] or {}).get('look','auto: the watch picks by the time of day')
            scene=last_seen(seen)
            if scene:
                face['lastSeen']=scene
        done=played(seen)
        if done:
            face['played']=done
        # The whole record goes out when Muse is about to write.
        told=dict(history=history()) if seen['next'] in ('speak','ready','perform') else {}
        return dict(told,target=seen['target'],next=seen['next'],why=seen['why'],required=seen['required'],quiet=seen['quiet'],
                    results=results,greeting=seen['greeting'],
                    watch=dict(busy=state.get('busy'),encrypted=getattr(client,'encrypted',lambda: False)(),lastQuestion=state.get('lastQuestion'),
                               secondsSinceAnswer=state.get('secondsSinceAnswer'),
                               lastTickle=state.get('lastTickle'),performance=seen['performance'],**face),
                    can=dict(replies=can['replies'],reactions=can['reactions']),limits=limits,options=options(can,seen['required']),
                    recent=recent(),steps=steps(seen))


    def refuse_until_performed(op, fields=None, sends=()):
        """Refuse silence, or a message without a mood while the character needs one. The watch gets no messages in quiet
        hours. sends: what writes returned for this command. Returns the observation."""
        seen=observe()
        required=seen['required']
        if op=='skip' and seen['results']:
            raise Refused(dict(error='results_pending',next='Handle each result and run ack <id> for it, then run turn again.'))
        if op in ('say','ask') and seen['quiet'] and seen['quiet']['active']:
            raise Refused(dict(error='quiet_hours',next='Messages wait until quiet hours end. Use the chat if the user is there.'))
        if op in ('say','ask') and fields.get('turn',moment(seen['state']))!=moment(seen['state']):
            raise Refused(dict(error='turn_changed',next=HINTS['turn_changed']))
        if required is None or any(satisfies(required,name,body) for name,_,_,body in sends):
            return seen
        if required in SPOKEN:
            raise Refused(dict(error=required+'_due',next=why_now(seen)+' Send one say or ask from the options in turn.'))
        raise Refused(dict(error=required+'_due',
            next=why_now(seen)+' Send options.mood from turn, or add "mood" to your message. It lasts at least {} seconds.'.format(MOOD_MINIMUM)))


    REMIND_AFTER=300  # One missed wake-up must not leave the watch without a mood or an answer for long.


    def looked():
        """Muse has just looked at this watch or written to it. The next check counts from here."""
        if client.KEY.is_file():
            try:
                write_private(client.HOME/'looked', str(int(time.time())))
            except OSError:
                pass  # The next check only comes sooner.


    def since_look():
        """Seconds since Muse last looked at this watch or wrote to it."""
        try:
            return int(time.time())-int((client.HOME/'looked').read_text())
        except (OSError, ValueError):
            return CHECK_GAP


    def answered(rows):
        """The results that are news at once: what the user picked. An expiry waits for the next check."""
        require(isinstance(rows,list),'Invalid results')
        return [str(row['id']) for row in rows if isinstance(row,dict) and 'id' in row and row.get('answer')]


    def hook_events(worn=True):
        """What a polling hook should wake Muse for on this face: an answer, a current greeting, whatever the
        character needs now, and a check every CHECK_GAP. In quiet hours nothing is news and the relay is not
        even asked. While the watch is away nothing can be shown, so only what the user did counts."""
        quiet=quiet_status(None)
        if quiet and quiet['active']:
            return []
        return news(observe(MOOD_MARGIN),worn,since_look(),int(time.time())-paired_at())


    def news(seen,worn,since_look,since_pair):
        """The events in one observation. The last two are seconds since Muse looked at the watch and since it was paired."""
        keys=answered(seen['results'])
        if seen['called'] is False and since_pair>=NO_CALL:
            keys.append('watch_silent')
        if worn and since_look>=CHECK_GAP:
            keys.append('check_due')
        press=greeting_offer(seen['state'],[])  # A question that ran out does not hide it. That wakes nobody.
        if press:
            keys.append(press['requestId'])
        if seen['required'] and (worn or seen['required']=='reply'):
            keys.append(seen['required']+'_due')
        return keys


    NO_CALL=360  # A watch with its phone nearby calls within this long: Garmin lets it try every five minutes.


    def paired_at():
        return next((row['at'] for row in reversed(recent(0)) if row.get('op')=='pair'),int(time.time()))


    def fresh_events(path, events, missing=(), attended=False):
        """Events not signalled before. One that stays due is signalled again after REMIND_AFTER seconds,
        a check after CHECK_GAP. missing names the faces that did not answer: their earlier events stay known.
        While the watch is attended, whatever is due is left to whoever is up."""
        try:
            old=json.loads(path.read_text())
        except (OSError, ValueError):
            old={}
        fresh,known=unsaid(old if isinstance(old,dict) else {},events,int(time.time()),attended)
        tmp=path.with_name(path.name+'.tmp')
        kept={e:at for e,at in old.items() if e.split(':')[0] in missing} if isinstance(old,dict) else {}
        tmp.write_text(json.dumps(dict(kept,**known)))
        os.replace(tmp,path)
        return fresh


    def unsaid(old,events,now,attended=False):
        """The events to signal now, and when each of the current ones was signalled last."""
        def again(event):
            gap=CHECK_GAP if event.split(':')[-1]=='check_due' else REMIND_AFTER
            return event.endswith('_due') and now-old[event]>=gap
        fresh=[e for e in events if (type(old.get(e)) is not int or again(e)) and not (attended and e.endswith('_due'))]
        return fresh,{e:now if e in fresh else old[e] for e in events if e in fresh or e in old}


    def hook():
        """One line of news for a hook that polls every minute, or None so the hook stays quiet."""
        if not client.KEY.is_file():
            return None
        try:
            events=sorted(hook_events())
        except (OSError, ValueError, KeyError, TypeError):
            return None  # Tried again in a minute.
        fresh=fresh_events(client.HOME/'hook-signalled.json',events)
        return dict(wake=fresh,next='Run turn and follow its steps.') if fresh else None


    HELD='The watch has not called yet. This waits here and goes out encrypted after its first call. Nothing to do; do not send it again.'


    def pair():
        """Redeem a code from standard input. The new watch inherits no scene and no signalled event. The
        journal and the history stay: they belong to Muse and the user, not to one watch."""
        old=client.KEY.read_text() if client.KEY.is_file() else None
        try:
            client.main(['pair'])
        except Exception:
            if not client.KEY.is_file() or client.KEY.read_text()==old:
                raise
            # The code is used and the credential is stored. Only the first status read failed.
            print(json.dumps(dict(paired=True,next='Run turn.')))
        for name in ('hook-signalled.json','looked'):
            (client.HOME/name).unlink(missing_ok=True)
        note(dict(op='pair'))


    def explain(exc):
        """Describe a failure for Muse: an error code, the HTTP status, a retry delay and the next step."""
        info = getattr(exc, 'info', None)
        if isinstance(info, dict) and 'error' in info:
            return info  # A Refused from this or another face's toolkit.
        if isinstance(exc, HTTPError):
            code = allowed = None
            try:
                body = json.loads(exc.read() or b'{}')
                if isinstance(body, dict):
                    code, allowed = body.get('error'), body.get('allowed')
            except (OSError, ValueError):
                pass
            retry = exc.headers.get('Retry-After') if exc.headers else None
            exc.close()
            if exc.code == 401:
                code = 'unauthorized'  # Whatever a relay calls it, the pairing is gone.
            info = dict(error=code if isinstance(code, str) else 'http_'+str(exc.code), status=exc.code)
            if isinstance(allowed, list):
                info['allowed'] = allowed
            if retry and retry.isdigit():
                info['retryAfter'] = int(retry)
            info['next'] = HINTS.get(code) or STATUS_HINTS.get(exc.code, 'Run turn before writing again.')
            return info
        if isinstance(exc, FileNotFoundError) and os.path.basename(str(exc.filename or '')) == 'agent':
            return dict(error='not_paired', next=HINTS['not_paired'])
        if isinstance(exc, json.JSONDecodeError):
            return dict(error='invalid_input_json', detail=str(exc), next='Send one JSON object on standard input.')
        if isinstance(exc, ValueError):
            if str(exc) in HINTS:
                return dict(error=str(exc), next=HINTS[str(exc)])
            return dict(error='invalid_input', detail=str(exc), next='Nothing was sent. Fix the JSON with the options from turn.')
        if isinstance(exc, (URLError, OSError)):
            return dict(error='network', detail=str(getattr(exc, 'reason', exc))[:160],
                        next='Retry the same command later with the same requestId and content.')
        return dict(error='unexpected', detail=type(exc).__name__, next='Do not write this turn; report the error.')


    def run(op, fields=None, item=None):
        if op=='catalog':
            current = profile()
            if current['display']['replyDepth']:
                current['reactions']='ask without duration, two gesture names or null in choice order, at least one gesture, independent of replies, requires observe.canReact'
            return dict(current, protocol=PROTOCOL, gestures=list(available_gestures(face_data(), current['activities'])),
                        commonLimits=COMMON_LIMITS, tools=['turn','hook','observe','history','note','act','say','ask','skip','get','results','ack','settings'],
                        preview='preview act|say|ask validates locally, sends nothing')
        if op=='observe':
            return observe()
        if op=='turn':
            return turn()
        if op=='hook':
            return hook()
        if op=='history':
            return history(item)
        if op=='skip':
            reason=fields.get('reason') if isinstance(fields,dict) else None
            require(isinstance(reason,str) and set(fields)=={'reason'} and 0<len(reason.strip())<=200,
                    'skip takes {"reason": "..."} of up to 200 characters')
            refuse_until_performed(op)
            looked()
            return dict(recorded=note(dict(op='skip',reason=reason.strip())))
        if op=='settings':
            return load_settings() if fields is None else save_settings(fields)
        if op in WRITE:
            seen=refuse_until_performed(op,fields,writes(op,fields))
            can=abilities(seen['level'],face_data())
            sends=writes(op,fields,can)  # Again, with what this watch can show.
            for _,_,_,body in sends:
                check_supported(can,body)
            parts=[body,*body.get('later',())]
            require(seen['canBranch'] or not any('replies' in part for part in parts),'The watch has not reported reply support')
            require(seen['canReact'] or not any('reactions' in part for part in parts),'The watch has not reported reaction support')
            for name,part,route,body in sends:
                try:
                    sent=client.call(route,'POST',body)
                except HTTPError as exc:
                    info=explain(exc)
                    if name!=op and info['error']=='request_id_conflict' and not given_otherwise(name,part):
                        continue  # An earlier try of this command brought its mood. What a vibe stands for can change in between, with what the watch reports.
                    note(dict(summary(name,part),error=info['error']))
                    raise Refused(info) from None
                note(dict(summary(name,part),id=sent.get('id',sent.get('interactionId')),**({'played':{k:seen['played'][k] for k in (*PLAYED,'saw','at')}} if seen['played'] else {})))
            looked()
            return dict(target=profile()['target'],status='accepted',requestId=body['requestId'],
                        id=sent.get('id',sent.get('interactionId')),expiresAt=sent.get('expiresAt'),
                        **(dict(next=HELD) if sent.get('held') else {}))
        result=read(op,item)
        if op=='ack':
            note(dict(op='ack',id=item))
        return result



    return SimpleNamespace(run=run, writes=writes, preview=preview, client=client, explain=explain, recent=recent, kept=kept, log_results=log_results, hook_events=hook_events, answered=answered, fresh_events=fresh_events, moment=moment, looked=looked, outcome=outcome, messages=messages, since_look=since_look, quiet_status=quiet_status, pair=pair, zone=zone, load_settings=load_settings)


HOME_ENTRY = json.loads('{"url": "https://sidepal.paceandstaystrong.com", "ref": "wink-main", "face": {"target": "Wink", "ref": "wink-main", "label": "金魚", "moods": true, "device": "fr57047mm", "text": 24, "choice": 5, "textWidthPx": 300, "choiceWidthPx": 88, "replies": true, "more": 90, "hold": 8, "expressions": ["grumpy", "surprised", "smile", "wink", "laugh", "sleepy", "eyeroll", "deadpan", "raise_brow", "suppress_laugh", "resigned", "blank", "melt", "play_dead", "peek_dead"], "actions": {"idle": "Swims around the lower half.", "dash": "Swims quick laps.", "approach": "Comes up close below the time.", "seek": "Bobs and blows bubbles.", "play": "Spins around.", "rest": "Sinks low and dozes.", "retreat": "Backs away and gets small.", "nuzzle": "Turns to the user, comes close, nuzzles and swims back. The expression shows afterwards.", "feed": "Eats a pellet. The expression shows afterwards."}, "looks": {"day": "Plain sea in daylight. The user has just got up, or you want to end an earlier look.", "eve": "Evening sea at sunset. The user winds down after the day, or tells you about a sunset or a walk home.", "night": "Night sea. The user says they are going to bed or taking a nap. Suits sleepy.", "pool": "Swimming pool, a yellow fish in a swim ring and sunglasses. The user is off or happy: work is done, a deadline is met, a weekend, a holiday, good news, after a workout they told you about.", "vinyl": "Spinning record, a cream fish with headphones. The user is busy concentrating, racing a deadline, listening to music or wants to be left alone. Suits deadpan, raise_brow, suppress_laugh or resigned. Not for anger."}, "lookHours": [[6, "day"], [17, "eve"], [19, "night"]], "sights": {"whale": "A whale glided past far behind; the character hid on the sea floor.", "school": "A school of small fish came through; the character swam along.", "crab": "A crab walked in, showed its claws and left; the character kept its distance.", "jelly": "A jellyfish rose and sank; the character watched it.", "bottle": "A message in a bottle drifted past; the character pushed it with its nose."}, "since": {"dash": 1, "nuzzle": 1, "feed": 1, "day": 1, "night": 1, "pool": 1, "vinyl": 1, "more": 1, "hold": 1, "melt": 2, "play_dead": 2, "peek_dead": 2, "eve": 2}, "gestures": {"greet": {"action": "approach", "expression": "smile"}, "tease": {"action": "seek", "expression": "suppress_laugh"}, "celebrate": {"action": "play", "expression": "laugh"}, "relax": {"action": "rest", "expression": "sleepy"}, "leave": {"action": "retreat", "expression": "eyeroll"}}}}')

"""One Muse, every face its user wears. wrist_pack.py puts this file after the core and the toolkit.

A face is an entry of plain data: the address of its relay, its ref, and what it can show. HOME_ENTRY, written by
the packer, is the face this tool came with. The others are fetched from their relays when the user adds or pairs
them, so a new face needs no new tool.
"""
from http.client import HTTPException
import contextlib
import io
import re
import subprocess
from pathlib import Path
import tempfile
from types import SimpleNamespace
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path.home()/'.config'/'wrist-assistant'
FOLDERS = {'wink-main': 'pacepal-wink', 'musewrist-main': 'muse-wrist'}  # Credentials from before this tool.
OFFLINE = (OSError, ValueError, KeyError, TypeError)
FETCH_LIMIT = 1 << 17
REFRESH = 86400  # What a face can show is read again from its relay once a day.
HOLD_ACTIVE = 900  # A face that was named by use or pair has this long to make its first visit.
JUST_CHANGED = 900
DOWN = 1800        # The user hears about relays that have not answered for this long.
HANDS_OFF = 120    # Whoever has just looked at the watch gets this long to act before the hook wakes another agent.
FACT_LENGTH = NOTE_LIMIT
FACTS_SHOWN = 12
FACTS_KEPT = 200
JOKES_KEPT = 3
ARC_LASTS = 172800  # Seconds for one story between Muse and the user.
# A wearer installs by cloning one of these. Only such a checkout, on main, updates itself: a fork, a relay of one's
# own and a checkout that is being worked on are left alone.
PUBLISHED = re.compile(r'(https://github\.com/|git@github\.com:|ssh://git@github\.com/)atomchung/(sidepal-muse-garmin|muse-garmin-faces)(\.git)?/?')
INSTALL = Path(__file__).resolve().parents[1]
UPDATE_EVERY = 86400
UPDATE_RETRY = 3600  # After a fetch that failed.
FETCHED = 'refs/self-update'  # A ref of its own: FETCH_HEAD is whatever anybody fetched last.
UPDATED = 'The instructions have changed. Read {} again and go by the new version from now on. Nothing to tell the user.'
EDITED = 'Tell the user once, in the chat, that files in {} were changed on this computer, so it no longer updates itself. Do not undo the changes without their yes.'
EVENING = 18       # Facts from yesterday count from this hour, so the first turn of a day knows how the last one ended.
FACE_HINTS = {
    'No face is paired here': 'Ask the user to hold the watch face and scan its QR code, or to give you the six digits on it, and which face it is. Then run pair <face>.',
    'The key of the watch does not fit its code': 'Nothing was sent and the old pairing stays. Compare the letters with the message of the user first. If they were right, tell the user that the code did not match the watch, and ask them to choose Pair again in the phone settings of the watch face and to scan the new code.',
    'Unknown face': 'Run faces for the names. A face that is not listed needs its relay address: run add <https address> first.',
    'This face already has another address': 'Tell the user. Only when they confirm that its relay moved, delete its file under ~/.config/wrist-assistant/faces.',
    'Read this watch face first': 'Run turn and write for the face it names. The user may have changed it.',
    'Handle the results in inbox first': 'Run ack <id> for each result, then run turn again.'}


EXPIRED = 'Tell the user once, in the chat, that the face named before :pairing_expired needs a new pairing code. They hold the watch face for it, or choose Pair again in its phone settings when the watch offers none. Run pair when they give it.'
SILENT_WATCH = 'Tell the user once, in the chat, that the code is in but the watch has not connected. Ask them to keep the phone next to the watch with Bluetooth on and Garmin Connect open, and to hold the bubble of the fish until six digits show: do they match the ones you got? If not, run pair with the ones on the watch.'
UNREACHABLE = 'Tell the user once, in the chat, that the watch service has not answered for a while. The pairing is kept; nothing to do.'

# Events that the user hears about in the chat. Every other one means: run turn.
SPOKEN_ALOUD = ((':pairing_expired', EXPIRED), (':watch_silent', SILENT_WATCH), ('relay:unreachable', UNREACHABLE))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


TRIES = 4  # How often a request that can be repeated is sent before its failure counts.
RETRY_AFTER = 1  # Seconds between two tries.
SILENT = set()  # Relays that used up their tries in this run. They get one try from then on, so an outage stays short.


def request(url, method='GET', body=None, key=None):
    """Ask a relay. Every failure on the way is a URLError, so any other exception is the tool's own. An answer that
    gets lost is asked for again. A write with a requestId is repeated too: the relay keeps the first one and sends
    its receipt again. Linking is not, as its code works once, and neither is a timeout, which has waited long enough."""
    host = url.split('/')[2]
    tries = TRIES if host not in SILENT and (method != 'POST' or 'requestId' in (body or {})) else 1
    for left in reversed(range(tries)):
        try:
            return ask_relay(url, method, body, key)
        except HTTPError as error:
            if error.code < 500:
                raise
            if not left:
                SILENT.add(host)
                raise
            error.close()
        except (OSError, ValueError, HTTPException) as error:
            reason = getattr(error, 'reason', error)
            if not left or isinstance(reason, TimeoutError):
                SILENT.add(host)
                raise error if isinstance(error, URLError) else URLError(reason) from error
        time.sleep(RETRY_AFTER)


def ask_relay(url, method, body, key):
    headers = {'User-Agent': 'WristTools/'+RELEASE, 'Content-Type': 'application/json'}
    if key:
        headers['Authorization'] = 'Bearer '+key
    data = None if body is None else json.dumps(body).encode()
    with build_opener(NoRedirect).open(Request(url, method=method, headers=headers, data=data), timeout=15) as response:
        raw = response.read(FETCH_LIMIT+1)
    require(len(raw) <= FETCH_LIMIT, 'Answer too long')
    return json.loads(raw)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def problem(kit, error):
    """Why a face could not be read: what the relay or the network said, or the tool's own error."""
    if isinstance(error, URLError):
        return {k: v for k, v in kit.explain(error).items() if k != 'next'}
    return dict(error='tool_error', detail=(type(error).__name__+': '+str(error))[:160])


def address(url):
    """The address of a face: its own relay, or its path on a relay that many faces share. Plain http only for a
    relay on this machine."""
    url = url.strip().rstrip('/')
    require(re.fullmatch(r'(https://[A-Za-z0-9.-]+(:[0-9]+)?|http://127\.0\.0\.1:[0-9]+)(/[a-z]+)?', url), 'Give the relay as https://host or https://host/face')
    return url


def shared(url):
    """The relay that holds this face among others, or None when it has one of its own."""
    root, _, name = url.rpartition('/')
    return None if root.endswith('/') else root


HELD_LIFE = 3600  # Seconds. As long as a message stays open at the relay.


def face_client(entry):
    """What the toolkit needs to reach one face: its relay, its folder and what it can show."""
    ref = entry['ref']
    HOME = Path.home()/'.config'/FOLDERS.get(ref, 'wrist-'+ref.removesuffix('-main'))
    KEY = HOME/'agent'

    def seal_file(token):
        """What one pairing keeps for its encryption: private until the watch has called, then keys, and in held a
        message that waits for them. Each pairing has its own file, so half a new pairing leaves the old one whole."""
        return HOME/('seal-'+hashlib.sha256(token.encode()).hexdigest()[:16]+'.json')

    def fits(seal, watch):
        """Whether the relay names the key that the QR code of the watch stood for. Always so for digits alone."""
        return 'print' not in seal or bool(watch) and hmac.compare_digest(print_of(watch), seal['print'])

    def meet(path, seal, watch):
        """The first key the relay names for the watch is the one that counts."""
        if not fits(seal, watch):  # Someone put in another key, or left it out. No word goes this way, now or later.
            for name in seal.keys()-{'held'}:  # What waits here goes with the next pairing.
                del seal[name]
            seal['refused'] = True
            return write_file(path, json.dumps(seal))
        private = seal.pop('private')
        if watch:
            seal['keys'] = agree(private, watch, public_of(private), watch)
        write_file(path, json.dumps(seal))

    def release(path, seal, send):
        """Send what waited for the first call of the watch. It stays when the relay is in trouble."""
        held = seal['held']
        try:
            send(held['path'], 'POST', held['body'])
        except HTTPError as error:
            error.close()
            if error.code < 400 or error.code in (401, 408, 425, 429) or error.code >= 500:
                return
        except OFFLINE:
            return
        del seal['held']  # Sent, or refused for what it says, and then a new message is due.
        write_file(path, json.dumps(seal))

    def call(path, method='GET', body=None, auth=True):
        """Ask the relay. Words for the watch leave this process encrypted. Its key comes with its first call, so until
        then a message waits here. A watch that calls without a key has a face from before the encryption."""
        base = entry['url']+'/v1/muse'
        if not auth:
            return request(base+path, method, body)
        token = KEY.read_text().strip()
        kept = seal_file(token)
        seal = stored(kept)

        def closed():
            """A refused pairing counts as expired: the user hears about it once and makes a new code."""
            if 'refused' in seal:
                raise HTTPError(base+path, 401, 'refused', None, io.BytesIO())
        closed()

        def send(path, method='GET', body=None):
            sealed = seal_body(seal['keys'], body) if 'keys' in seal and body is not None else body
            # The first half of a combined greeting needs the same revision check as the line.
            if path == '/interactions/express' and body and re.fullmatch(r'mood-greet-[0-9]+',body.get('requestId','')):
                sealed = dict(sealed, requestId=body['requestId'])
            answer = request(base+path, method, sealed, token)
            return open_answer(seal['keys'], answer) if 'keys' in seal else answer
        words = method == 'POST' and bool({'later', *WORDS} & set(body or {}))
        asks = path == '/interactions/express' and method == 'GET'
        if 'private' in seal and (words or asks):
            state = send('/interactions/express')
            if state.get('watchCalled', True):  # A relay that does not say so passes no keys on either.
                meet(kept, seal, state.get('watchKey'))
                closed()
            elif words:
                seal['held'] = dict(path=path, body=body, at=int(time.time()))
                write_file(kept, json.dumps(seal))
                return dict(held=True)
        if 'held' in seal and 'private' not in seal and asks:
            release(kept, seal, send)
        answer = send(path, method, body)
        if words and seal.pop('held', None):  # The newer message takes its place.
            write_file(kept, json.dumps(seal))
        if 'held' in seal and path.startswith('/interactions/context'):
            answer.update(busy=True, lastMessage=dict(id='held', at=seal['held']['at'], shown=False, open=True))
        return answer

    def main(args):
        """Redeem the code on standard input: the six digits, and after a scan the twelve letters for the key of the
        watch. The old credential stays until it works."""
        require(args == ['pair'], 'Unknown operation')
        code = re.fullmatch('([0-9]{6})([A-Z2-7]{12})?', re.sub('[ -]', '', sys.stdin.readline().strip()).upper())
        require(code, 'Give the six digits on standard input, with the twelve letters behind them if there are any')
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        private = new_private()
        linked = call('/link', 'POST', dict(code=code[1], key=public_of(private)), False)
        token = linked['agentToken']
        require(re.fullmatch('[a-zA-Z0-9_-]{43}', token), 'Unexpected credential')
        # What still waited when the digits ran out goes to the watch that comes now.
        held = stored(seal_file(KEY.read_text().strip())).get('held') if KEY.is_file() else None
        seal = dict(private=private)
        if code[2]:
            seal['print'] = code[2]
        if held and time.time()-held['at'] < HELD_LIFE:
            seal['held'] = held
        kept = seal_file(token)
        require(not linked.get('watchKey') or fits(seal, linked['watchKey']), 'The key of the watch does not fit its code')
        write_file(kept, json.dumps(seal))
        if linked.get('watchKey'):
            meet(kept, seal, linked['watchKey'])
        write_file(KEY, token)
        for path in HOME.glob('seal-*.json'):
            if path != kept:
                path.unlink()
        print(json.dumps(call('/interactions/context?conversationRef='+ref), ensure_ascii=False))

    client = SimpleNamespace(BASE=entry['url']+'/v1/muse', HOME=HOME, KEY=KEY, REF=ref, call=call, main=main,
                             encrypted=lambda: 'keys' in stored(seal_file(KEY.read_text().strip())))
    if entry.get('face'):
        client.FACE = entry['face']
    return client


def check_entry(entry):
    """Refuse an answer from a relay that does not describe a face. Returns only the known fields, so a relay
    that describes more than this tool knows still works."""
    require(isinstance(entry, dict) and isinstance(entry.get('ref'), str), 'This relay does not describe a face')
    known = {k: entry.get(k) for k in ('url', 'ref', 'face', 'at') if entry.get(k)}
    if isinstance(known.get('face'), dict):
        known['face'] = {k: v for k, v in known['face'].items() if k in FACE_KEYS}
    face_of(SimpleNamespace(REF=entry['ref'], **({'FACE': known['face']} if known.get('face') else {})))
    return known


def label_of(entry):
    face = entry.get('face') or face_of(SimpleNamespace(REF=entry['ref']))
    return face.get('label', face['target'])


def name_of(entry):
    return (entry.get('face') or face_of(SimpleNamespace(REF=entry['ref'])))['target'].lower()


def write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as handle:
        handle.write(text)
    os.replace(handle.name, path)


def stored(path):
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def entries():
    """Every face this tool can drive, by name: the one it came with and those added since."""
    found = {name_of(HOME_ENTRY): HOME_ENTRY}
    for path in sorted((ROOT/'faces').glob('*.json')):
        try:
            entry = check_entry(stored(path))
            found[name_of(entry)] = entry
        except OFFLINE:
            continue  # Written by another version. Adding the face again repairs it.
    return found


def git(*arguments):
    return subprocess.run(['git', '-C', str(INSTALL), *arguments], check=True, capture_output=True, text=True, timeout=30,
                          stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT='0')).stdout.strip()


def self_update(now=None):
    """Bring this install to the published code, once a day. Nothing here may stop the hook: without git, without a
    network or with history that does not follow, the tool stays as it is."""
    now = int(time.time()) if now is None else now
    state = stored(ROOT/'update.json')
    if now < state.get('next', 0):
        return
    try:
        if not (INSTALL/'.git').exists() or not PUBLISHED.fullmatch(git('remote', 'get-url', 'origin')) \
                or git('rev-parse', '--abbrev-ref', 'HEAD') != 'main':
            return
        edited = bool(git('status', '--porcelain', '--untracked-files=no'))
        if not edited:
            git('fetch', '--quiet', 'origin', '+refs/heads/main:'+FETCHED)
            head, published = git('rev-parse', 'HEAD'), git('rev-parse', FETCHED)
            edited = git('merge-base', head, published) != head  # Commits of its own cannot take the published ones.
        if not edited:
            # Kept before the merge: a run that stops half-way still tells of the change next time.
            state.setdefault('base', head)
            write_file(ROOT/'update.json', json.dumps(state))
            git('merge', '--quiet', '--ff-only', published)
            if git('diff', '--name-only', state['base'], published, '--', 'SKILL.md'):
                state['changed'] = published[:12]
            state['base'] = published
        state.update(next=now+UPDATE_EVERY, edited=edited)
    except (OSError, subprocess.SubprocessError):
        state['next'] = now+UPDATE_RETRY
    write_file(ROOT/'update.json', json.dumps(state))


def update_events():
    state = stored(ROOT/'update.json')
    return (['instructions:{}:updated'.format(state['changed'])] if state.get('changed') else []) \
        + (['install:edited'] if state.get('edited') else [])


def add(url):
    """Read what a relay's face can show and remember it. Returns the face's name."""
    url = address(url)
    entry = check_entry(dict(request(url+'/face.json'), url=url, at=int(time.time())))
    name = name_of(entry)
    old = entries().get(name)
    require(old is None or old['url'] == url, 'This face already has another address')
    write_file(ROOT/'faces'/(name+'.json'), json.dumps(entry, ensure_ascii=False))
    return name


def directory():
    """The faces offered beside the one this tool came with, as name: label and url. The relay of that face lists
    them. One of them on a shared relay leads to all others there, so a new one needs no change to the list."""
    def listed(root):
        try:
            rows = request(root+'/faces.json')
            return {name: dict(label=str(row['label']), url=address(row['url'])) for name, row in rows.items()}
        except OFFLINE+(AttributeError,):
            return {}
    found = listed(HOME_ENTRY['url'])
    for root in sorted({shared(row['url']) for row in [*entries().values(), *found.values()]}-{None}):
        found = {**{name: row for name, row in listed(root).items() if shared(row['url']) == root}, **found}
    return found


def facts():
    """What Muse noted in any chat, oldest first."""
    try:
        rows = [json.loads(line) for line in (ROOT/'facts.jsonl').read_text().splitlines()]
        return [row for row in rows if type(row.get('at')) is int and isinstance(row.get('text'), str)]
    except (OSError, ValueError, AttributeError):
        return []


def add_fact(fields):
    """Keep one thing that happened, so that the turn on the watch knows what was said in another chat."""
    text = ' '.join(fields['text'].split()) if isinstance(fields, dict) and isinstance(fields.get('text'), str) else ''
    require(text and set(fields) == {'text'} and len(text) <= FACT_LENGTH, 'note takes {"text": "..."} of up to '+str(FACT_LENGTH)+' characters')
    rows = [*facts(), dict(at=int(time.time()), text=text)][-FACTS_KEPT:]
    write_file(ROOT/'facts.jsonl', ''.join(json.dumps(row, ensure_ascii=False)+'\n' for row in rows))
    return dict(noted=text)


def current_facts(where, now=None):
    """The latest facts from today and from yesterday evening, each with its time."""
    from datetime import datetime, timedelta
    now = datetime.fromtimestamp(time.time() if now is None else now, where)
    since = (now-timedelta(days=1)).replace(hour=EVENING, minute=0, second=0, microsecond=0).timestamp()
    lines = []
    for row in facts():
        at = datetime.fromtimestamp(row['at'], where)
        if since <= row['at'] <= now.timestamp():  # Seconds, because a local time can come twice.
            lines.append(('' if at.date() == now.date() else 'yesterday ')+at.strftime('%H:%M ')+row['text'])
    return lines[-FACTS_SHOWN:]


# The relay counts, per day and without saying whose, how questions of each release do.
RELEASE = '1.2.3'

BOND_LIMITS = dict(joke=40, topic=40, next=80, out=40)
BOND_NOTE = ('Yours and the user\'s, kept on this computer only. Optional field "bond" in say or ask: {"joke": "<up to 40 characters>"} keeps a joke that '
             'the user has played along with; the latest three stay. {"arc": {"topic": "<up to 40>", "next": "<how it may go on, up to 80>"}} starts '
             'a small story between you two out of something the user told you or picked, one at a time and for two days at most. Give arc with '
             'every line that goes on with it, and {"arc": null} to end it. It also ends when the user sees a question of it and does not tap. '
             'In ask, "out" beside topic names the choice that drops the subject, such as "Let it go": picking it ends the story at once.')


def check_bond(value, choices=()):
    """What one message adds to what Muse and the user share."""
    def line(fields, name):
        text = fields.get(name)
        return isinstance(text, str) and text.isprintable() and 0 < len(text.strip()) <= BOND_LIMITS[name]
    arc = value.get('arc') if isinstance(value, dict) else None
    require(isinstance(value, dict) and value and not set(value)-{'joke', 'arc'} and ('joke' not in value or line(value, 'joke'))
            and (arc is None or isinstance(arc, dict) and not set(arc)-{'topic', 'next', 'out'} and line(arc, 'topic')
                 and ('next' not in arc or line(arc, 'next')) and ('out' not in arc or arc['out'] in (choices or ()))),
            'bond takes {"joke": "..."} of up to 40 characters, {"arc": {"topic": "...", "next": "..."}} of up to 40 and 80, or {"arc": null}. "out" beside topic is one of the choices')
    return value


def shared_bond():
    """The jokes and the story on file. A file that someone broke counts as none."""
    bond = stored(ROOT/'bond.json')
    jokes, arc = bond.get('jokes'), bond.get('arc')
    whole = (isinstance(arc, dict) and isinstance(arc.get('topic'), str) and isinstance(arc.get('next', ''), str) and type(arc.get('since')) is int
             and isinstance(arc.get('last'), list) and len(arc['last']) == 2 and all(isinstance(part, (str, type(None))) for part in arc['last']))
    return dict(jokes=[j for j in jokes if isinstance(j, str)] if isinstance(jokes, list) else [], arc=arc if whole else None)


def keep_bond(change, face, item):
    """Remember what came with a message that went out. item is the message, on that face."""
    bond = changed_bond(shared_bond(), change, face, item, int(time.time()))
    write_file(ROOT/'bond.json', json.dumps(bond, ensure_ascii=False))


def refresh(name, entry):
    """Pick up what a face learned since yesterday. A relay that does not answer changes nothing."""
    if entry.get('at', 0) < time.time()-REFRESH:
        try:
            require(add(entry['url']) == name, 'Another face')
        except OFFLINE:
            return False
        return True
    return False


class Faces:
    """The user's faces and which one is on the wrist."""

    def __init__(self):
        self.load()

    def load(self):
        self.entries = entries()
        self.kits = {name: toolkit(face_client(entry)) for name, entry in self.entries.items()}
        for name, kit in self.kits.items():
            kit.client.elsewhere = lambda name=name: [row for other, k in self.kits.items() if other != name
                                                      for row in k.kept().values()]
            kit.client.noted = lambda: [row['at'] for row in facts() if not row.get('shared') and not row.get('summary')]
        self.paired = [name for name, kit in self.kits.items() if kit.client.KEY.is_file()]
        self.state = stored(ROOT/'active.json')
        self.active = self.state.get('active') if self.state.get('active') in self.paired else None
        self.rows, self.missing, self.problems, self.expired = {}, [], {}, []
        self.share_settings()

    def share_settings(self):
        """Quiet hours belong to the user, so every face follows the same ones."""
        settings = next((s for s in (self.kits[name].run('settings') for name in self.paired) if s), None)
        for name in self.paired if settings else ():
            if self.kits[name].run('settings') != settings:
                self.kits[name].run('settings', settings)

    def remember(self, **changes):
        self.state.update(changes)
        write_file(ROOT/'active.json', json.dumps(self.state))

    def name(self, name, previous=None):
        """The user said which face is on, so its next visit is awaited before visits decide again."""
        now = int(time.time())
        self.choose(name, now, previous=previous, hold=now+HOLD_ACTIVE, held=(self.state.get('seen') or {}).get(name, 0))

    def choose(self, name, now, **changes):
        self.active = name
        self.remember(active=name, since=now, **changes)

    def look(self):
        """Read every paired face's results and settle which face is on the wrist. Only the face on
        display fetches from its relay, so the latest visit wins. A face whose pairing has expired no longer
        counts; with no other face left the refusal is the answer."""
        require(self.paired, 'No face is paired here')
        now, seen = int(time.time()), dict(self.state.get('seen') or {})
        self.rows, self.missing, self.problems, refused = {}, [], {}, {}
        for name in self.paired:
            try:
                answer = self.kits[name].run('results')
                require(isinstance(answer['results'], list), 'Invalid results')
                self.rows[name] = answer['results']
                if type(answer.get('watchSeenAt')) is int:
                    seen[name] = answer['watchSeenAt']
            except OFFLINE as error:
                if isinstance(error, HTTPError) and error.code == 401:
                    refused[name] = error
                else:
                    self.missing.append(name)
                    self.problems[name] = problem(self.kits[name], error)
        self.expired = list(refused)
        able = [name for name in self.paired if name not in refused]
        if not able:
            raise refused.get(self.active) or refused[self.paired[0]]
        if seen != self.state.get('seen'):
            self.remember(seen=seen)
        latest = max(able, key=lambda name: (seen.get(name, 0), name == self.active))
        if self.active not in able:
            self.choose(latest, now, previous=None)
        elif seen.get(latest, 0) > seen.get(self.active, 0) and not (
                now < self.state.get('hold', 0) and seen.get(self.active, 0) == self.state.get('held', 0)):
            self.choose(latest, now, previous=self.active)

    def changed(self):
        """The change the watch reported a moment ago, or None."""
        since, previous = self.state.get('since', 0), self.state.get('previous')
        if previous not in self.entries or time.time()-since >= JUST_CHANGED:
            return None
        return dict({'from': label_of(self.entries[previous]), 'to': label_of(self.entries[self.active])}, at=since)

    def collect(self, op='observe'):
        """Run observe or turn on the face on the wrist and add the other faces' pending results."""
        inbox, missing = {}, [name for name in self.missing if name != self.active]
        try:
            current = self.kits[self.active].run(op)
        except OFFLINE as error:
            current = dict(target=self.active, next='wait', results=[])
            missing.append(self.active)
            self.problems[self.active] = problem(self.kits[self.active], error)
        for name in self.paired:
            rows = current['results'] if name == self.active else self.rows.get(name)
            if rows:
                inbox[name] = rows
                if op == 'turn' and name != self.active:
                    self.kits[name].log_results(rows)
        current.update(active=self.active, faceChanged=self.changed(), inbox=inbox, unavailable=missing,
                       problems={name: self.problems[name] for name in missing}, expired=self.expired)
        if op == 'turn':  # One journal view across faces, the latest eight entries.
            merged = [row for kit in self.kits.values() for row in kit.recent(0)]
            current['recent'] = sorted(merged, key=lambda row: row.get('at', 0))[-8:]
        if inbox:
            current.update(next='process_results', why='results_pending')
            if op == 'turn':
                current['steps'] = ["inbox lists results by face. Each is the user's choice (answer.label) or an expiry; an expiry or no answer is not a choice.",
                                    'Handle each once, then run ack <id> for it.', 'Run turn again before writing to the watch.']
        elif self.active in missing:  # Another face that does not answer never holds up this one.
            broken = self.problems[self.active]['error'] == 'tool_error'
            current.update(next='wait', why='tool_error' if broken else 'face_unavailable')
            if op == 'turn':
                current['steps'] = [('This tool failed while it read the face on the wrist.' if broken else
                                     'The relay of the face on the wrist could not be read from here. This says nothing about the watch.')
                                    + ' Do not write this turn. problems has the reason: when the user asks, give it as it is written.']
        if op == 'turn' and current['next'] != 'wait':  # Nothing is written while waiting, so nothing is spent on it.
            kit = self.kits[self.active]
            current['today'] = current_facts(kit.zone(kit.load_settings().get('timezone', '+00:00')))
            if current['next'] != 'process_results':
                current['bond'] = self.bond()
        if op == 'turn' and current['faceChanged']:
            current['steps'] = ['The user has just changed the watch face from {from} to {to}. You are the same on both; go on from there.'.format(
                **current['faceChanged'])]+current['steps']
        return current

    def bond(self):
        """What Muse and the user share. A story that is over is told once and then forgotten."""
        bond = shared_bond()
        arc = bond['arc']
        if arc is None:
            return dict(bond, how=BOND_NOTE)
        face, item = arc['last']
        row = self.kits[face].kept().get(item, {}) if face in self.kits else {}
        left = arc['since']+ARC_LASTS-int(time.time())
        ignored = row.get('choices') and row.get('shown') and 'answer' not in row and not row.get('open')
        dropped = arc.get('out') is not None and row.get('answer') == arc['out']
        if left > 0 and not ignored and not dropped:
            told = {k: arc[k] for k in ('topic', 'next') if k in arc}
            return dict(bond, arc=dict(told, hoursLeft=-(-left//3600)), how=BOND_NOTE)
        write_file(ROOT/'bond.json', json.dumps(dict(bond, arc=None), ensure_ascii=False))
        return dict(bond, arc=None, ended=dict(topic=arc['topic'], why='The user picked the choice that drops it. Say something else, and do not bring it up again.'
                                               if dropped else 'The user saw your last question about it and did not tap. Let it rest.'
                                               if ignored else 'Two days are over. Let it rest.'), how=BOND_NOTE)

    def worn(self):
        """Whether the watch fetched lately. One that never did has as long, counted from its pairing."""
        seen = (self.state.get('seen') or {}).get(self.active) or self.state.get('since', 0)
        return time.time()-seen < AWAY

    def unreachable(self):
        """Whether no relay has answered for DOWN seconds. A refused pairing is an answer."""
        since, now = self.state.get('down'), int(time.time())
        if any(name not in self.missing for name in self.paired):
            if since is not None:
                self.remember(down=None)
            return False
        if since is None:
            self.remember(down=now)
            return False
        return now-since >= DOWN

    def hook(self):
        """One line per new event, nothing otherwise, so the hook wakes Muse only for news."""
        if not self.paired:
            return None
        kit = self.kits[self.paired[0]]
        quiet = kit.quiet_status(None)
        if quiet and quiet['active']:
            return None
        try:
            self.look()
        except HTTPError:
            pass  # Every pairing has expired. The events below say so.
        # Each is reported once until the pairing works again, or nobody would learn why the watch went silent.
        events = [name+':pairing_expired' for name in self.expired]
        if self.unreachable():
            events.append('relay:unreachable')
        events += update_events()
        if len(self.expired) == len(self.paired):
            return self.signal(events)
        events += [name+':'+key for name, rows in self.rows.items() if name != self.active for key in kit.answered(rows)]
        try:
            events += [self.active+':'+key for key in self.kits[self.active].hook_events(self.worn())]
        except OFFLINE:
            self.missing.append(self.active)  # The next minute tries again.
        if self.changed():
            events.append(self.active+':on-'+str(self.state['since']))
        return self.signal(events, 0 <= self.kits[self.active].since_look() < HANDS_OFF)

    def signal(self, events, attended=False):
        """The events not signalled before, with what to do about each kind."""
        fresh = self.kits[self.paired[0]].fresh_events(ROOT/'hook-signalled.json', sorted(events), self.missing, attended)
        said = SPOKEN_ALOUD+((':updated', UPDATED.format(INSTALL/'SKILL.md')), (':edited', EDITED.format(INSTALL)))
        steps = [text for ending, text in said
                 if any(event.endswith(ending) for event in fresh)]
        if any(not event.endswith(tuple(ending for ending, _ in said)) for event in fresh):
            steps.append('Run turn and follow its steps.')
        return dict(wake=fresh, next=' '.join(steps)) if fresh else None

    def pair(self, name):
        if name not in self.entries:
            offered = directory()
            require(name in offered and add(offered[name]['url']) == name, 'Unknown face')
            self.load()
        kit = self.kits[name]
        kit.pair()
        # This face's signalled events belong to the watch that was paired before.
        kit.fresh_events(ROOT/'hook-signalled.json', [], [other for other in self.kits if other != name])
        self.load()
        self.remember(seen={k: v for k, v in (self.state.get('seen') or {}).items() if k != name})
        # The digits came from the watch, so this face is on the wrist before its first fetch.
        self.name(name, previous=self.active if self.active != name else None)

    def owner(self, item):
        """The face a result came from."""
        self.look()
        return next((name for name, rows in self.rows.items() if any(row.get('id') == item for row in rows)), self.active)

    def listed(self):
        offered, now, seen = directory(), int(time.time()), self.state.get('seen') or {}
        return dict(active=self.active,
                    faces={name: dict(label=label_of(entry), paired=name in self.paired,
                                      **({'watchCalledMinutesAgo': max(0, now-seen[name])//60} if name in self.paired and name in seen else {}))
                           for name, entry in self.entries.items()},
                    available={name: row['label'] for name, row in offered.items() if name not in self.entries})


def part_bond(op, fields):
    """A message without its bond, and the bond. It stays on this computer."""
    if op not in ('say', 'ask') or not isinstance(fields, dict) or 'bond' not in fields:
        return fields, None
    return {k: v for k, v in fields.items() if k != 'bond'}, check_bond(fields['bond'], fields.get('choices'))


def finish_update(faces, path, receipt):
    """Finish local work for an accepted write. Never send a second message to recover an ack."""
    if 'pending' not in receipt:
        return
    if 'bond' in receipt:
        write_file(ROOT/'bond.json', json.dumps(receipt['bond'], ensure_ascii=False))
    entries = facts()
    for item in entries:
        if receipt['spoke'] and item['at'] <= receipt['at']:
            item['shared'] = True
    if not any(item.get('receipt') == receipt['digest'] for item in entries):
        entries.extend(receipt['added'])
    if entries:
        write_file(ROOT/'facts.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in entries[-FACTS_KEPT:]))
    for owner, pending in receipt['pending'].items():
        if owner not in faces.paired or receipt['owners'][owner] != pairing_id(faces.kits[owner]):
            continue  # A new pairing must never receive acknowledgments from the previous one.
        kit = faces.kits[owner]
        kit.log_results(pending)
        for row in pending:
            kit.run('ack',item=row['id'])
    write_file(path, json.dumps({k: receipt[k] for k in ('owner','digest','sent')}))


def pairing_id(kit):
    return hashlib.sha256(kit.client.KEY.read_bytes()).hexdigest()


def compact(faces, fields=None):
    """One observation across paired faces. Only confirm results after the write succeeds."""
    path = ROOT/'last-update.json'
    receipt = stored(path)
    owners = {name: pairing_id(faces.kits[name]) for name in faces.paired}
    if receipt.get('owner') in owners.values():
        finish_update(faces, path, receipt)
    if fields is not None:
        require(isinstance(fields, dict), 'Expected one update object')
        signature = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
        if receipt.get('digest') == signature and receipt.get('owner') in owners.values():
            return receipt['sent']
    faces.look()
    name = faces.active
    if fields is None and refresh(name, faces.entries[name]):
        faces = Faces()
        faces.look()
        name = faces.active
    kit = faces.kits[name]
    seen = kit.run('observe')
    received = dict(faces.rows, **{name: seen['results']})
    seen['results'] = [r for rows in received.values() for r in rows]
    rows = sorted(kit.messages()+kit.client.elsewhere(), key=lambda r:r['at'])
    now = seen['state']['now']
    original = shared_bond()
    arc = original.get('arc')
    last = next((r for r in rows if arc and r['id'] == arc['last'][1]), {})
    bond = live_bond(original, last, now)
    tz = kit.load_settings().get('timezone', '+00:00')
    turn = companion_turn(kit.client.REF, seen, rows, kit.recent(0), facts(), bond, kit.zone(tz), tz, kit.outcome)
    face = face_of(kit.client)
    can = abilities(seen['level'], face)
    if fields is None:
        kit.looked()
        if len(faces.paired) > 1:
            turn.update(active=name, faceChanged=faces.changed(), expired=faces.expired, unavailable=faces.missing)
        turn['supports'] = dict(text=face['text'], choice=face['choice'], expressions=can['expressions'],
                                actions=list(can['actions']), vibes=list(vibes(can, face)), looks=list(can['looks']),
                                reactions=list(face.get('gestures', {})) if seen['canReact'] else [])
        if 'letters' in face:
            turn['supports']['letters'] = letters_note(face)
        return turn
    change = check_bond(fields['bond'], fields.get('choices')) if 'bond' in fields else {}
    for key, limit in [('note',NOTE_LIMIT), ('summary',SUMMARY_LIMIT)]:
        if key in fields:
            require(isinstance(fields[key], str) and fields[key].strip() and len(fields[key]) <= limit, 'Invalid '+key)
    op, command, filled = watch_plan(fields, turn, can, face)
    if op in ('say','ask'):
        command['turn'] = kit.moment(seen['state'])
    sent = kit.run(op, command)
    if filled:
        sent['default_mood'] = filled
    sent.setdefault('next','done')
    receipt = dict(owner=owners[name], owners=owners, digest=signature, sent=sent, at=now, spoke='text' in fields,
                   pending={k:v for k,v in received.items() if v},
                   added=[dict(at=now,text=fields[k],summary=k=='summary',shared=True,receipt=signature)
                          for k in ('note','summary') if k in fields])
    if bond != original or change:
        receipt['bond'] = changed_bond(bond, change, name, sent.get('id'), now)
    write_file(path, json.dumps(receipt))
    finish_update(faces, path, receipt)
    return sent


def route(args):
    require(args, 'Expected turn, hook, faces, pair, catalog, preview, history, note, skip, settings or a message')
    op, *rest = args
    if op == 'note' and not rest:  # Works before any face is paired.
        return add_fact(json.load(sys.stdin))
    faces = Faces()
    if op == 'faces' and not rest:
        return faces.listed()
    if op == 'hook' and not rest:
        return faces.hook()
    if op == 'add' and len(rest) == 1:
        name = add(rest[0])
        kit = Faces().kits[name]
        paired = kit.client.KEY.is_file()
        try:
            paired and kit.run('results')
        except HTTPError as error:
            paired = error.code != 401
        except OFFLINE:
            pass  # Unknown until the relay answers.
        return dict(added=name, paired=paired, next='Run turn.' if paired else 'Run pair {} with the code from the watch.'.format(name))
    if op == 'pair' and len(rest) == 1:
        return faces.pair(rest[0])
    require(faces.paired or op in ('catalog', 'preview'), 'No face is paired here')
    if op == 'turn' and rest == ['compact']:
        return compact(faces)
    if op == 'update_watch' and not rest:
        return compact(faces, json.load(sys.stdin))
    if op == 'settings' and rest in ([], ['set']):
        kits = [faces.kits[name] for name in faces.paired]
        if not rest:
            return kits[0].run('settings')
        fields = json.load(sys.stdin)
        return [kit.run('settings', fields) for kit in kits][0]
    if op == 'use' and len(rest) == 1:
        require(rest[0] in faces.paired, 'Unknown face')
        faces.name(rest[0])
        return dict(active=faces.active)
    if op in ('get', 'ack') and len(rest) == 1:
        return faces.kits[faces.owner(rest[0])].run(op, item=rest[0])
    if op in ('turn', 'observe') and not rest:
        faces.look()
        if op == 'turn' and refresh(faces.active, faces.entries[faces.active]):
            faces = Faces()
            faces.look()
        if op == 'turn':
            faces.remember(read=faces.active)
        return faces.collect(op)
    if faces.active is None and faces.paired:
        faces.look()
    name = faces.active or name_of(HOME_ENTRY)
    kit = faces.kits[name]
    if op == 'catalog' and not rest:
        catalog = kit.run(op)
        del catalog['preview']  # That one checks act, say and ask. update_watch checks itself.
        catalog.update(tools=['turn compact','update_watch','history','note','settings','hook'],
                       update_watch=dict(required=['turn_id','requestId'], text=['text','choices','replies','reactions','more','later'],
                                         mood=['vibe','duration','look','hold','action','expression','stages'],
                                         note=NOTE_LIMIT, summary=SUMMARY_LIMIT, bond=BOND_NOTE))
        return catalog
    if op == 'history' and len(rest) <= 1:
        return kit.run(op, item=rest[0] if rest else None)
    if op == 'preview' and len(rest) == 1:
        return kit.preview(rest[0], part_bond(rest[0], json.load(sys.stdin))[0])
    require(not rest and op in WRITE+('skip',), 'Unknown operation')
    fields, bond = part_bond(op, json.load(sys.stdin))
    if op in WRITE:
        kit.writes(op, fields)
    faces.look()
    require(faces.state.get('read') == faces.active, 'Read this watch face first')
    kit = faces.kits[faces.active]  # The visit just read may have changed the face.
    seen = faces.collect()
    require(not seen['inbox'], 'Handle the results in inbox first')
    require(op == 'skip' or seen['next'] in ('ready', 'perform', 'speak'), 'Run turn again before sending ('+str(seen.get('why'))+')')
    sent = kit.run(op, fields)
    if bond:
        with contextlib.suppress(OSError):  # As with the journal, a failed write does not hide that the message went out.
            keep_bond(bond, faces.active, sent['id'])
    return sent


if __name__ == '__main__':
    os.umask(0o077)
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
        if sys.argv[1:] == ['hook']:
            self_update()  # Outside the lock: a slow network must not hold back another chat.
        with (ROOT/'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            result = route(sys.argv[1:])
            if result is not None:
                print(json.dumps(result, ensure_ascii=False))
    except Exception as e:
        info = toolkit(face_client(HOME_ENTRY)).explain(e)
        message = str(e)
        if isinstance(e, ValueError) and (message in FACE_HINTS or message.startswith('Run turn again')):
            info['next'] = FACE_HINTS.get(message, 'Run turn and follow its steps.')
        if message == 'No face is paired here':
            info['error'] = 'not_paired'
        sys.exit(json.dumps(info, ensure_ascii=False))
