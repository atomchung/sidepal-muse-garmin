"""Send the same requests to a face's Python relay and to the shared Worker, and compare every answer.

Usage: python3 -B relay/test.py FACE_ROOT [ROUNDS]

FACE_ROOT is a face whose backend/ comes from pacepal-wink. The requests are random but the same in every run:
good and bad ones, retries, late displays, a clock that jumps, and hours in which only the watch calls. Needs Node
22.14 or later, about half a minute.
"""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'assistant'), str(ROOT/'relay')]
from build import build, read  # noqa: E402
from test import SERVER  # noqa: E402

FETCH = '?surface=face&express=1&sequence=1&branches=1&reactions=1&level='
MESSAGE, QUESTION = ('greet', 'tease', 'celebrate', 'relax', 'leave'), ('好', '等等')


class Relay:
    def __init__(self, command):
        self.process = sp.Popen(command, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL, text=True)
        url, self.agent, self.watch = self.process.stdout.readline().split()
        self.host, _, face = url.removeprefix('http://').partition('/')
        self.base, self.ids, self.prepared = '/'+face if face else '', [], 0

    def clock(self, now, *command):
        print(now, *(command or ['wait']), file=self.process.stdin, flush=True)
        self.until('ok')

    def until(self, word):
        for line in self.process.stdout:  # The Python relay also prints its requests.
            if line.strip() == word:
                return
            assert line.strip() != 'missed', 'No statement of that request has the word'

    def send(self, role, method, path, body):
        """One request. #n in a path is the nth message; ids in the answer become #n again."""
        for n, known in enumerate(self.ids):
            path = path.replace('#{}/'.format(n), known+'/').replace('#{}?'.format(n), known+'?')
        web = HTTPConnection(self.host, timeout=10)
        web.request(method, self.base+'/v1/muse/'+('watch/' if role == 'watch' else '')+path.replace('/?', '?').rstrip('/'),
                    None if body is None else json.dumps(body),
                    {'Authorization': 'Bearer '+getattr(self, role, 'x'*43), 'Content-Type': 'application/json'})
        answer = web.getresponse()
        text, new = answer.read().decode(), None
        web.close()
        data = json.loads(text)
        written = data if method == 'POST' and path == 'interactions/' else {}
        fetched = data.get('interaction') or {}  # A line written ahead gets its id when the watch fetches it.
        for item in (written, fetched):
            if 'id' in item and item['id'] not in self.ids:
                self.ids.append(item['id'])
                self.prepared += item is fetched
        for n, known in enumerate(self.ids):
            text = text.replace(known, '#{}'.format(n))
        return answer.status, json.loads(text)

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=10)


