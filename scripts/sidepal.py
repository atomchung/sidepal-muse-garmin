"""Wrist/1 portable decision rules. No I/O, device identifiers or endpoints."""
import re
PROTOCOL = 'wrist/1'
RELAY_LIMITS = dict(text=32, choice=12, more=90)
HOLD_LIMIT = 8  # Reactions to a long press in one mood, under half a kilobyte in the watch's storage.


WRITE = ('act', 'say', 'ask')
# Everything the goldfish can do, by name. Moods, messages, long presses and the watch's own behaviour
# share these lists, whoever is in charge of the fish.
EXPRESSIONS = ('grumpy', 'surprised', 'smile', 'wink', 'laugh', 'sleepy', 'eyeroll', 'deadpan',
               'raise_brow', 'suppress_laugh', 'resigned', 'blank')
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
    night='Night sea and a nightcap. The user says they are going to bed or taking a nap. Suits sleepy.',
    pool='Swimming pool, a yellow fish in a swim ring and sunglasses. The user is off or happy: work is done, a deadline is met, a weekend, a holiday, good news, after a workout they told you about.',
    vinyl='Spinning record, a cream fish with headphones. The user is busy concentrating, racing a deadline, listening to music or wants to be left alone. Suits deadpan, raise_brow, suppress_laugh or resigned. Not for anger.',
)
# What the watch wears from each hour of the day while Muse has not chosen a look.
LOOK_HOURS = ((6, 'day'), (14, 'vinyl'), (18, 'pool'), (21, 'night'))
# A watch reports its level with every sync. Raise it, here and in Sync.mc, when a face learns a name.
LEVEL = 1
SINCE = dict(dash=1, nuzzle=1, feed=1, day=1, night=1, pool=1, vinyl=1, more=1, hold=1)


REACTIONS = ('greet', 'tease', 'celebrate', 'relax', 'leave')
COMMON_LIMITS = dict(text=20, choice=3, count=2)  # What every face has room for.

