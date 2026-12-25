"""One Muse, every face its user wears. wrist_pack.py puts this file after the core and the toolkit.

A face is an entry of plain data: the address of its relay, its ref, and what it can show. HOME_ENTRY, written by
the packer, is the face this tool came with. The others are fetched from their relays when the user adds or pairs
them, so a new face needs no new tool.
"""
from http.client import HTTPException
import contextlib
import io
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
FACT_LENGTH = 80   # Every turn carries the facts, so each is one short line.
FACTS_SHOWN = 12
FACTS_KEPT = 200
JOKES_KEPT = 3
ARC_LASTS = 172800  # Seconds for one story between Muse and the user.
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
    bond, now = shared_bond(), int(time.time())
    if 'joke' in change:
        joke = change['joke'].strip()
        bond['jokes'] = [*(j for j in bond['jokes'] if j != joke), joke][-JOKES_KEPT:]
    if 'arc' in change:
        old, arc = bond['arc'], change['arc']
        bond['arc'] = arc and dict(arc, since=old['since'] if old and old['topic'] == arc['topic'] else now, last=[face, item])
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
            kit.client.noted = lambda: [row['at'] for row in facts()]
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
        steps = [text for ending, text in SPOKEN_ALOUD
                 if any(event.endswith(ending) for event in fresh)]
        if any(not event.endswith(tuple(ending for ending, _ in SPOKEN_ALOUD)) for event in fresh):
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