class Script:
    """Random requests that a tool, a watch or a careless client could send."""

    def __init__(self, face, seed):
        self.face, self.r, self.n, self.sent, self.rev = face, random.Random(seed), 0, [], 0
        # One watch in five is from before the newest names.
        since = face.get('since')
        self.level = str(max(since.values()) if seed % 5 else 1) if since else None
        self.ref, self.messages, self.asleep = 'conversationRef='+face['ref'], 0, 0

    def pose(self, partial=False):
        pick = dict(action=self.r.choice([*self.face['actions']]))
        if self.face.get('expressions'):
            pick['expression'] = self.r.choice(self.face['expressions'])
        if partial and len(pick) > 1 and self.r.random() < .3:
            pick.pop(self.r.choice([*pick]))
        if self.r.random() < .03:
            pick['action'] = 'moonwalk'
        return pick

    def message(self):
        r, body = self.r, self.pose()
        if r.random() < .3 and 'expression' in body:
            del body['action']
        if r.random() < .85:
            body.update(self.words(.9))
            if 'choices' in body and r.random() < .3:
                body['answerWindowSec'] = r.choice([60, 600, 600, 0])
            if r.random() < .15:
                body['more'] = r.choice(['還有更多', '字'*90, '字'*91])
        if r.random() < .5:
            body['later'] = self.later()
        if r.random() < .3:
            body['durationSec'] = r.choice([5, 30, 31, 0])
        if r.random() < .5:
            body['ttlSec'] = r.choice([60, 1800, 3600] if r.random() < .95 else [0, 3601])
        if r.random() < .02:
            body['extra'] = 1
        return body

    def words(self, good):
        """A line or a question. good is the share of parts that a relay takes."""
        r, body = self.r, {}
        body['text'] = r.choice(['嗨', '一起玩？', 'Hello there', '字'*self.face['text']] if r.random() < good else [' 空白', '', 'a\nb', 7])
        if r.random() < .6:
            body['choices'] = [*QUESTION] if r.random() < good else r.choice([['好'], ['A', 'a'], ['好', ''], [], '好'])
            if r.random() < .4:
                body['replies'] = r.choice([['嗯', None], ['嗯', '好']] if r.random() < good else [[None, None], ['嗯'], 'x'])
            if r.random() < .4:
                body['reactions'] = r.choice([[r.choice(MESSAGE), None], [None, 'relax']] if r.random() < good else [[None, None], ['dance', None]])
        return body

    def later(self):
        """Lines for the time when the assistant sleeps."""
        r, after, lines = self.r, 900, []
        if r.random() < .06:
            return r.choice([[], {}, None, 'x', [7], [dict(text='嗨')], [dict(after=3600)], [dict(after=True, text='嗨')]])
        for _ in range(r.choice([1, 2, 3, 4]) if r.random() < .98 else 5):
            after += r.choice([1800, 1800, 2400, 5400] if r.random() < .98 else [1799, 30000])
            line = dict(self.pose(True), after=after, **self.words(.98))
            if r.random() < .02:
                line[r.choice(['more', 'ttlSec', 'later'])] = '多的'
            if len(line) > 3 and r.random() < .2:
                line.pop('action', None)
            lines.append(line)
        return lines

    def mood(self):
        r = self.r
        if r.random() < .5:
            body = dict(stages=[dict(self.pose(), duration=r.choice([60, 600, 7200, 0] if r.random() < .1 else [60, 600, 7200]))
                                for _ in range(r.choice([1, 2, 3, 6, 7]))])
            parts = body['stages']
        else:
            body = dict(self.pose(True), duration=r.choice([1800, 14400, 86400, 86401]))
            parts = [body]
        if self.face.get('looks') and r.random() < .7:
            r.choice(parts)['look'] = r.choice([*self.face['looks'], 'disco'])
        if r.random() < .25:
            body['hold'] = [self.pose() for _ in range(r.choice([1, 2, 8, 9]))]
        return body

    def step(self):
        """Seconds to wait first, then role, method, path and body."""
        r = self.r
        wait = r.choices([0, 1, 5, 30, 300, 1200, 4000], [30, 20, 20, 12, 8, 6, 4])[0]
        kind = r.choices(['say', 'mood', 'fetch', 'view', 'pick', 'ack', 'read', 'get', 'greet', 'again', 'wrong'],
                         [16, 7, 14, 20, 9, 8, 18, 4, 5, 5, 2])[0]
        goodnight = not self.asleep and r.random() < .02
        if goodnight:
            self.asleep, kind = r.choice([20, 40, 60]), 'say'
        elif self.asleep:  # Only the watch calls, now and then after a while without its phone.
            self.asleep -= 1
            kind = r.choices(['fetch', 'view', 'pick', 'greet', 'read'], [50, 30, 6, 3, 11])[0]
            wait = r.choice([300, 300, 330, 600]) if kind == 'fetch' and r.random() < .97 else r.choice([5, 9, 3000]) if kind == 'fetch' else r.choice([0, 2, 20])
        any_id = '#{}/'.format(max(0, self.messages-1-int(r.expovariate(1.2))))
        if kind in ('say', 'mood'):
            self.n += 1
            key = 'r{}'.format(self.n) if r.random() < .95 else r.choice(['greet-{}'.format(self.rev), 'bad key', None])
            body = dict(self.message() if kind == 'say' else self.mood(), requestId=key, conversationRef=self.face['ref'])
            if goodnight:
                body.update(text='晚點見', later=self.later())
            request = 'agent', 'POST', 'interactions/' if kind == 'say' else 'interactions/express', body
            self.sent.append(request)
            return (wait, *request)
        if kind == 'again' and self.sent:
            role, method, path, body = r.choice(self.sent[-4:])
            return wait, role, method, path, dict(body, durationSec=9) if r.random() < .3 else body
        if kind == 'view':
            extra = r.choice(['', '&at={}'.format(self.now-r.choice([0, 20, 5000])), '&read=1'])
            return wait, 'watch', 'PUT', 'interactions/'+any_id+'view?surface=face'+extra, dict(
                viewId=r.choice('abc'), state=r.choice(['shown', 'hidden', 'shown', 'hidden', 'half'] if r.random() < .1 else ['shown', 'hidden']))
        if kind == 'pick':
            return wait, 'watch', 'PUT', 'interactions/'+any_id+'choice', dict(choiceIndex=r.choice([0, 1, 1, 2]))
        if kind == 'ack':
            return wait, 'agent', 'PUT', 'interactions/'+any_id+'ack', {}
        if kind == 'get':
            return wait, 'agent', 'GET', 'interactions/'+any_id, None
        if kind == 'greet':
            at = self.now+wait-r.choice([0, 0, 10, 4000, 86300, 87000])
            return wait, 'watch', 'PUT', 'presence/intent', dict(revision=max(0, self.rev-r.choice([0, 0, 0, 1])), value=dict(intent='greet', occurredAt=at))
        if kind == 'read':
            path = r.choice(['results?'+self.ref, 'context?'+self.ref, 'history?'+self.ref, 'express', 'history?after={}&'.format(self.now-900)+self.ref])
            return wait, 'agent', 'GET', 'interactions/'+path, None
        if kind == 'wrong':
            return wait, r.choice(['nobody', 'watch', 'agent']), 'GET', 'interactions/results?'+self.ref, None
        # With since, the Python relay of Wink also rewrites actions for its very first watch face. That stays there.
        level = self.level or r.choice('10')
        # Where the character is: a name of this face, one of another face, or a time that is none.
        look = '&look={}&lookAt={}'.format(r.choice([*(self.face.get('looks') or ['day']), 'disco']),
                                           r.choice([self.now+wait, self.now-400, self.now+9000, 'soon', '']))
        return wait, 'watch', 'GET', 'interactions/'+FETCH+level+(look if r.random() < .7 else ''), None