# One face, as plain data. A new face puts its own in the client module as FACE; see docs/new-face.md.
# moods is always True: the watch holds a lasting mood and a newer message replaces the open one.
WINK = dict(
    target='Wink', ref='wink-main', label='金魚', moods=True, device='fr57047mm',
    text=24, choice=5, textWidthPx=300, choiceWidthPx=88,  # Tool policy, not pixel guarantees.
    replies=True, more=RELAY_LIMITS['more'], hold=HOLD_LIMIT,
    expressions=EXPRESSIONS, actions=ACTIONS, looks=LOOKS, lookHours=LOOK_HOURS, since=SINCE,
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
                and actions and names(actions) and names(expressions) and names(face.get('looks', ()))
                and all(isinstance(t, str) and t for d in (actions, face.get('looks', {})) for t in d.values())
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
    actions, looks = face.get('actions', {}), face.get('looks', {})
    return dict(expressions=known(face.get('expressions', ())), actions={k: actions[k] for k in known(actions)},
                looks={k: looks[k] for k in known(looks)}, more=limit('more'), hold=limit('hold'))


def unsupported(can, fields):
    """The first thing in a write that this watch cannot show: its field and what is allowed instead."""
    for part in (fields, *fields.get('stages', ()), *fields.get('hold', ())):
        for field in ('expression', 'action', 'look'):
            if field in part and (not isinstance(part[field], str) or part[field] not in can[field+'s']):
                return field, list(can[field+'s'])
    for field in ('more', 'hold'):
        if field in fields and not can[field]:
            return field, []
    return None


def dialogue(fields, limits, reply_limit=0, op=None):
    """Return only dialogue fields. Choice order also indexes optional local lines."""
    def valid(value, maximum):
        return (isinstance(value, str) and 0 < len(value) <= maximum
                and value.strip() == value and value.isprintable())

    message = {k: fields[k] for k in ('text', 'more', 'choices', 'replies', 'reactions') if k in fields}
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


CHECK_GAP = 900          # Outside quiet hours the assistant looks at the watch this often.
MOOD_MARGIN = 600        # The hook wakes the assistant for a mood that ends within this many seconds.
MOOD_AHEAD = CHECK_GAP + MOOD_MARGIN  # Once awake it replaces one that ends before the next look, which saves a wake-up.
MOOD_MINIMUM = 5400      # A required mood must last at least this long: longer than MOOD_AHEAD, or it is due again at once.
MESSAGE_GAP = 1800       # It speaks again this long after a message that is no longer waiting.


SPOKEN = ('message', 'reply')


def waiting(state):
    """Whether the latest message still waits for its first display."""
    last = state.get('lastMessage')
    return bool(last and last['open'] and not last['shown'])


def message_due(state):
    """What the character has to say now: 'reply' once the user picked an option, 'message' when no message
    waits to be seen and the last one is MESSAGE_GAP old, or None. Only a relay where a new message
    replaces the open one reports lastMessage."""
    now, last, answered = (state.get(k) for k in ('now', 'lastMessage', 'lastAnsweredAt'))
    if 'lastMessage' not in state or type(now) is not int:
        return None
    if type(answered) is int and (last is None or answered > last['at']):
        return 'reply'
    if waiting(state):
        return None
    return 'message' if last is None or now - last['at'] >= MESSAGE_GAP else None


def required_action(state, performance=None, margin=MOOD_MARGIN):
    """What the character needs now: 'mood', 'reply', 'message' or None. A mood travels beside messages, so an
    open question does not block it."""
    now = state.get('now')
    if not isinstance(state.get('busy'), bool) or type(now) is not int:
        return None
    ends = performance.get('expiresAt') if isinstance(performance, dict) else None
    if type(ends) is not int or ends - now <= margin:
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


def greeting_offer(state, results):
    """Offer a single ordinary act/say/ask per explicit, still-current greeting."""
    if next_step(state, results) != 'ready' or state.get('greetingHandled'):
        return None
    intent = state.get('intent')
    if not isinstance(intent, dict) or not isinstance(intent.get('value'), dict):
        return None
    value = intent['value']
    now, expiry = state.get('now'), intent.get('expiresAt')
    revision, when = intent.get('revision'), value.get('occurredAt')
    if (value.get('intent') != 'greet' or any(type(n) is not int for n in (now, expiry, revision, when))
            or revision < 1 or not now - 3600 < when <= now + 60 or now >= expiry):
        return None
    return dict(requestId='greet-'+str(revision), occurredAt=when, expiresAt=expiry)


from contextlib import contextmanager
import fcntl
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
        'invalid_choices': 'say takes no choices. ask takes exactly two different ones, short enough for this face. There is no single button.',
        'question_frequency_limit': 'Questions are rate limited. Use say or act, or stay silent; ask again after retryAfter seconds.',
        'unauthorized': 'The pairing is no longer valid. Tell the user; pair again only when they ask.',
        'not_paired': 'This face is not paired here. Tell the user; pair only when they ask.',
        'interaction_not_found': 'That item does not exist for this pairing. Run turn.',
        'no_terminal_result': 'That item has no answer or expiry yet. Keep it and run turn later.',
        'storage_unavailable': 'The relay is busy. Retry the same command later with the same requestId and content.',
    }
    STATUS_HINTS = {401: HINTS['unauthorized'], 404: 'Run turn; that item or route does not exist.',
                    409: 'The relay state changed. Run turn before writing again.', 410: 'That item is gone. Run turn.',
                    422: 'The relay rejected the content. Check it with preview and the options from turn.',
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
        pose='/'.join(sorted(pair_keys(face),reverse=True))
        advanced=dict(stages='act only, 1..6 explicit {}/duration, total <=86400s, plays in order'.format(pose),
                      duration='1..86400 seconds; allowed while a message is open')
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


    def build(op, fields):
        require(op in WRITE and isinstance(fields,dict),'Expected act, say or ask with JSON')
        require(not placeholders(fields),'Replace every <placeholder> from the template first')
        face,current = face_data(),profile()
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
            allowed.add('more')
        reply_limit=limits['text'] if current['display']['replyDepth'] and 'duration' not in fields else 0
        dialogue(fields, limits, reply_limit, op)
        if 'reactions' in fields:
            gestures=available_gestures(face, current['activities'])
            require(all(g is None or g in gestures for g in fields['reactions']), 'Unsupported reaction')
        require(not fields.keys()-allowed,'Unsupported field for this tool or character')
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
                   'not have reached the watch, and it says nothing. (waiting): not displayed yet. Everything except the picked option is what you wrote.')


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
                rows.append((local.strftime('%Y-%m-%d'), ' '.join(filter(None, (local.strftime('%H:%M'), row['text'], options, outcome(row))))))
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
                                       'action', 'expression', 'duration', 'look', 'hold') if k in fields}
        if 'stages' in fields:
            kept['stages'] = len(fields['stages'])
            looks = [stage['look'] for stage in fields['stages'] if 'look' in stage]
            if looks:
                kept['looks'] = looks
        return dict(op=op, **kept)


    def observe(margin=MOOD_AHEAD):
        state=read('context')
        results=read('results')['results']
        info=client.call('/interactions/express')  # What the watch reported at its last sync.
        quiet=quiet_status(state.get('now'))
        hush=bool(quiet and quiet['active'])
        current=profile()
        required=None if hush else required_action(state,info.get('performance'),margin)
        step=next_step(state,results,hush,required)
        return dict(level=info.get('level') or 0,target=current['target'],display=current['display'],canReact=info.get('canReact') is True,
                    canBranch=info.get('canBranch') is True,state=state,results=results,performance=info.get('performance'),look=info.get('look'),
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
        text='<text up to {} characters>'.format(limits['text'])
        pick='<up to {} characters>'.format(limits['choice'])
        out=dict(say=dict(json=dict(requestId=rid,text=text)),
                 ask=dict(json=dict(requestId=rid,text=text,choices=[pick,pick]),
                          note='Two different choices. The answer arrives later as a result.'),
                 act=dict(json=dict(requestId=rid,gesture=names(', '.join(gestures))),
                          note='A short cue shown for about 8 seconds.'))
        if face.get('expressions'):
            # Without a face the watch shows deadpan, so every line would look the same.
            for name in ('say','ask'):
                out[name]['json']['expression']=names(', '.join(shows['expressions']))
            out['say']['note']='The expression shows with the text. Match the line and vary it from recent.'
        if current['display']['replyDepth'] and (can['replies'] or can['reactions']):
            extra={}
            if can['replies']:
                extra['replies']=['<line shown after choice 1, or null>','<line shown after choice 2, or null>']
            if can['reactions']:
                extra['reactions']=['<gesture after choice 1, or null>','<gesture after choice 2, or null>']
            out['ask_with_follow_up']=dict(json=dict(out['ask']['json'],**extra),
                note='The watch plays the chosen side at once. Set at least one side; null keeps a side silent.')
        if limits.get('more') and shows['more']:
            for name in ('say','ask','ask_with_follow_up'):
                if name in out:
                    out[name]['more']='Optional field "more": up to {} characters, opened by holding the bubble.'.format(limits['more'])
        floor='at least {} '.format(MOOD_MINIMUM) if required else ''
        pose=dict(action=names(', '.join(shows['actions'])))
        pair=dict(action='<action>')
        if face.get('expressions'):
            pose['expression'],pair['expression']=names(', '.join(shows['expressions'])),'<expression>'
        out['mood']=dict(json=dict(requestId=rid,**pose,duration='<whole seconds, {}up to 86400>'.format(floor)),
            note='Holds until duration ends, survives sleep and pauses while a message shows. watch.shows.actions says what each action looks like.')
        stage=dict(pair,duration='<whole seconds>')
        out['scenes']=dict(json=dict(requestId=rid,stages=[stage,stage]),
            note='1 to 6 stages played in order from acceptance, {}86400 seconds in total.'.format(floor or 'up to '))
        # Beside the template, not in it: a field to fill in would put a look on every mood.
        if shows['hold']:
            for name in ('mood','scenes'):
                out[name]['json']['hold']=[pair,pair]
            out['mood']['hold']=HOLD_NOTE.format(shows['hold'],*('pairs','pair') if face.get('expressions') else ('actions','action'))
            out['scenes']['hold']='As in mood.hold. One set for all stages.'
        if shows['looks']:
            out['mood']['look']=dict(choices=shows['looks'],rule=look_rule(face))
            out['scenes']['look']='Any stage may add one look from mood.look, under the same rule.'
        if not can.get('cue',True):
            del out['act']
        if required:
            out={name:item for name,item in out.items() if name in REQUIRED_OPTIONS[required]}
        for name,item in out.items():
            op='act' if name in ('act','mood','scenes') else ('ask' if name.startswith('ask') else 'say')
            item['run']='preview {0} with this JSON, then {0} with the same JSON'.format(op)
        return out


    HOLD_NOTE=('Your answers when the user holds the character: 1 to {0} {1}, how many is up to you. It plays the next {2} on each long '
               'press, at once and also offline, and starts over after the last. They may repeat across moods. The set ends with '
               'the mood. Drop the field to leave long presses to the watch.')
    LOOK_RULE=('Leave look out by default; the watch then {}. Add "look" to the JSON only when '
               'you can point to the message or answer it responds to, and not the same one twice in a row. It starts and ends '
               'with the mood. Never choose it from guessed health, sleep or activity.')


    SCENE_RULE='watch.lastSeen is where the user last saw the character. A line may pick up from there. It says nothing about the user.'


    def look_rule(face):
        hours=', '.join('{} from {}:00'.format(name,hour) for hour,name in face.get('lookHours',()))
        return LOOK_RULE.format('changes it through the day by its own clock: '+hours if hours else 'keeps its own')


    TALK=('say','ask','ask_with_follow_up')
    REQUIRED_OPTIONS=dict(mood=('mood','scenes'),message=TALK,reply=TALK)
    REQUIRED_WHY=dict(mood='The watch has no mood, or it ends before your next look.',
                      message='No message of yours is waiting to be seen, and you have said nothing for {} minutes.'.format(MESSAGE_GAP//60),
                      reply='The user picked an option on the watch and you have not answered there yet.')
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


    def before_writing(seen):
        return BEFORE_WRITING+([SCENE_RULE] if last_seen(seen) else [])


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
            out=[REQUIRED_WHY[seen['required']]+' Send one say or ask now; skip is refused until you do.']
            if seen['greeting']:
                out.append('The user also long-pressed the watch. Use requestId {} for this message.'.format(seen['greeting']['requestId']))
            return out+before_writing(seen)+['Pick JSON from options, replace every <placeholder>, run preview with it, then send the same JSON.']
        if seen['required']:
            out=[REQUIRED_WHY[seen['required']]+' Give the character one now with act; skip and messages are refused until you do.',
                 'Choose it from the conversation and the time of day, and make it differ from the last one in recent.',
                 'Pick JSON from options, replace every <placeholder>, run preview with it, then send the same JSON.']
            if seen['greeting']:
                return out+['Then run turn again and answer the long press.']
            return out+['Then run turn again and follow its steps.']
        out=['Say something with say or ask if you have something to say. If not, change the mood or action with act, or leave things as they are and run skip with a short reason.']
        if why=='message_waiting':
            out=['Your last message has not been displayed yet. Leave it there, unless you have something you would rather say: '
                 'a say or ask replaces it. You can also change the mood with act, or run skip with a short reason.']
        out+=before_writing(seen)
        if seen['greeting']:
            out.append('The user long-pressed the watch. Reply with requestId {} in one say, ask or short act, without duration or stages.'.format(seen['greeting']['requestId']))
        out.append('Pick JSON from options, replace every <placeholder>, run preview with it, then send the same JSON.')
        return out


    def log_results(results):
        """Journal each result the first time it is seen."""
        logged={(row.get('op'),row.get('id')) for row in recent(0) if isinstance(row,dict)}
        for row in results:
            if isinstance(row,dict) and ('result',row.get('id')) not in logged:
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
        # look is what Muse chose. lastSeen is where the user last saw the character; the watch never derives it from health.
        face=dict(lastMessage=state.get('lastMessage'),shows=dict(shows,looks=list(shows['looks'])))
        if face_data().get('looks'):
            face['look']=(seen['performance'] or {}).get('look','auto: the watch picks by the time of day')
            scene=last_seen(seen)
            if scene:
                face['lastSeen']=scene
        # The whole record goes out when Muse is about to write.
        told=dict(history=history()) if seen['next'] in ('speak','ready') else {}
        return dict(told,target=seen['target'],next=seen['next'],why=seen['why'],required=seen['required'],quiet=seen['quiet'],
                    results=results,greeting=seen['greeting'],
                    watch=dict(busy=state.get('busy'),lastQuestion=state.get('lastQuestion'),
                               secondsSinceAnswer=state.get('secondsSinceAnswer'),
                               lastTickle=state.get('lastTickle'),performance=seen['performance'],**face),
                    can=dict(replies=can['replies'],reactions=can['reactions']),limits=limits,options=options(can,seen['required']),
                    recent=recent(),steps=steps(seen))


    def refuse_until_performed(op, fields=None):
        """Refuse silence, or a message while the character still needs a mood. A message that also carries a
        mood is still a message, so only act counts for a mood. The watch gets no messages in quiet hours. Returns the observation."""
        seen=observe()
        required=seen['required']
        if op=='skip' and seen['results']:
            raise Refused(dict(error='results_pending',next='Handle each result and run ack <id> for it, then run turn again.'))
        if op in ('say','ask') and seen['quiet'] and seen['quiet']['active']:
            raise Refused(dict(error='quiet_hours',next='Messages wait until quiet hours end. Use the chat if the user is there.'))
        if required is None or satisfies(required,op,fields):
            return seen
        if required in SPOKEN:
            raise Refused(dict(error=required+'_due',next=REQUIRED_WHY[required]+' Send one say or ask from the options in turn.'))
        raise Refused(dict(error=required+'_due',
            next=REQUIRED_WHY[required]+' Send options.'+required+' from turn first'
                 +', lasting at least {} seconds. Then run turn again.'.format(MOOD_MINIMUM)))


    REMIND_AFTER=300  # One missed wake-up must not leave the watch without a mood or an answer for long.


    def looked():
        """Muse has just looked at this watch or written to it. The next check counts from here."""
        if client.KEY.is_file():
            try:
                write_private(client.HOME/'looked', str(int(time.time())))
            except OSError:
                pass  # The next check only comes sooner.


    def check_due():
        """Whether CHECK_GAP has passed since Muse last looked."""
        try:
            return int(time.time())-int((client.HOME/'looked').read_text())>=CHECK_GAP
        except (OSError, ValueError):
            return True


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
        seen=observe(MOOD_MARGIN)
        keys=answered(seen['results'])
        if worn and check_due():
            keys.append('check_due')
        if seen['greeting']:
            keys.append(seen['greeting']['requestId'])
        if seen['required'] and (worn or seen['required']=='reply'):
            keys.append(seen['required']+'_due')
        return keys


    def fresh_events(path, events, missing=()):
        """Events not signalled before. One that stays due is signalled again after REMIND_AFTER seconds,
        a check after CHECK_GAP. missing names the faces that did not answer: their earlier events stay known."""
        now=int(time.time())
        try:
            old=json.loads(path.read_text())
        except (OSError, ValueError):
            old={}
        old=old if isinstance(old,dict) else {}
        def again(event):
            gap=CHECK_GAP if event.split(':')[-1]=='check_due' else REMIND_AFTER
            return event.endswith('_due') and now-old[event]>=gap
        fresh=[e for e in events if type(old.get(e)) is not int or again(e)]
        tmp=path.with_name(path.name+'.tmp')
        kept={e:at for e,at in old.items() if e.split(':')[0] in missing}
        tmp.write_text(json.dumps(dict(kept,**{e:now if e in fresh else old[e] for e in events})))
        os.replace(tmp,path)
        return fresh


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
            return dict(error='invalid_input', detail=str(exc), next='Fix the JSON, then check it with preview and the options from turn.')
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
            route,body=build(op,fields)
            seen=refuse_until_performed(op,fields)
            check_supported(abilities(seen['level'],face_data()),body)
            if 'replies' in body or 'reactions' in body:
                info=client.call('/interactions/express')
                if 'replies' in body:
                    require(info.get('canBranch') is True,'The watch has not reported reply support')
                if 'reactions' in body:
                    require(info.get('canReact') is True,'The watch has not reported reaction support')
            try:
                sent=client.call(route,'POST',body)
            except HTTPError as exc:
                info=explain(exc)
                note(dict(summary(op,fields),error=info['error']))
                raise Refused(info) from None
            note(dict(summary(op,fields),id=sent.get('id',sent.get('interactionId'))))
            looked()
            return dict(target=profile()['target'],status='accepted',requestId=body['requestId'],
                        id=sent.get('id',sent.get('interactionId')),expiresAt=sent.get('expiresAt'))
        result=read(op,item)
        if op=='ack':
            note(dict(op='ack',id=item))
        return result



    return SimpleNamespace(run=run, build=build, client=client, explain=explain, recent=recent, kept=kept, log_results=log_results, hook_events=hook_events, answered=answered, fresh_events=fresh_events, quiet_status=quiet_status, pair=pair, zone=zone, load_settings=load_settings)


HOME_ENTRY = json.loads('{"url": "https://sidepal.paceandstaystrong.com", "ref": "wink-main", "face": {"target": "Wink", "ref": "wink-main", "label": "金魚", "moods": true, "device": "fr57047mm", "text": 24, "choice": 5, "textWidthPx": 300, "choiceWidthPx": 88, "replies": true, "more": 90, "hold": 8, "expressions": ["grumpy", "surprised", "smile", "wink", "laugh", "sleepy", "eyeroll", "deadpan", "raise_brow", "suppress_laugh", "resigned", "blank"], "actions": {"idle": "Swims around the lower half.", "dash": "Swims quick laps.", "approach": "Comes up close below the time.", "seek": "Bobs and blows bubbles.", "play": "Spins around.", "rest": "Sinks low and dozes.", "retreat": "Backs away and gets small.", "nuzzle": "Turns to the user, comes close, nuzzles and swims back. The expression shows afterwards.", "feed": "Eats a pellet. The expression shows afterwards."}, "looks": {"day": "Plain sea in daylight. The user has just got up, or you want to end an earlier look.", "night": "Night sea and a nightcap. The user says they are going to bed or taking a nap. Suits sleepy.", "pool": "Swimming pool, a yellow fish in a swim ring and sunglasses. The user is off or happy: work is done, a deadline is met, a weekend, a holiday, good news, after a workout they told you about.", "vinyl": "Spinning record, a cream fish with headphones. The user is busy concentrating, racing a deadline, listening to music or wants to be left alone. Suits deadpan, raise_brow, suppress_laugh or resigned. Not for anger."}, "lookHours": [[6, "day"], [14, "vinyl"], [18, "pool"], [21, "night"]], "since": {"dash": 1, "nuzzle": 1, "feed": 1, "day": 1, "night": 1, "pool": 1, "vinyl": 1, "more": 1, "hold": 1}, "gestures": {"greet": {"action": "approach", "expression": "smile"}, "tease": {"action": "seek", "expression": "suppress_laugh"}, "celebrate": {"action": "play", "expression": "laugh"}, "relax": {"action": "rest", "expression": "sleepy"}, "leave": {"action": "retreat", "expression": "eyeroll"}}}}')

"""One Muse, every face its user wears. wrist_pack.py puts this file after the core and the toolkit.

A face is an entry of plain data: the address of its relay, its ref, and what it can show. HOME_ENTRY, written by
the packer, is the face this tool came with. The others are fetched from their relays when the user adds or pairs
them, so a new face needs no new tool.
"""
from http.client import HTTPException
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
AWAY = 2700        # A watch that has not fetched for this long is off, so nothing new is made for it.
DOWN = 1800        # The user hears about relays that have not answered for this long.
FACT_LENGTH = 80   # Every turn carries the facts, so each is one short line.
FACTS_SHOWN = 12
FACTS_KEPT = 200
EVENING = 18       # Facts from yesterday count from this hour, so the first turn of a day knows how the last one ended.
FACE_HINTS = {
    'No face is paired here': 'Ask the user for the six digits on the watch and which face shows them, then run pair <face>.',
    'Unknown face': 'Run faces for the names. A face that is not listed needs its relay address: run add <https address> first.',
    'This face already has another address': 'Tell the user. Only when they confirm that its relay moved, delete its file under ~/.config/wrist-assistant/faces.',
    'Read this watch face first': 'Run turn and write for the face it names. The user may have changed it.',
    'Handle the results in inbox first': 'Run ack <id> for each result, then run turn again.'}


EXPIRED = 'Tell the user once, in the chat, that the face named before :pairing_expired needs a new pairing code. Run pair when they give it.'
UNREACHABLE = 'Tell the user once, in the chat, that the watch service has not answered for a while. The pairing is kept; nothing to do.'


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
    headers = {'User-Agent': 'WristTools/1.0', 'Content-Type': 'application/json'}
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


def face_client(entry):
    """What the toolkit needs to reach one face: its relay, its folder and what it can show."""
    ref = entry['ref']
    HOME = Path.home()/'.config'/FOLDERS.get(ref, 'wrist-'+ref.removesuffix('-main'))
    KEY = HOME/'agent'

    def call(path, method='GET', body=None, auth=True):
        return request(entry['url']+'/v1/muse'+path, method, body, KEY.read_text().strip() if auth else None)

    def main(args):
        """Redeem the six digits on standard input. The old credential stays until they work."""
        require(args == ['pair'], 'Unknown operation')
        code = sys.stdin.readline().strip().replace(' ', '')
        require(re.fullmatch('[0-9]{6}', code), 'Give the six digits on standard input')
        HOME.mkdir(parents=True, exist_ok=True, mode=0o700)
        token = call('/link', 'POST', dict(code=code), False)['agentToken']
        require(re.fullmatch('[a-zA-Z0-9_-]{43}', token), 'Unexpected credential')
        write_file(KEY, token)
        print(json.dumps(call('/interactions/context?conversationRef='+ref), ensure_ascii=False))

    client = SimpleNamespace(BASE=entry['url']+'/v1/muse', HOME=HOME, KEY=KEY, REF=ref, call=call, main=main)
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
        if op == 'turn' and current['faceChanged']:
            current['steps'] = ['The user has just changed the watch face from {from} to {to}. You are the same on both; go on from there.'.format(
                **current['faceChanged'])]+current['steps']
        return current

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
        if len(self.expired) == len(self.paired):
            return self.signal(events)
        events += [name+':'+key for name, rows in self.rows.items() if name != self.active for key in kit.answered(rows)]
        try:
            events += [self.active+':'+key for key in self.kits[self.active].hook_events(self.worn())]
        except OFFLINE:
            self.missing.append(self.active)  # The next minute tries again.
        if self.changed():
            events.append(self.active+':on-'+str(self.state['since']))
        return self.signal(events)

    def signal(self, events):
        """The events not signalled before, with what to do about each kind."""
        fresh = self.kits[self.paired[0]].fresh_events(ROOT/'hook-signalled.json', sorted(events), self.missing)
        steps = [text for ending, text in ((':pairing_expired', EXPIRED), ('relay:unreachable', UNREACHABLE))
                 if any(event.endswith(ending) for event in fresh)]
        if any(not event.endswith((':pairing_expired', 'relay:unreachable')) for event in fresh):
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
        offered = directory()
        return dict(active=self.active,
                    faces={name: dict(label=label_of(entry), paired=name in self.paired) for name, entry in self.entries.items()},
                    available={name: row['label'] for name, row in offered.items() if name not in self.entries})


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
        return dict(added=name, paired=paired, next='Run turn.' if paired else 'Run pair {} with the six digits on the watch.'.format(name))
    if op == 'pair' and len(rest) == 1:
        return faces.pair(rest[0])
    require(faces.paired or op in ('catalog', 'preview'), 'No face is paired here')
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
        return kit.run(op)
    if op == 'history' and len(rest) <= 1:
        return kit.run(op, item=rest[0] if rest else None)
    if op == 'preview' and len(rest) == 1:
        _, body = kit.build(rest[0], json.load(sys.stdin))
        return dict(target=kit.run('catalog')['target'], sent=False, preview=body)
    require(not rest and op in WRITE+('skip',), 'Unknown operation')
    fields = json.load(sys.stdin)
    if op in WRITE:
        kit.build(op, fields)
    faces.look()
    require(faces.state.get('read') == faces.active, 'Read this watch face first')
    kit = faces.kits[faces.active]  # The visit just read may have changed the face.
    seen = faces.collect()
    require(not seen['inbox'], 'Handle the results in inbox first')
    require(op == 'skip' or seen['next'] in ('ready', 'perform', 'speak'), 'Run turn again before sending ('+str(seen.get('why'))+')')
    return kit.run(op, fields)


if __name__ == '__main__':
    os.umask(0o077)
    try:
        ROOT.mkdir(parents=True, exist_ok=True)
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
