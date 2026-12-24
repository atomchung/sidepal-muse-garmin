"""Muse wrist toolkit. Use alongside the paired wink_muse client, or build as one file."""
from contextlib import contextmanager
import fcntl
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
import wink_muse as client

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
from wrist_core import PROTOCOL, COMMON_LIMITS, WRITE, SPOKEN, CHECK_GAP, MESSAGE_GAP, MOOD_AHEAD, MOOD_MARGIN, LEVEL, face_of, pair_keys, abilities, unsupported, check_hold, available_gestures, next_step, next_reason, required_action, satisfies, MOOD_MINIMUM, resolve_gesture, stage_seconds, display_profile, dialogue, greeting_offer, quiet_window, in_quiet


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


def cli(args):
    os.umask(0o077)
    try:
        require(args,'Try turn or catalog')
        op=args[0]
        if op=='pair' and len(args)==1:
            return pair()
        if op=='preview' and len(args)==2:
            _,body=build(args[1],json.load(sys.stdin))
            result={'preview':body,'target':profile()['target'],'sent':False}
        elif op=='settings' and args[1:] in ([],['set']):
            result=run('settings',json.load(sys.stdin) if args[1:] else None)
        else:
            require(len(args)==(2 if op in ('get','ack') else 1) or (op=='history' and len(args)==2),'Wrong argument count')
            result=run(op,json.load(sys.stdin) if op in WRITE+('skip',) else None,args[1] if len(args)>1 else None)
        if result is not None or op!='hook':
            print(json.dumps(result,ensure_ascii=False))
    except Exception as exc:
        raise SystemExit(json.dumps(explain(exc),ensure_ascii=False))


if __name__=='__main__':
    cli(sys.argv[1:])
