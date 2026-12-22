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
HISTORY = 500       # Messages in one turn. history <day> reads the ones before.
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
    'unsupported_button': 'The watch face installed now draws two choices or none. Leave choices out of say.',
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
from wrist_core import PROTOCOL, COMMON_LIMITS, WRITE, SPOKEN, CHECK_GAP, MESSAGE_GAP, LEVEL, WINK, face_of, pair_keys, abilities, unsupported, check_hold, available_gestures, next_step, next_reason, required_action, satisfies, MOOD_MINIMUM, resolve_gesture, stage_seconds, display_profile, dialogue, greeting_offer, quiet_window, in_quiet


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


def has_moods():
    """A face with moods holds one between messages, and a newer message replaces the open one."""
    return face_data()['moods']


# The packer can include an optional private watch profile. Only the
# selected profile binds to a credential. No endpoint is accepted on stdin.
JOLLY_PROFILE = None


def select(name):
    if name == 'wink':
        require(client.REF == 'wink-main', 'Wink unavailable')
        return
    require(name == 'jolly' and JOLLY_PROFILE and client.REF == 'wink-main',
            'Profile unavailable')
    from pathlib import Path
    client.BASE, client.CATALOG = JOLLY_PROFILE
    client.REF = 'musewrist-main'
    client.HOME = Path.home()/'.config'/'muse-wrist'
    client.KEY = client.HOME/'agent'


def profile():
    """What this face can show, for the catalog and for checking a write."""
    face=face_data()
    target,display=face['target'],display_profile(face)
    limits='{text} characters, choices up to {choice} each'.format(**display['toolLimits'])
    if not face['moods']:
        actions = client.CATALOG['activities']
        return dict(target=target, display=display, activities={a['action']:a['name'] for a in actions},
                    independentExpression=False, continuousLook=True, durationControl=False,
                    limits='Traditional Chinese, '+limits)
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
    moods=face['moods']
    fields = resolve_gesture(face, current['activities'], fields)
    if moods and op=='act' and 'stages' in fields:
        require(set(fields)-{'hold'}=={'requestId','stages'} and isinstance(fields['requestId'],str)
                and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_:-]{0,79}',fields['requestId']),
                'Stages are a standalone act; only hold can go with them')
        stage_seconds(fields['stages'],face)
        if 'hold' in fields:
            check_hold(fields['hold'],face)
        check_supported(abilities(LEVEL,face),fields)
        return '/interactions/express',dict(fields,conversationRef=client.REF)
    allowed={'requestId','action'}
    if moods:
        allowed.update(('duration','look','hold'))
        if face.get('expressions'):
            allowed.add('expression')
    allowed.update(('text','choices','replies','reactions'))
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
    if moods:
        if 'hold' in fields:
            check_hold(fields['hold'],face)
        check_supported(abilities(LEVEL,face),fields)
    body=dict(fields,conversationRef=client.REF)
    if not moods:
        if 'action' in fields:
            activity=next((a for a in client.CATALOG['activities'] if a['action']==fields['action']),None)
            require(activity,'Unknown activity, check catalog')
            body['expression']=activity['expression']
        else:
            body['expression']='smile'  # Required protocol field. No action preserves live outfit.
    elif 'duration' in fields:
        require(('expression' in fields or 'action' in fields) and type(fields['duration']) is int
                and 1<=fields['duration']<=86400,'Invalid performance duration')
        return '/interactions/express',body
    else:
        require(not {'look','hold'}&set(fields),'look and hold belong to a mood; add duration')
        if face.get('expressions'):
            body.setdefault('expression','deadpan')
    # On a face with moods the next message replaces this one. The hour only matters when none comes.
    body['ttlSec']=3600 if moods else 1800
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


def messages():
    """Every message sent to the user's watch, oldest first, with what became of it.

    The relay knows what the watch showed and what the user picked, but forgets a pairing once a
    new one replaces it. The copy here outlives new pairings and new versions of this tool."""
    with alone():
        rows = {row['id']: {k: row[k] for k in ('id', 'at', 'text', 'choices') if k in row} for row in recent(0)
                if row.get('op') in WRITE and row.get('id') and row.get('text') and 'error' not in row}
        rows.update((row['id'], row) for row in saved('history.jsonl'))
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
    if row['shown']:
        return '(shown, not tapped)' if row.get('choices') else '(shown)'
    return '(waiting)' if row.get('open') else '(not shown)'