def same(python, worker):
    """The Worker answers like the Python relay. It may name a refusal differently, never decide differently."""
    (a, x), (b, y) = python, worker
    if a != b:
        return False
    if a >= 400:
        return x.get('allowed') == y.get('allowed')
    x.pop('lastTickle', None)
    return x == y


def pairing(folder):
    """Six digits from the watch, in either order. Worker only: the Python relay offers more ways to pair."""
    relay = Relay(['node', '--no-warnings', str(ROOT/'assistant/worker.mjs'), str(folder)])
    now = 1_800_000_000
    relay.clock(now)

    def poll(code, device):
        return relay.send('watch', 'POST', 'pair/poll', dict(code=code, deviceSecret='v'+(device*32)[:32]))

    def link(code):
        return relay.send('nobody', 'POST', 'link', dict(code=code))

    def works(role, key):
        setattr(relay, role, key)
        return relay.send(role, 'GET', 'interactions/'+(FETCH+'1' if role == 'watch' else 'express'), None)[0] == 200
    try:
        # The watch first. Its credential waits for it after the digits have run out.
        assert poll('111111', 'a') == (200, dict(code='111111', expiresAt=now+600))
        assert poll('111111', 'b')[0] == 409 and poll('222222', 'a')[0] == 409, 'One code, one watch'
        status, data = link('111111')
        assert status == 200 and works('agent', data['agentToken']) and link('111111')[0] == 409
        relay.clock(now+5000)
        key = poll('111111', 'a')[1]['credential']
        assert works('watch', key) and poll('111111', 'a')[1]['credential'] == key
        # The digits are free again, for another watch. This time the assistant comes first.
        token = link('111111')[1]['agentToken']
        assert poll('111111', 'c')[1]['credential'] != key and works('agent', token) and works('watch', key)
        # Nobody comes: the digits and the assistant's credential run out together.
        late = link('333333')[1]['agentToken']
        relay.clock(now+6000)
        assert poll('333333', 'd')[1] == dict(code='333333', expiresAt=now+6600) and not works('agent', late)
        assert link('12345')[0] == 422 and poll('444444', 'z')[0] == 422
        # Every Muse may call from one address. What waits for its watch is no wrong code, and a pairing leaves no trace.
        for n in range(30):
            relay.clock(now+7000+20*n)
            assert link('{:06d}'.format(500000+n))[0] == 200 and 'credential' in poll('{:06d}'.format(500000+n), '{:032x}'.format(n))[1], n
        relay.clock(now+8000)
        assert [link('{:06d}'.format(n))[0] for n in range(62)] == [200]*60+[429]*2, 'Guessing is limited'
        assert [link('000001')[0] for n in range(32)] == [409]*30+[429]*2, 'So are digits in use'
    finally:
        relay.close()
    print('pairing PASS')


