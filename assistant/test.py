"""Round-trip test for the routed WristTools.py against each face's local demo relay: switching, turn, inbox, ack, skip, settings, hook, offline and the pairing guard.

Usage: python3 -B assistant/test.py BUILT_TOOL FACE_ROOT [FACE_ROOT ...]
Name the faces in the order the tool was built with. At least two.
"""
import subprocess as sp, sys,json,os,tempfile,re
from pathlib import Path
from build import client_source, describe
server="""
import sys,json
sys.path.insert(0,sys.argv[1])
from test_enrollment import DemoEnrollmentTest
from demo import WATCH,success
f=DemoEnrollmentTest()
f.setUp()
k=f.store.pair()
print(f.base,k['agent'],flush=True)
for line in sys.stdin:
    cid=line.strip()
    f.now+=1
    success(f.base,k['watch'],'GET',WATCH+'?surface=face&branches=1&express=1')
    if cid=='greet':
        success(f.base,k['watch'],'PUT','/v1/muse/watch/presence/intent',dict(revision=0,value=dict(intent='greet',occurredAt=int(f.now))))
    elif cid.startswith('seen '):
        for state in ('shown','hidden'):
            success(f.base,k['watch'],'PUT',WATCH+'/'+cid[5:]+'/view',dict(viewId='v',state=state))
    elif cid:
        success(f.base,k['watch'],'PUT',WATCH+'/'+cid+'/choice',dict(choiceIndex=1))
    print('ok',flush=True)
f.doCleanups()
"""
with tempfile.TemporaryDirectory() as d:
    src=Path(sys.argv[1]).read_text()
    servers={}
    folders,moods={},{}
    for path in sys.argv[2:]:
        face,folder=describe(client_source(Path(path)/'backend/wink_muse.py'))
        name=face['target'].lower()
        folders[name],moods[name]=folder,face['moods']
        p=servers[name]=sp.Popen([sys.executable,'-B','-c',server,path+'/backend'],stdin=sp.PIPE,stdout=sp.PIPE,text=True)
        base,key=p.stdout.readline().split()
        dest=Path(d)/folder/'agent'
        dest.parent.mkdir(parents=True)
        dest.write_text(key)
        src=re.sub('def '+name+'_client\\(\\):.*?\n    BASE = [^\n]+',lambda m:m[0].split('    BASE = ')[0]+'    BASE = '+repr(base+'/v1/muse'),src,flags=re.S)
    names=list(servers)
    assert len(names)>1 and src.count('BASE = \'http://127.')==len(names)
    file=Path(d)/'tools.py'
    file.write_text(src)
    def run(cmd,data=None,fail=False):
        r=sp.run([sys.executable,str(file),*cmd.split()],input=json.dumps(data),capture_output=True,text=True,env=dict(os.environ,HOME=d,NO_PROXY='127.0.0.1'))
        assert bool(r.returncode)==fail,(cmd,r.stderr[-400:])
        return json.loads(r.stderr if fail else r.stdout)
    def hook():
        r=sp.run([sys.executable,str(file),'hook'],capture_output=True,text=True,env=dict(os.environ,HOME=d,NO_PROXY='127.0.0.1'))
        assert r.returncode==0,r.stderr[-400:]
        return r.stdout.strip()
    def watch(n,cid=''):
        p=servers[n]
        print(cid,file=p.stdin,flush=True)
        assert any(line.strip()=='ok' for line in p.stdout)
    def speak(n,rid,why):
        # A face with moods never stays silent after a line was seen or answered.
        t=run('turn')
        assert (t['next'],t['why'])==('speak',why) and run('skip',dict(reason='no'),True)['error']==why,t['why']
        line=dict(requestId=rid,text='嗨')
        run('preview say',line)
        watch(n,'seen '+run('say',line)['id'])
    # Each face first needs its mood or scene. Until then silence and messages are refused.
    for name in names:
        run('use '+name)
        due='mood_due' if moods[name] else 'scene_due'
        # A face with moods also asks for its first regular look.
        out=hook()
        assert json.loads(out)['wake']==[name+':'+key for key in (['check_due'] if moods[name] else [])+[due]] and hook()=='',out
        t=run('turn')
        assert (t['next'],t['why'])==('perform',due) and 'ask' not in t['options'],t
        assert run('skip',dict(reason='no'),True)['error']==due
        run('preview say',dict(requestId='early',text='嗨'))
        assert run('say',dict(requestId='early',text='嗨'),True)['error']==due
        plan=dict(requestId='first',action=t['options']['mood' if moods[name] else 'scene']['json']['action'].split(': ')[1].split(', ')[0].strip('<>'))
        if moods[name]:
            plan['duration']=14400
            if run('catalog')['independentExpression']:
                plan['expression']='sleepy'
        run('preview act',plan)
        cid=run('act',plan)['id']
        watch(name,'' if moods[name] else 'seen '+cid)
        if moods[name]:
            speak(name,'hello','message_due')
        assert run('turn')['next']=='ready'
        print(name,due,'PASS')
    for a,b in zip(names,names[1:]+names[:1]):
        run('use '+a)
        watch(a)
        t=run('turn')
        assert t['next']=='ready' and t['active']==a and 'ask' in t['options'],t['next']
        q=dict(requestId='q',text='一起玩？',choices=['好','等等'],replies=['走吧',None])
        assert run('observe')['canBranch']
        assert not run('preview ask',q)['sent']
        assert run('faces')['active']==a and run('catalog')['target'].lower()==a
        run('ask',dict(q,text='改了'),True)
        run('use '+b)
        run('ask',q,True)
        run('use '+a)
        run('ask',q,True)
        run('preview ask',q)
        cid=run('ask',q)['id']
        run('use '+b)
        assert 'without --target' in run('--target '+a+' ask',q,True)['next']
        assert hook()==''
        watch(a,cid)
        out=hook()
        assert json.loads(out)['wake']==[a+':'+cid] and hook()=='',out
        ob=run('observe')
        assert ob['next']=='process_results' and ob['inbox'][a][0]['answer']['label']=='等等'
        assert 'ack' in run('skip',dict(reason='later'),True)['next']
        t=run('turn')
        assert t['why']=='results_pending' and '--target' in ' '.join(t['steps'])
        asks=[e for e in t['recent'] if e['op']=='ask' and e.get('requestId')=='q']
        assert asks and asks[-1]['target'].lower()==a and t['recent'][-1]['op']=='result',t['recent'][-2:]
        assert run('--target '+b+' ask',q,True)['next']=='Run turn and follow its steps.'
        run('--target '+a+' ack '+cid)
        assert run('observe')['active']==b
        run('use '+a)
        if moods[a]:
            speak(a,'reply','reply_due')
        assert run('observe')['next']=='ready'
        assert run('skip',dict(reason='test'))['recorded']
        print(a,'->',b,'PASS')
    for face in names:
        run('use '+face)
        watch(face,'greet')
        out=hook()
        assert any(key.startswith(face+':greet-') for key in json.loads(out)['wake']) and hook()=='',out
    print('hook PASS')
    for face in names:
        assert run('--target '+face+' preview act',dict(requestId='hi',gesture='relax'))['sent']==False
    if 'jolly' in names:
        assert run('--target jolly preview act',dict(requestId='m',expression='laugh'))['preview']['expression']=='laugh'
    assert run('use unknown',fail=True)['error']=='invalid_input'
    assert run('settings set',dict(quiet='03:00-04:00',timezone='+08:00'))['quiet']=='03:00-04:00'
    assert all((Path(d)/f/'settings.json').is_file() for f in folders.values())
    assert run('settings')['timezone']=='+08:00' and run('settings set',{})=={}
    first,second=names[:2]
    run('use '+first)
    assert 'replace' in run('pair '+first,fail=True)['next']
    servers[first].stdin.close()
    servers[first].wait()
    assert run('observe')['unavailable']==[first] and hook()==''
    run('use '+second)
    assert run('observe')['next']=='wait'
    print('offline, gestures, expression, pairing guard PASS')
    for p in servers.values():p.stdin.close();p.wait()
