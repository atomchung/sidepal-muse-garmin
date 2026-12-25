"""One Muse tool against the local demo relay of every face: adding, pairing, automatic switching, turn, answers, hook, offline.

Usage: python3 -B assistant/test.py WINK_ROOT JOLLY_ROOT NEW_ROOT
Wink is the face the tool comes with, Jolly is added by address with a credential that is already there, and the
third is a new face that the tool has never heard of: assistant/sample_face.py writes one, or give your own.
"""
from contextlib import suppress
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'python'))
from wrist_pack import assemble  # noqa: E402

SERVER = """
import sys,json
sys.path.insert(0,sys.argv[1])
from pathlib import Path
import serve_demo
serve_demo.OTHERS=Path(sys.argv[2])
from test_enrollment import DemoEnrollmentTest
from demo import WATCH,success
f=DemoEnrollmentTest()
f.setUp()
k=f.store.pair()
key=k['watch']
print(f.base,k['agent'],key,flush=True)
def fetch():
    return success(f.base,key,'GET',WATCH+'?surface=face&branches=1&express=1&level=1')
for line in sys.stdin:
    now,what,*rest=line.split()
    f.now=int(now)
    if what=='greet':
        success(f.base,key,'PUT','/v1/muse/watch/presence/intent',dict(revision=0,value=dict(intent='greet',occurredAt=f.now)))
    elif what=='seen':
        for state in ('shown','hidden'):
            success(f.base,key,'PUT',WATCH+'/'+rest[0]+'/view',dict(viewId='v',state=state))
    elif what=='pick':
        success(f.base,key,'PUT',WATCH+'/'+rest[0]+'/choice',dict(choiceIndex=1))
    elif what=='pair':
        key=success(f.base,'','POST','/v1/muse/watch/pair/poll',dict(deviceSecret='v'+'a'*32,code=rest[0]))['credential']
    if what!='wait':
        fetch()
    print('ok',flush=True)
f.doCleanups()
"""


class Bench:
    def __init__(self, folder, roots):
        self.home, self.clock = folder, int(time.time())
        self.relays, self.url, self.key, self.said = {}, {}, {}, []
        listing = folder/'others.json'
        for root in roots:
            listing.write_text('{}')
            worker = (Path(root)/'worker.mjs').exists()  # The folder of a Worker, or a face with its Python relay.
            relay = sp.Popen(['node', '--no-warnings', str(Path(__file__).with_name('worker.mjs')), str(root)] if worker else
                             [sys.executable, '-B', '-c', SERVER, str(Path(root)/'backend'), str(listing)],
                             stdin=sp.PIPE, stdout=sp.PIPE, text=True)
            url, key, _ = relay.stdout.readline().split()
            with urlopen(url+'/face.json') as answer:
                about = json.load(answer)
            face = about['face']
            name = face['target'].lower()
            self.relays[name], self.url[name], self.key[name] = relay, url, key
            self.new = dict(face, name=name, label=face.get('label', face['target']))
        assert list(self.relays)[:2] == ['wink', 'jolly'] and len(self.relays) == 3, 'Give Wink, Jolly and one other face'
        # On a shared relay the one face in the list leads to all others there.
        self.beside = {}
        if self.url[self.new['name']].count('/') > 2:
            with urlopen(self.url[self.new['name']].rpartition('/')[0]+'/faces.json') as answer:
                self.beside = {n: row['label'] for n, row in json.load(answer).items() if n not in self.relays}
        listing.write_text(json.dumps({self.new['name']: dict(label=self.new['label'], url=self.url[self.new['name']])}))
        self.file = folder/'WristTools.py'

    def tool(self, command, data=None, fail=False, text=None):
        done = sp.run([sys.executable, '-B', str(self.file), *command.split()], input=text if text else json.dumps(data), capture_output=True,
                      text=True, env=dict(os.environ, HOME=str(self.home), NO_PROXY='127.0.0.1'))
        assert bool(done.returncode) == fail, (command, done.stdout[-300:], done.stderr[-600:])
        out = done.stderr if fail else done.stdout
        return json.loads(out) if out.strip() else None

    def watch(self, name, what='fetch', *rest):
        """The watch face acts, and like a real one it fetches every time."""
        self.clock = max(self.clock+1, int(time.time()))
        print(self.clock, what, *rest, file=self.relays[name].stdin, flush=True)
        for line in self.relays[name].stdout:  # The relay also prints its requests.
            if line.strip() == 'ok':
                return
        raise AssertionError((name, what))

    def wake(self):
        news = self.tool('hook')
        assert self.tool('hook') is None, 'The hook repeats itself'
        return news['wake'] if news else []

    def send(self, op, fields):
        assert self.tool('preview '+op, fields)['sent'] is False
        return self.tool(op, fields)['id']

    def mood(self, name, turn):
        offered = turn['options']['mood']
        action = offered.get('own', offered)['json']['action'].split(': ')[1].split(', ')[0].strip('<>')
        plan = dict(requestId='mood-{}-{}'.format(name, self.clock), action=action, duration=19800)
        if self.tool('catalog')['independentExpression']:
            plan['expression'] = 'sleepy'
        self.send('act', plan)

    def put_on(self, name):
        """The user picks another face on the watch. Nobody tells Muse. The face gets what it needs."""
        self.watch(name)
        events = self.wake()
        assert self.tool('faces')['active'] == name, events
        turn = self.tool('turn')
        if turn['why'] == 'mood_due':
            assert name+':'+turn['why'] in events, events
            self.mood(name, turn)
            turn = self.tool('turn')
        if turn['why'] in ('message_due', 'reply_due', 'news_due'):
            self.said.append('嗨 {} {}'.format(name, len(self.said)))
            self.watch(name, 'seen', self.send('say', dict(requestId='hello-'+name+str(self.clock), text=self.said[-1])))
            turn = self.tool('turn')
        assert turn['next'] == 'ready' and turn['active'] == name, (turn['next'], turn['why'])
        return events, turn