def apart(folder, face, other):
    """Two faces on one relay. What belongs to one means nothing on the other."""
    relay = Relay(['node', '--no-warnings', str(ROOT/'assistant/worker.mjs'), str(folder), face])
    now = 1_800_000_000
    relay.clock(now)
    keys = {}

    def on(name, role, method, path, body=None, key='x'*43):
        relay.base = '/'+name
        setattr(relay, role, key)
        return relay.send(role, method, path, body)

    def about(name):
        with urlopen('http://{}/{}/face.json'.format(relay.host, name)) as answer:
            return json.load(answer)
    try:
        with urlopen('http://{}/faces.json'.format(relay.host)) as answer:
            offered = json.load(answer)
        assert {name: row['url'] for name, row in offered.items()} == {n: 'http://{}/{}'.format(relay.host, n) for n in (face, other)}
        # The same digits and even the same device secret on both faces are two pairings.
        for name in (face, other):
            assert on(name, 'watch', 'POST', 'pair/poll', dict(code='555555', deviceSecret='v'+'e'*32))[1]['code'] == '555555'
        for name in (face, other):
            status, data = on(name, 'agent', 'POST', 'link', dict(code='555555'))
            assert status == 200, 'Digits used on one face are still good on the other'
            keys[name] = data['agentToken'], on(name, 'watch', 'POST', 'pair/poll', dict(code='555555', deviceSecret='v'+'e'*32))[1]['credential']
        assert len({key for pair in keys.values() for key in pair}) == 4
        for name in (face, other):
            for owner in (face, other):
                agent, watch = keys[owner]
                want = 200 if name == owner else 401
                assert on(name, 'agent', 'GET', 'interactions/express', key=agent)[0] == want, (name, owner)
                assert on(name, 'watch', 'GET', 'interactions/'+FETCH+'1', key=watch)[0] == want, (name, owner)
        # A message goes to one watch face only, and only its own watch counts as seen there.
        ref = {name: about(name)['ref'] for name in (face, other)}
        sent = dict(requestId='one', conversationRef=ref[face], text='嗨')
        if about(face)['face'].get('expressions'):
            sent['expression'] = about(face)['face']['expressions'][0]
        assert on(face, 'agent', 'POST', 'interactions/', sent, key=keys[face][0])[0] == 201
        assert on(other, 'agent', 'POST', 'interactions/', sent, key=keys[other][0])[0] == 422, 'The ref of another face'
        relay.clock(now+60)
        assert on(other, 'watch', 'GET', 'interactions/'+FETCH+'1', key=keys[other][1])[1]['interaction'] is None
        assert on(face, 'watch', 'GET', 'interactions/'+FETCH+'1', key=keys[face][1])[1]['interaction']['text'] == '嗨'
        relay.clock(now+120)
        on(other, 'watch', 'GET', 'interactions/'+FETCH+'1', key=keys[other][1])
        seen = {name: on(name, 'agent', 'GET', 'interactions/results?conversationRef='+ref[name], key=keys[name][0])[1]['watchSeenAt'] for name in (face, other)}
        assert seen == {face: now+60, other: now+120}, seen
        for path in ('/v1/muse/link', '/nobody/face.json', '/face.json', '/'+face):
            web = HTTPConnection(relay.host, timeout=10)
            web.request('GET', path)
            assert web.getresponse().status == 404, path
            web.close()
    finally:
        relay.close()
    print('two faces on one relay PASS')