HISTORY_KEY = ('time, text, [options], then what became of that message: → the option the user picked. (shown, not tapped): displayed, no '
               'option picked; the topic may not interest the user, or they were busy, so conclude only from several of one kind. '
               '(shown): displayed; it had no options, so there was no way to answer and it says nothing. (not shown): never displayed; it may '
               'not have reached the watch, and it says nothing. (waiting): not displayed yet. Everything except the picked option is what you wrote.')


def history(day=None):
    """One line per message under its day: the latest HISTORY of them, or the latest up to and including one day."""
    require(day is None or re.fullmatch('[0-9]{4}-[0-9]{2}-[0-9]{2}', day), 'history takes a day such as 2026-12-22')
    from datetime import datetime
    name = load_settings().get('timezone', '+00:00')
    where, rows = zone(name), []
    for row in messages():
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


def scene_age():
    """Seconds since this tool last changed the scene on the paired watch, or None."""
    rows=[row for row in recent(0) if isinstance(row,dict)]
    paired=max((n for n,row in enumerate(rows) if row.get('op')=='pair'),default=-1)
    changed=[row['at'] for row in rows[paired+1:] if row.get('op') in WRITE
             and 'error' not in row and ('action' in row or 'gesture' in row) and type(row.get('at')) is int]
    return int(time.time())-max(changed) if changed else None


def capabilities():
    """What the watch reported at its last sync. Empty when the relay has no such route."""
    moods=has_moods()
    if not moods and not profile()['display']['replyDepth']:
        return {}
    try:
        return client.call('/interactions/express')
    except HTTPError as exc:
        if moods or exc.code not in (404,405):
            raise
        exc.close()
        return {}


def observe():
    state=read('context')
    results=read('results')['results']
    info=capabilities()
    quiet=quiet_status(state.get('now'))
    hush=bool(quiet and quiet['active'])
    current,moods=profile(),has_moods()
    required=None if hush else required_action(moods,state,info.get('performance'),None if moods else scene_age())
    step=next_step(state,results,hush,required)
    level=dict(level=info.get('level') or 0) if moods else {}
    return dict(level,target=current['target'],display=current['display'],canReact=info.get('canReact') is True,
                canBranch=info.get('canBranch') is True,state=state,results=results,performance=info.get('performance'),
                greeting=greeting_offer(state,results) if step in ('ready','perform','speak') else None,next=step,
                why=next_reason(state,results,hush,required),required=required,quiet=quiet)


def options(can, required=None):
    """Ready-to-edit JSON for what this face can show now. Every <placeholder> must be replaced.
    While a mood or scene is required, only the entries that provide it are offered."""
    face,current=face_data(),profile()
    limits=current['display']['toolLimits']
    shows=can.get('shows') or abilities(LEVEL,WINK if not face['moods'] else face)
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
    if face['moods'] and face.get('expressions'):
        # Without a face the watch shows deadpan, so every line would look the same.
        for name in ('say','ask'):
            out[name]['json']['expression']=names(', '.join(shows['expressions']))
        out['say']['note']='The expression shows with the text. Match the line and vary it from recent.'
    if current['display']['replyDepth'] and shows['button']:
        out['say']['json']['choices']=[pick]
        out['say']['note']=(out['say'].get('note','')+' The one choice is a button: write what the user would say back, such as Go on or Night. '
                             'It arrives later as a result. Use ask when there are two real answers.').strip()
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
    if not face['moods']:
        out['scene']=dict(json=dict(requestId=rid,action=names(', '.join(current['activities']))),
            note="{} keeps this activity as the live scene until the next one or the user's long press.".format(face['target']))
    else:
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
        op='act' if name in ('act','mood','scene','scenes') else ('ask' if name.startswith('ask') else 'say')
        item['run']='preview {0} with this JSON, then {0} with the same JSON'.format(op)
    return out


HOLD_NOTE=('Your answers when the user holds the character: 1 to {0} {1}, how many is up to you. It plays the next {2} on each long '
           'press, at once and also offline, and starts over after the last. They may repeat across moods. The set ends with '
           'the mood. Drop the field to leave long presses to the watch.')
