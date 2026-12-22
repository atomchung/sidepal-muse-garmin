
import hashlib
import sys, json, os, fcntl, tempfile
from pathlib import Path

# build.py defines FACES above: each face's name and client.
ROOT = Path.home()/'.config'/'wrist-assistant'

HINTS = {'Select a face with use or --target': 'Run faces, then use <face> for the one the user wears.',
         'Inactive face': 'Writes go to the active face only. Run turn and send without --target.',
         'Specify --target from inbox': 'Use the face named in inbox: --target <face> get or ack <id>.',
         'Handle the results in inbox first': 'Run --target <face> ack <id> for each result, then run turn again.',
         'Existing credential preserved': 'This face is already paired here. When the user paired the watch again, run pair <face> replace.',
         'Preview the same command on the current face first': 'Run preview with the same JSON, then send it.'}

def any_kit():
    """For what does not depend on the face."""
    return toolkit(next(iter(FACES.values()))())

def check(ok, message):
    if not ok:
        raise ValueError(message)

def collect(kits, active, op='observe'):
    """Run observe or turn on the active face and add the other paired faces' pending results."""
    inbox, offline = {}, []
    try:
        current = kits[active].run(op)
    except (OSError, ValueError, KeyError, TypeError):
        current = dict(target=active, next='wait', results=[])
        offline.append(active)
    for name, kit in kits.items():
        if not kit.client.KEY.is_file() and name != active:
            continue
        try:
            rows = current['results'] if name == active else kit.run('results')['results']
            check(isinstance(rows,list),'Invalid results')
            if rows:
                inbox[name] = rows
                if op=='turn' and name!=active:
                    kit.log_results(rows)
        except (OSError, ValueError, KeyError, TypeError):
            offline.append(name)
    current.update(active=active, inbox=inbox, unavailable=offline)
    if op=='turn':  # One journal view across faces, the latest eight entries.
        merged=[row for kit in kits.values() for row in kit.recent(0)]
        current['recent']=sorted(merged,key=lambda row:row.get('at',0))[-8:]
    if inbox:
        current.update(next='process_results', why='results_pending')
        if op=='turn':
            current['steps']=["inbox lists results by face. Each is the user's choice (answer.label) or an expiry; an expiry or no answer is not a choice.",
                              'Handle each once, then run --target <face> ack <id> for it.',
                              'Run turn again before writing to the watch.']
    elif offline and (active in offline or current['next'] not in ('perform','speak')):
        # What a reachable face needs now does not wait for another face.
        current.update(next='wait', why='face_unavailable')
        if op=='turn':
            current['steps']=['A paired face did not answer: '+', '.join(offline)+'. Do not write this turn.']
    return current

def hook_events(kits, active):
    """Every paired face's events as face:key, see hook_events in the toolkit, and the faces that did not answer."""
    events, missing = [], []
    for name, kit in kits.items():
        if not kit.client.KEY.is_file():
            continue
        try:
            events += [name+':'+key for key in kit.hook_events(name == active)]
        except (OSError, ValueError, KeyError, TypeError):
            missing.append(name)  # The scheduled turn reports unavailable faces.
    return sorted(events), missing

def fingerprint(name, op, fields):
    payload=json.dumps([name,op,fields],sort_keys=True,allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()

def route(args):
    prepared=ROOT/'prepared' 
    kits = {k:toolkit(v()) for k,v in FACES.items()}
    state=ROOT/'active'
    active=state.read_text().strip() if state.exists() else None
    check(active is None or active in kits,'Unknown active face')
    target=None
    if args[:1]==['--target'] and len(args)>=3:
        target,args=args[1],args[2:]
        check(target in kits,'Unknown face')
    check(args,'Expected turn, hook, faces, use, pair, catalog, preview, observe, skip, settings or interaction')
    op,*rest=args
    if op=='faces' and not rest:
        return dict(active=active,credentials={n:k.client.KEY.is_file() for n,k in kits.items()})
    if op=='hook' and not target and not rest:
        # For a polling hook: one line per new event, nothing otherwise, so the hook wakes Muse only for news.
        fresh=any_kit().fresh_events(ROOT/'hook-signalled.json',*hook_events(kits,active))
        return dict(wake=fresh,next='Run turn and follow its steps.') if fresh else None
    if op=='settings' and not target and rest in ([],['set']):
        if not rest:
            return next((s for s in (k.run('settings') for k in kits.values()) if s),{})
        fields=json.load(sys.stdin)
        for kit in kits.values():
            kit.run('settings',fields)
        return fields
    if op in ('use','pair'):
        check(not target and rest and rest[0] in kits and (len(rest)==1 or (op=='pair' and rest[1:]==['replace'])),
              'Specify one face')
        name=rest[0]
        if op=='pair':
            # A new pairing on the watch needs a new credential; the old one stays until the code works.
            check(rest[1:]==['replace'] or not kits[name].client.KEY.exists(),'Existing credential preserved')
            kits[name].pair()
            # The preview and this face's signalled events belong to the watch that was paired before.
            if name==active:
                prepared.unlink(missing_ok=True)
            others=[n for n in kits if n!=name]
            kits[name].fresh_events(ROOT/'hook-signalled.json',[],others)
            return None
        check(kits[name].client.KEY.is_file(),'Pair this face first')
        if name!=active:
            prepared.unlink(missing_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',dir=ROOT,delete=False) as f:
            f.write(name)
        os.replace(f.name,state)
        return dict(active=name)
    name=target or active
    check(name in kits,'Select a face with use or --target')
    kit=kits[name]
    if op=='preview' and len(rest)==1:
        fields=json.load(sys.stdin)
        _,body=kit.build(rest[0],fields)
        if not target:
            prepared.write_text(fingerprint(name,rest[0],fields))
        return dict(target=kit.run('catalog')['target'],sent=False,preview=body)
    if op in ('get','ack') and len(rest)==1:
        check(target,'Specify --target from inbox')
        return kit.run(op,item=rest[0])
    check(not rest,'Unexpected arguments')
    if op in ('catalog','results'):
        return kit.run(op)
    check(name==active,'Inactive face')
    if op in ('observe','turn'):
        return collect(kits,active,op)
    if op=='skip':
        check(not collect(kits,active).get('inbox'),'Handle the results in inbox first')
        return kit.run('skip',json.load(sys.stdin))
    check(op in WRITE,'Unknown operation')
    fields=json.load(sys.stdin)
    kit.build(op,fields)
    if not target:
        check(prepared.is_file() and prepared.read_text()==fingerprint(name,op,fields),
              'Preview the same command on the current face first')
    seen=collect(kits,active)
    check(seen['next'] in ('ready','perform','speak'),'Run turn again before sending ('+str(seen.get('why'))+')')
    result=kit.run(op,fields)
    prepared.unlink(missing_ok=True)
    return result

if __name__=='__main__':
    os.umask(0o077)
    try:
        ROOT.mkdir(parents=True,exist_ok=True)
        with (ROOT/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            result=route(sys.argv[1:])
            if result is not None:
                print(json.dumps(result,ensure_ascii=False))
    except Exception as e:
        info=any_kit().explain(e)
        message=str(e)
        if isinstance(e,ValueError) and (message in HINTS or message.startswith('Run turn again')):
            info['next']=HINTS.get(message,'Run turn and follow its steps.')
        sys.exit(json.dumps(info,ensure_ascii=False))