def nap(relay, face):
    """What the watch shows while the assistant sleeps, minute by minute. Whatever the assistant says comes first."""
    start = now = 1_800_000_000
    pose = dict(expression=face['expressions'][0]) if face.get('expressions') else {}
    ref = 'conversationRef='+face['ref']

    def fetch(at):
        """The text on the watch after a call at this time, and how long it stays."""
        relay.clock(at)
        item = relay.send('watch', 'GET', 'interactions/'+FETCH+'1', None)[1]['interaction']
        return item and (item['text'], item['expiresAt']-at)

    def calls(first, last, step=300):
        """Every text that a watch calling all the time gets, and when it first does. It shows a line at once."""
        out = []
        for at in range(first, last, step):
            item = fetch(at)
            if item:
                out.append((at-start, *item))
                if item[0][-1] != '？':
                    show(at+1)
        return out

    def show(at, text=None):
        relay.clock(at)
        for state in ('shown', 'hidden'):
            relay.send('watch', 'PUT', 'interactions/#{}/view?surface=face'.format(len(relay.ids)-1), dict(viewId='v', state=state))

    def say(at, text, later=None, **fields):
        relay.clock(at)
        body = dict(pose, requestId='n'+str(at), conversationRef=face['ref'], text=text, ttlSec=3600, **fields)
        status, data = relay.send('agent', 'POST', 'interactions/', dict(body, later=later) if later else body)
        assert status == 201 and 'later' not in data, data

    def read(what):
        return relay.send('agent', 'GET', 'interactions/{}?{}'.format(what, ref), None)[1]

    def choose(n):
        return relay.send('watch', 'PUT', 'interactions/#{}/choice'.format(n), dict(choiceIndex=0))[0]

    def lines(*rows):
        return [dict(after=after, text=text, **(dict(choices=[*QUESTION]) if text[-1] == '？' else {})) for after, text in rows]
    assert fetch(now) is None
    # Whatever is wrong with a line for later, the assistant hears that it is one of those.
    for wrong in (dict(text=''), dict(text='好？', choices=['好']), dict(text='好', durationSec=0), dict(text='好', replies=['好', None])):
        relay.clock(now)
        bad = dict(pose, requestId='bad', conversationRef=face['ref'], text='現在', later=[dict(wrong, after=2700)])
        assert relay.send('agent', 'POST', 'interactions/', bad) == (422, dict(error='invalid_later')), wrong
    # The assistant says one thing and falls asleep. Each line comes at its time and leaves before the next.
    say(now+10, '現在', lines((2700, '甲'), (4500, '乙？'), (9900, '丙')))
    assert fetch(now+300) == ('現在', 3310)
    show(now+301)
    assert calls(now+600, now+4500) == [(3000, '甲', 1510)], 'Not before 45 minutes, and only once'
    assert fetch(now+4800) == ('乙？', 3600), 'A line stays an hour when the next is far away'
    relay.clock(now+4900)
    relay.send('watch', 'PUT', 'interactions/#{}/choice'.format(len(relay.ids)-1), dict(choiceIndex=0))
    assert [row['answer']['label'] for row in read('results')['results']] == ['好'], 'Its answer waits for the assistant'
    assert calls(now+5100, now+20000) == [(10200, '丙', 3600)]
    told = [(row['text'], row.get('prepared'), row.get('answer')) for row in read('history')['messages']]
    assert told == [('現在', None, None), ('甲', '#0', None), ('乙？', '#0', '好'), ('丙', '#0', None)], told
    assert read('context')['lastMessage']['prepared'] == '#0', 'It names the message that brought it'
    # Awake, it says something new. What it wrote before is gone, also the line that is on the watch.
    now += 20000
    say(now, '早安？', lines((2700, '丁'), (4500, '戊？'), (6300, '己')), choices=[*QUESTION])
    assert fetch(now+300) == ('早安？', 3300)
    say(now+1900, '新的')
    assert fetch(now+2100) == ('新的', 3400) and show(now+2101) is None and calls(now+2400, now+12000) == []
    # A question may be answered as long as it is open. Then the assistant, if awake, has a quarter of an hour. By then
    # the first line would have to leave again at once, so it stays away.
    now += 12000
    say(now, '在嗎？', lines((2700, '庚'), (4600, '辛？'), (6500, '壬？'), (8400, '子')), choices=[*QUESTION])
    assert set(calls(now+300, now+3600)) == {(at-start, '在嗎？', now+3600-at) for at in range(now+300, now+3600, 300)}
    assert calls(now+3600, now+4600) == []
    assert fetch(now+4800) == ('辛？', 1700)
    relay.clock(now+6500)
    assert [row['text'] for row in read('results')['results']] == ['乙？', '在嗎？'], 'A line written ahead that nobody answered is no news'
    assert fetch(now+6500) == ('壬？', 1900)
    # An answer moves the next line back by a quarter of an hour, so that a reply can come first.
    relay.clock(now+8300)
    assert choose(len(relay.ids)-1) == 200
    assert fetch(now+8400) is None and fetch(now+9100) is None and fetch(now+9200) == ('子', 3600)
    # The watch was offline when the user answered. It counts for a day, also when the assistant already knows that the
    # question ran out.
    late = len(relay.ids)-4
    for n in (late, len(relay.ids)-2):
        assert relay.send('agent', 'PUT', 'interactions/#{}/ack'.format(n), {})[0] == 200
    assert [row['text'] for row in read('results')['results']] == ['乙？']
    relay.clock(now+3600+86399)
    assert choose(late) == 200 and [(row['text'], row['answer']['label']) for row in read('results')['results']][-1] == ('在嗎？', '好')
    now += 100000
    say(now, '太晚？', choices=[*QUESTION])
    relay.clock(now+3600+86400)
    assert choose(len(relay.ids)-1) == 410
    now += 100000
    # A watch that comes back gets nothing written ahead on its first call: only this call tells the assistant of it.
    now += 20000
    say(now, '走了', lines((2700, '癸'), (4500, '子')))
    assert fetch(now+5000) is None and fetch(now+5300) == ('子', 3600)
    # Its time has passed.
    now += 10000
    say(now, '再見', lines((2700, '丑')))
    show(now+1)
    assert calls(now+2, now+600) == [] and fetch(now+6400) is None and calls(now+6700, now+9000) == []
    # A long press waits a day for its answer.
    now += 10000
    relay.clock(now)
    rev = relay.send('agent', 'GET', 'presence/intent', None)[1]['revision']
    assert relay.send('watch', 'PUT', 'presence/intent', dict(revision=rev, value=dict(intent='greet', occurredAt=now-5000)))[0] == 200
    relay.clock(now+81000)
    context = read('context')
    assert (context['intent']['expiresAt'], context['greetingHandled']) == (now-5000+86400, False)
    # A mood is an answer too, or the assistant would hear of the same press all day.
    mood = dict(action=[*face['actions']][0], **pose, duration=60, requestId='greet-{}'.format(rev+1), conversationRef=face['ref'])
    assert relay.send('agent', 'POST', 'interactions/express', mood)[0] == 201 and read('context')['greetingHandled'] is True
    relay.clock(now+81400)
    assert 'intent' not in read('context')


