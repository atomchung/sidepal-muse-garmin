"""Send the same requests to a face's Python relay and to the shared Worker, and compare every answer.

Usage: python3 -B relay/test.py FACE_ROOT [ROUNDS]

FACE_ROOT is a face whose backend/ comes from pacepal-wink. The requests are random but the same in every run:
good and bad ones, retries, late displays, and a clock that jumps. Needs Node 22.14 or later, about 20 seconds.
"""
import json
from collections import Counter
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
        self.base, self.ids = '/'+face if face else '', []

    def clock(self, now):
        print(now, 'wait', file=self.process.stdin, flush=True)
        for line in self.process.stdout:  # The Python relay also prints its requests.
            if line.strip() == 'ok':
                return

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
        if method == 'POST' and path == 'interactions/' and 'id' in data and data['id'] not in self.ids:
            self.ids.append(data['id'])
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
        self.ref, self.messages = 'conversationRef='+face['ref'], 0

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
            body['text'] = r.choice(['嗨', '一起玩？', 'Hello there', '字'*self.face['text']] if r.random() < .9 else [' 空白', '', 'a\nb', 7])
            if r.random() < .6:
                body['choices'] = [*QUESTION] if r.random() < .85 else r.choice([['好'], ['A', 'a'], ['好', ''], [], '好'])
                if r.random() < .4:
                    body['replies'] = r.choice([['嗯', None], ['嗯', '好']] if r.random() < .8 else [[None, None], ['嗯'], 'x'])
                if r.random() < .4:
                    body['reactions'] = r.choice([[r.choice(MESSAGE), None], [None, 'relax']] if r.random() < .8 else [[None, None], ['dance', None]])
                if r.random() < .3:
                    body['answerWindowSec'] = r.choice([60, 600, 600, 0])
            if r.random() < .15:
                body['more'] = r.choice(['還有更多', '字'*90, '字'*91])
        if r.random() < .3:
            body['durationSec'] = r.choice([5, 30, 31, 0])
        if r.random() < .5:
            body['ttlSec'] = r.choice([60, 1800, 3600] if r.random() < .95 else [0, 3601])
        if r.random() < .02:
            body['extra'] = 1
        return body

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
        any_id = '#{}/'.format(max(0, self.messages-1-int(r.expovariate(1.2))))
        if kind in ('say', 'mood'):
            self.n += 1
            key = 'r{}'.format(self.n) if r.random() < .95 else r.choice(['greet-{}'.format(self.rev), 'bad key', None])
            body = dict(self.message() if kind == 'say' else self.mood(), requestId=key, conversationRef=self.face['ref'])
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
            at = self.now+wait-r.choice([0, 0, 10, 3500, 4000])
            return wait, 'watch', 'PUT', 'presence/intent', dict(revision=max(0, self.rev-r.choice([0, 0, 0, 1])), value=dict(intent='greet', occurredAt=at))
        if kind == 'read':
            path = r.choice(['results?'+self.ref, 'context?'+self.ref, 'history?'+self.ref, 'express', 'history?after={}&'.format(self.now-900)+self.ref])
            return wait, 'agent', 'GET', 'interactions/'+path, None
        if kind == 'wrong':
            return wait, r.choice(['nobody', 'watch', 'agent']), 'GET', 'interactions/results?'+self.ref, None
        # With since, the Python relay of Wink also rewrites actions for its very first watch face. That stays there.
        level = '1' if self.face.get('since') else r.choice('10')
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
        return relay.send('watch', 'POST', 'pair/poll', dict(code=code, deviceSecret='v'+device*32))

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
        assert [link('{:06d}'.format(n))[0] for n in range(12)].count(429) >= 2, 'Guessing is limited'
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


def main(root, rounds=16, steps=220):
    seen, codes, scenes = Counter(), Counter(), Counter()
    with tempfile.TemporaryDirectory() as tmp:
        face = read(root)
        folder = build(Path(tmp)/'worker', [face])
        pairing(folder)
        name = face['target'].lower()
        build(folder, [dict(face, target='Other', ref='other-main')])
        apart(folder, name, 'other')
        listing = Path(tmp)/'others.json'
        listing.write_text('{}')
        for seed in range(int(rounds)):
            relays = [Relay([sys.executable, '-B', '-c', SERVER, str(Path(root)/'backend'), str(listing)]),
                      Relay(['node', '--no-warnings', str(ROOT/'assistant/worker.mjs'), str(folder), name])]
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
            finally:
                for relay in relays:
                    relay.close()
    assert set(scenes) == {None, *(face.get('looks') or ())}, 'Scenes told to the assistant: {}'.format(dict(scenes))
    print(face['target'], sum(codes.values()), 'answers are the same', dict(codes))
    print('accepted:', dict(seen))


if __name__ == '__main__':
    main(*sys.argv[1:])