LOOK_RULE=('Leave look out by default; the watch then {}. Add "look" to the JSON only when '
           'you can point to the message or answer it responds to, and not the same one twice in a row. It starts and ends '
           'with the mood. Never choose it from guessed health, sleep or activity.')


def look_rule(face):
    hours=', '.join('{} from {}:00'.format(name,hour) for hour,name in face.get('lookHours',()))
    return LOOK_RULE.format('changes it through the day by its own clock: '+hours if hours else 'keeps its own')


TALK=('say','ask','ask_with_follow_up')
REQUIRED_OPTIONS=dict(mood=('mood','scenes'),scene=('scene',),message=TALK,reply=TALK)
REQUIRED_WHY=dict(mood='The watch has no mood, or it ends within 10 minutes.',
                  scene='The scene has not changed for 4 hours.',
                  message='No message of yours is waiting to be seen, and you have said nothing for {} minutes.'.format(MESSAGE_GAP//60),
                  reply='The user picked an option on the watch and you have not answered there yet.')
BEFORE_WRITING=['Read history first. Do not repeat a line from it. Asking an unanswered question again is up to you and is no repeat; use a new requestId.',
                'Shown but not tapped can mean that the topic does not interest the user, or that they were busy: conclude only from several '
                'of one kind, and keep it as your observation. Not shown, and a line without options, say nothing. Never blame the user or press for an answer.']


def steps(seen):
    """Short instructions for this state, so the schedule text need not carry the state machine."""
    why,results=seen['why'],seen['results']
    if why=='results_pending':
        out=["Each result is the user's choice (answer.label) or an expiry. An expiry, a hidden message or no answer is not a choice.",
             'Respond in the conversation as needed, then run ack <id> for each result.',
             'Run turn again before writing to the watch.']
        if has_moods() and not (seen['quiet'] or {}).get('active') and any(isinstance(row,dict) and row.get('answer') for row in results):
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
        return out+BEFORE_WRITING+['Pick JSON from options, replace every <placeholder>, run preview with it, then send the same JSON.']
    if seen['required']:
        out=[REQUIRED_WHY[seen['required']]+' Give the character one now with act; skip and messages are refused until you do.',
             'Choose it from the conversation and the time of day, and make it differ from the last one in recent.',
             'Pick JSON from options, replace every <placeholder>, run preview with it, then send the same JSON.']
        if seen['greeting']:
            return out+['Then run turn again and answer the long press.']
        return out+['Then run turn again and follow its steps.']
    if has_moods():
        out=['Say something with say or ask if you have something to say. If not, change the mood or action with act, or leave things as they are and run skip with a short reason.']
        if why=='message_waiting':
            out=['Your last message has not been displayed yet. Leave it there, unless you have something you would rather say: '
                 'a say or ask replaces it. You can also change the mood with act, or run skip with a short reason.']
        out+=BEFORE_WRITING
    else:
        out=['You may stay silent or send one say, ask or act. To stay silent on purpose, run skip with a short reason.']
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
    limits,face=profile()['display']['toolLimits'],{}
    moods=has_moods()
    if moods:
        shows=can['shows']=abilities(seen['level'],face_data())
        limits=dict(limits,more=shows['more'],hold=shows['hold'])
        can['cue']=state.get('busy') is False  # A short cue would take the place of an open message.
        # The look is what Muse chose, never what the watch measured.
        face=dict(lastMessage=state.get('lastMessage'),shows=dict(shows,looks=list(shows['looks'])))
        if face_data().get('looks'):
            face['look']=(seen['performance'] or {}).get('look','auto: the watch picks by the time of day')
    # The whole record goes out when Muse is about to write.
    told=dict(history=history()) if moods and seen['next'] in ('speak','ready') else {}
    return dict(told,target=seen['target'],next=seen['next'],why=seen['why'],required=seen['required'],quiet=seen['quiet'],
                results=results,greeting=seen['greeting'],
                watch=dict(busy=state.get('busy'),lastQuestion=state.get('lastQuestion'),
                           secondsSinceAnswer=state.get('secondsSinceAnswer'),
                           lastTickle=state.get('lastTickle'),performance=seen['performance'],**face),
                can=dict(replies=can['replies'],reactions=can['reactions']),limits=limits,options=options(can,seen['required']),
                recent=recent(),steps=steps(seen))


def refuse_until_performed(op, fields=None):
    """Refuse silence, or a message while the character still needs a mood or scene. A message that
    also carries a mood is still a message, so only act counts for a mood. A face with moods gets no
    messages in quiet hours. Returns the observation."""
    seen=observe()
    required=seen['required']
    if op=='skip' and seen['results']:
        raise Refused(dict(error='results_pending',next='Handle each result and run ack <id> for it, then run turn again.'))
    if has_moods() and op in ('say','ask') and seen['quiet'] and seen['quiet']['active']:
        raise Refused(dict(error='quiet_hours',next='Messages wait until quiet hours end. Use the chat if the user is there.'))
    if required is None or satisfies(required,op,fields):
        return seen
    if required in SPOKEN:
        raise Refused(dict(error=required+'_due',next=REQUIRED_WHY[required]+' Send one say or ask from the options in turn.'))
    raise Refused(dict(error=required+'_due',
        next=REQUIRED_WHY[required]+' Send options.'+required+' from turn first'
             +(', lasting at least {} seconds'.format(MOOD_MINIMUM) if required=='mood' else '')+'. Then run turn again.'))


REMIND_AFTER=300  # One missed wake-up must not leave the watch without a mood or an answer for long.
SCENE_REMIND_AFTER=1800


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


def hook_events(active=True):
    """What a polling hook should wake Muse for on this face: unhandled results and, on the face
    that receives messages, a current greeting and whatever the character needs now. With moods also a
    check every CHECK_GAP. There only an answer is news; an expiry waits for the check. In quiet
    hours nothing is news and the relay is not even asked."""
    if not active:
        rows=read('results')['results']
        require(isinstance(rows,list),'Invalid results')
        return [str(row['id']) for row in rows if isinstance(row,dict) and 'id' in row]
    moods=has_moods()
    quiet=quiet_status(None) if moods else None
    if quiet and quiet['active']:
        return []
    seen=observe()
    keys,rows=[],seen['results']
    require(isinstance(rows,list),'Invalid results')
    if moods:
        rows=[row for row in rows if isinstance(row,dict) and row.get('answer')]
        if check_due():
            keys.append('check_due')
    if seen['greeting']:
        keys.append(seen['greeting']['requestId'])
    if seen['required']:
        keys.append(seen['required']+'_due')
    return keys+[str(row['id']) for row in rows if isinstance(row,dict) and 'id' in row]


def fresh_events(path, events, missing=()):
    """Events not signalled before. One that stays due is signalled again after REMIND_AFTER seconds, a scene
    after SCENE_REMIND_AFTER, a check after CHECK_GAP. missing names the faces that did not answer: their earlier events stay known."""
    now=int(time.time())
    try:
        old=json.loads(path.read_text())
    except (OSError, ValueError):
        old={}
    old=old if isinstance(old,dict) else {}
    def again(event):
        gap=dict(check_due=CHECK_GAP,scene_due=SCENE_REMIND_AFTER).get(event.split(':')[-1],REMIND_AFTER)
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
        return dict(error='invalid_input', detail=str(exc), next='Fix the JSON, then check it with preview and the options from turn.')
    if isinstance(exc, (URLError, OSError)):
        return dict(error='network', detail=str(getattr(exc, 'reason', exc))[:160],
                    next='Retry the same command later with the same requestId and content.')
    return dict(error='unexpected', detail=type(exc).__name__, next='Do not write this turn; report the error.')


def run(op, fields=None, item=None):
    if op=='catalog':
        current,moods = profile(),has_moods()
        if current['display']['replyDepth']:
            current['reactions']='ask without duration, two gesture names or null in choice order, at least one gesture, independent of replies, requires observe.canReact'
        return dict(current, protocol=PROTOCOL, gestures=list(available_gestures(face_data(), current['activities'])),
                    commonLimits=COMMON_LIMITS, tools=['turn','hook','observe',*(['history'] if moods else []),'act','say','ask','skip','get','results','ack','settings'],
                    preview='preview act|say|ask validates locally, sends nothing')
    if op=='observe':
        return observe()
    if op=='turn':
        return turn()
    if op=='hook':
        return hook()
    if op=='history':
        require(has_moods(),'Unknown operation')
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
        if has_moods():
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
        if args[:1] == ['--target']:
            require(len(args)>=3,'Specify target and operation')
            select(args[1])
            args=args[2:]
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