def between(folder, name, face):
    """What two requests do to each other in the Worker, whose statements are not one transaction as in Python."""
    relay = Relay(['node', '--no-warnings', str(ROOT/'assistant/worker.mjs'), str(folder), name])
    now = 1_800_000_000
    pose = dict(expression=face['expressions'][0]) if face.get('expressions') else {}

    def post(path, **fields):
        return relay.send('agent', 'POST', 'interactions/'+path, dict(pose, conversationRef=face['ref'], **fields))[0]

    def fetch():
        return (relay.send('watch', 'GET', 'interactions/'+FETCH+'1', None)[1]['interaction'] or {}).get('text')
    try:
        relay.clock(now)
        assert fetch() is None and post('', requestId='a', text='現在', ttlSec=60, later=[dict(after=2700, text='稍後')]) == 201
        for at in range(300, 2700, 300):
            relay.clock(now+at)
            fetch()
        # The watch asks at the time of the line. Before it goes out, the assistant has said something new.
        relay.clock(now+2700, 'hold', 'into')
        with ThreadPoolExecutor(1) as pool:
            asked = pool.submit(fetch)
            relay.until('held')
            assert post('', requestId='b', text='新的') == 201
            relay.clock(now+2700, 'go')
            assert asked.result(10) == '新的'
        history = relay.send('agent', 'GET', 'interactions/history?conversationRef='+face['ref'], None)[1]['messages']
        assert [(row['text'], row['open']) for row in history] == [('現在', False), ('新的', True)], history
        # The database fails at one half of a mood or the other. Nothing of it stays, so the same request works later.
        def ends():
            plan = relay.send('agent', 'GET', 'interactions/express', None)[1]['performance']
            return plan and plan['expiresAt']-now
        before = None
        for n, half in enumerate(('replace', 'ignore')):
            mood = dict(requestId='m'+str(n), action=[*face['actions']][0], duration=600+n)
            relay.clock(now+2700, 'fail', half)
            assert post('express', **mood) == 500 and ends() == before
            before = 3300+n
            assert post('express', **mood) == 201 and ends() == before and post('express', **mood) == 200, half
        # The same mood arrives twice at once. The watch gets the one that the receipt tells of.
        mood = dict(requestId='twice', action=[*face['actions']][0], duration=700)
        relay.clock(now+2700, 'hold', 'watches')
        with ThreadPoolExecutor(1) as pool:
            slow = pool.submit(post, 'express', **mood)
            relay.until('held')
            relay.clock(now+2710)
            assert post('express', **mood) == 201 and ends() == 3410
            relay.clock(now+2710, 'go')
            assert slow.result(10) == 200 and ends() == 3410
    finally:
        relay.close()
    print('between two statements PASS')