def main(roots):
    with tempfile.TemporaryDirectory() as tmp:
        bench = Bench(Path(tmp), roots)
        try:
            check(bench)
        finally:
            for relay in bench.relays.values():
                with suppress(OSError):
                    relay.stdin.close()
                relay.wait(timeout=10)


def check(b):
    new, label = b.new['name'], b.new['label']
    with urlopen(b.url['wink']+'/face.json') as answer:
        # Relays that are down on purpose need no pause between two tries, and nobody else is up to be waited for.
        b.file.write_text(assemble(dict(json.load(answer), url=b.url['wink'])).replace('RETRY_AFTER = 1 ', 'RETRY_AFTER = 0 ')
                          .replace('HANDS_OFF = 120 ', 'HANDS_OFF = 0 '))
    # Nothing is paired: the tool says how, and the hook stays silent.
    unpaired = b.tool('turn', fail=True)
    assert unpaired['error'] == 'not_paired' and 'pair <face>' in unpaired['next'] and b.tool('hook') is None
    assert b.tool('preview say', dict(requestId='offline', text='嗨'))['sent'] is False
    # Any chat can note what happened, even before a face is paired.
    assert b.tool('note', dict(text=' 剛跑完\n五公里 ')) == dict(noted='剛跑完 五公里')
    for wrong in (dict(text=' '), dict(text='長'*81), dict(text='好', at=1), dict(text=3), []):
        assert b.tool('note', wrong, fail=True)['error'] == 'invalid_input', wrong
    # The credentials of the two faces from before this tool. The second one only needs its address.
    for name, folder in (('wink', 'pacepal-wink'), ('jolly', 'muse-wrist')):
        key = b.home/'.config'/folder/'agent'
        key.parent.mkdir(parents=True)
        key.write_text(b.key[name])
    settings = dict(quiet='03:00-04:00', timezone=quiet_far_from_now())
    assert b.tool('settings set', settings) == settings
    assert b.tool('add '+b.url['jolly'])['paired'] is True
    assert b.tool('settings') == settings
    listed = b.tool('faces')
    assert {n: f['paired'] for n, f in listed['faces'].items()} == dict(wink=True, jolly=True) and listed['available'] == {new: label, **b.beside}
    assert b.tool('add https://wrist.invalid', fail=True)['error'] == 'network'
    print('existing pairings PASS')

    events, _ = b.put_on('wink')
    assert not any(':on-' in e for e in events), 'The first face is no change'
    b.put_on('jolly')
    assert json.loads((b.home/'.config/muse-wrist/settings.json').read_text()) == settings, 'Quiet hours are shared'
    print('automatic switching PASS')

    # A face the tool has never heard of: one command with the digits, then the watch does the rest.
    b.tool('pair '+new, text='482913\n')
    assert b.tool('turn')['active'] == new, 'The face that shows the digits is on the wrist'
    b.watch(new, 'pair', '482913')
    events, turn = b.put_on(new)
    assert any(e.startswith(new+':on-') for e in events), events
    assert turn['faceChanged']['to'] == label and label in turn['steps'][0], turn['steps']
    assert set(turn['watch']['shows']['actions']) <= set(b.new['actions']) and turn['watch']['shows']['actions']
    assert ('expression' in turn['options']['say']['json']) == bool(b.new.get('expressions'))
    told = json.dumps(turn['history'], ensure_ascii=False)
    assert len(b.said) == 3 and all(line in told for line in b.said), ('One history across faces', b.said, told)
    assert b.tool('faces')['available'] == b.beside and b.tool('pair unknown', fail=True)['error'] == 'invalid_input'
    print('new face PASS')

    # What was noted in another chat reaches the next turn on whichever face is worn. Older days do not.
    noon = datetime.now(timezone(offset(settings['timezone']))).replace(hour=12, minute=0, second=0, microsecond=0)
    file = b.home/'.config/wrist-assistant/facts.jsonl'
    assert any(line.endswith(' 剛跑完 五公里') for line in turn['today']), turn['today']
    rows = [(noon-timedelta(days=1), '昨天中午練完'), (noon-timedelta(hours=14), '昨晚說要早睡'), (noon-timedelta(hours=11), '今天凌晨醒來')]
    file.write_text(''.join(json.dumps(dict(at=int(at.timestamp()), text=text))+'\n' for at, text in rows))
    assert b.tool('turn')['today'] == ['yesterday 22:00 昨晚說要早睡', '01:00 今天凌晨醒來'], b.tool('turn')['today']
    for i in range(15):
        b.tool('note', dict(text='第{}件'.format(i)))
    told = b.tool('turn')['today']
    assert len(told) == 12 and told[-1].endswith('第14件') and told[0].endswith('第3件'), told
    print('facts from other chats PASS')

    names = list(b.relays)
    for a, z in zip(names, names[1:]+names[:1]):
        b.put_on(a)
        question = dict(requestId='q-'+a, text='一起玩？', choices=['好', '等等'])
        b.tool('preview ask', question)
        # The user changes the face between turn and send: the question must not land on the wrong one, not even
        # when the hook has seen the change first or the question is sent again.
        b.watch(z)
        b.wake()
        for _ in range(2):
            assert b.tool('ask', question, True)['detail'] == 'Read this watch face first' and b.tool('faces')['active'] == z
        b.put_on(a)
        cid = b.send('ask', question)
        b.put_on(z)
        b.watch(a, 'pick', cid)  # An answer given just before the change arrives late.
        b.watch(z)
        assert a+':'+cid in b.wake()
        seen = b.tool('turn')
        assert seen['active'] == z and seen['inbox'][a][0]['answer']['label'] == '等等' and seen['why'] == 'results_pending', seen['why']
        assert 'ack' in b.tool('skip', dict(reason='later'), True)['next']
        b.tool('ack '+cid)
        assert not b.tool('observe')['inbox']
        print(a, '->', z, 'PASS')

    for name in names:
        b.put_on(name)
        b.watch(name, 'greet')
        assert any(e.startswith(name+':greet-') for e in b.wake())
    print('greeting PASS')

    # Told by hand, the tool waits for the watch to follow before it trusts the visits again.
    b.put_on('wink')
    assert b.tool('use jolly')['active'] == 'jolly'
    b.watch('wink')
    assert b.tool('observe')['active'] == 'jolly'
    assert b.tool('use nobody', fail=True)['error'] == 'invalid_input'
    b.watch('jolly')
    assert b.tool('observe')['active'] == 'jolly'
    b.watch('wink')
    assert b.tool('observe')['active'] == 'wink', 'Once the named face has called, the visits decide again'
    b.tool('use jolly')
    state = b.home/'.config/wrist-assistant/active.json'
    state.write_text(json.dumps(dict(json.loads(state.read_text()), hold=0)))
    b.watch('wink')
    assert b.tool('observe')['active'] == 'wink', 'A face that never calls is let go'
    print('by hand PASS')

    # The pairing of a face that is not worn expires: the worn face goes on. Only with none left does turn refuse.
    b.put_on('wink')
    keys = {name: b.home/'.config'/folder/'agent' for name, folder in (('wink', 'pacepal-wink'), ('jolly', 'muse-wrist'), (new, 'wrist-'+new))}
    good = {name: key.read_text() for name, key in keys.items()}
    keys['jolly'].write_text('x'*43)
    seen = b.tool('turn')
    assert (seen['active'], seen['next'], seen['expired'], seen['unavailable']) == ('wink', 'ready', ['jolly'], []), seen
    b.watch('wink', 'seen', b.send('say', dict(requestId='alone', text='還在')))
    added = b.tool('add '+b.url['jolly'])
    assert added['paired'] is False and 'pair jolly' in added['next']
    for key in keys.values():
        key.write_text('x'*43)
    assert b.tool('turn', fail=True)['error'] == 'unauthorized'
    assert b.tool('hook')['wake'] == sorted(name+':pairing_expired' for name in keys) and b.tool('hook') is None
    for name, key in keys.items():
        key.write_text(good[name])
    assert b.tool('turn')['expired'] == []
    print('expired pairing PASS')

    # An expired pairing is reported once, and again only after it has worked in between.
    def news():
        return [e for e in (b.tool('hook') or dict(wake=[]))['wake'] if 'pairing_expired' in e or 'unreachable' in e]
    news()
    for _ in range(2):
        for key in keys.values():
            key.write_text('x'*43)
        assert news() == sorted(name+':pairing_expired' for name in keys) and b.tool('hook') is None
        for name, key in keys.items():
            key.write_text(good[name])
        assert news() == []
    # One expired face beside one that works: both are handled in the same wake.
    b.put_on('wink')
    (b.home/'.config/pacepal-wink/looked').write_text('0')
    keys['jolly'].write_text('x'*43)
    mixed = b.tool('hook')
    assert {'jolly:pairing_expired', 'wink:check_due'} <= set(mixed['wake'])
    assert 'new pairing code' in mixed['next'] and mixed['next'].endswith('Run turn and follow its steps.')
    keys['jolly'].write_text(good['jolly'])
    b.tool('turn')  # Muse looked, so the check is no longer due.
    assert news() == []
    print('expired pairing alert PASS')

    # A watch that has not fetched for a while wakes nobody. Its next visit does.
    state = b.home/'.config/wrist-assistant/active.json'
    b.put_on('wink')
    looked = b.home/'.config/pacepal-wink/looked'
    looked.write_text('0')
    assert 'wink:check_due' in b.wake()
    source = b.file.read_text()
    b.file.write_text(source.replace('AWAY = 2700 ', 'AWAY = -60 '))
    looked.write_text('0')
    assert b.tool('hook') is None
    b.file.write_text(source)
    assert 'wink:check_due' in b.wake()
    print('watch away PASS')

    # Muse says something, adds lines for later and falls asleep. The watch goes on alone. Once on each kind of relay.
    for name in ('jolly', 'wink'):
        _, turn = b.put_on(name)
        b.mood(name, turn)  # A new one, so that only words are due below.
        line = dict(turn['options']['say']['json']['later'][0], after=2700, text='天色變了')
        if 'expression' in line:
            line['expression'] = turn['watch']['shows']['expressions'][0]
        night = b.send('say', dict(requestId='night-'+name, text='先這樣', later=[line, dict(line, after=9000, text='太晚了')]))
        b.watch(name, 'seen', night)
        assert b.tool('hook') is None, 'Muse has just spoken'
        for _ in range(10):
            b.clock += 300
            b.watch(name)
        # Awake again, it hears that it has not spoken itself, and what the watch showed meanwhile. When someone else
        # looks first, such as the schedule that woke the computer, the hook gives them two minutes.
        b.file.write_text(source.replace('HANDS_OFF = 0 ', 'HANDS_OFF = 120 '))
        turn = b.tool('turn')
        assert b.tool('hook') is None
        keys[name].with_name('looked').write_text(str(int(time.time())-121))
        assert name+':message_due' in b.wake()
        b.file.write_text(source)
        assert turn['why'] == 'message_due' and turn['watch']['lastMessage']['prepared'] == night, turn['watch']
        assert any(step.startswith('While you slept') for step in turn['steps']), turn['steps']
        assert any('天色變了 (prepared) ' in line for day in turn['history']['days'].values() for line in day), turn['history']
        assert b.tool('skip', dict(reason='剛說過'), True)['error'] == 'message_due'
        # Two agents write from this turn. Once the first one has spoken, the second one has to look again.
        first, second = (dict(requestId=who+name, text=text, turn=turn['options']['say']['json']['turn'])
                         for who, text in (('awake-', '我醒了'), ('late-', '我也醒了')))
        b.watch(name, 'seen', b.send('say', first))
        assert b.tool('say', second, True)['error'] == 'turn_changed'
        turn = b.tool('turn')
        assert turn['next'] == 'ready'
        b.watch(name, 'seen', b.send('say', dict(second, turn=turn['options']['say']['json']['turn'])))
        # What it said replaced the lines from before. Something noted in a chat is worth another message, also while the
        # chat goes on.
        file.write_text(''.join(json.dumps(dict(at=b.clock+at, text=text))+'\n' for at, text in ((100, '剛跑完五公里'), (200, '腳不痠'))))
        b.clock += 221
        b.watch(name)
        assert b.tool('turn')['why'] == 'news_due'
        b.watch(name, 'seen', b.send('say', dict(requestId='news-'+name, text='五公里？')))
        assert b.tool('turn')['next'] == 'ready'
        for _ in range(20):
            b.clock += 300
            b.watch(name)
        assert '太晚了' not in json.dumps(b.tool('history'), ensure_ascii=False)
    print('asleep and awake PASS')

    # Quiet hours: nobody is asked and nobody is woken.
    b.watch('jolly')
    b.tool('settings set', dict(quiet='00:00-23:59', timezone=settings['timezone']))
    assert b.tool('hook') is None and b.tool('faces')['active'] == 'wink'
    b.tool('settings set', settings)
    # The relay of the worn face goes down: no write, no switch to a face that was seen earlier.
    b.put_on('wink')
    b.relays['wink'].stdin.close()
    b.relays['wink'].wait(timeout=10)
    down = b.tool('observe')
    # Other relays answer, so this is no outage. With every relay down the user hears about it once, after a while.
    b.tool('hook')
    assert 'down' not in json.loads(state.read_text()) or json.loads(state.read_text())['down'] is None
    assert down['unavailable'] == ['wink'] and down['active'] == 'wink' and down['next'] == 'wait', down
    assert down['why'] == 'face_unavailable' and down['problems']['wink']['error'] == 'network', down
    b.watch('jolly')
    seen = b.tool('turn')
    assert seen['active'] == 'jolly' and seen['next'] != 'wait', 'The user changed to a face whose relay works'
    for relay in b.relays.values():
        relay.stdin.close()
        relay.wait(timeout=10)
    assert news() == [] and json.loads(state.read_text())['down']
    state.write_text(json.dumps(dict(json.loads(state.read_text()), down=1)))
    assert news() == ['relay:unreachable'] and b.tool('hook') is None
    print('quiet and offline PASS')


def offset(name):
    return timedelta(hours=int(name[0]+name[1:3]))


def quiet_far_from_now():
    """An offset at which 03:00 is about twelve hours away, so the test runs at any time of day."""
    hour = (15-time.gmtime().tm_hour+12) % 24-12
    return '{}{:02d}:00'.format('+' if hour >= 0 else '-', abs(hour))


if __name__ == '__main__':
    main(sys.argv[1:])