def main(root, rounds=20, steps=320):
    seen, codes, scenes, prepared = Counter(), Counter(), Counter(), 0
    with tempfile.TemporaryDirectory() as tmp:
        face = read(root)
        folder = build(Path(tmp)/'worker', [face])
        pairing(folder)
        name = face['target'].lower()
        between(folder, name, face)
        build(folder, [dict(face, target='Other', ref='other-main')])
        apart(folder, name, 'other')
        listing = Path(tmp)/'others.json'
        listing.write_text('{}')

        def both():
            return [Relay([sys.executable, '-B', '-c', SERVER, str(Path(root)/'backend'), str(listing)]),
                    Relay(['node', '--no-warnings', str(ROOT/'assistant/worker.mjs'), str(folder), name])]
        for relay in both():
            try:
                nap(relay, face)
            finally:
                relay.close()
        print('nap PASS')
        for seed in range(int(rounds)):
            relays = both()
            script, script_log = Script(face, seed), []
            script.now = 1_800_000_000
            try:
                for _ in range(steps):
                    wait, *request = script.step()
                    script.now += wait
                    for relay in relays:
                        relay.clock(script.now)
                    answers = [relay.send(*request) for relay in relays]
                    script_log.append((wait, *request))
                    assert same(*answers), 'Round {}, step {}: {}\nPython {}\nWorker {}\nBefore: {}'.format(
                        seed, len(script_log), request, *answers, '\n        '.join(map(str, script_log[-7:-1])))
                    assert len(relays[0].ids) == len(relays[1].ids)
                    script.messages = len(relays[0].ids)
                    status, data = answers[0]
                    if request[2] == 'presence/intent' and status == 200:
                        script.rev = data['revision']
                    scenes[(data.get('look') or {}).get('name')] += 'canPerform' in data
                    seen[request[2].split('?')[0].split('/')[-1] or request[1]+' message'] += status < 400
                    codes[status] += 1
                prepared += relays[0].prepared
            finally:
                for relay in relays:
                    relay.close()
    assert set(scenes) == {None, *(face.get('looks') or ())}, 'Scenes told to the assistant: {}'.format(dict(scenes))
    assert prepared > 2*int(rounds), 'Only {} lines written ahead went out'.format(prepared)
    print(face['target'], sum(codes.values()), 'answers are the same', dict(codes), 'lines written ahead:', prepared)
    print('accepted:', dict(seen))


if __name__ == '__main__':
    main(*sys.argv[1:])
