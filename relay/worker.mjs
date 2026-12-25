// One relay for many watch faces, as a Cloudflare Worker with one D1 database.
// Every face has its own path, /<name>, and under it the same routes and rules as the Python relay in pacepal-wink;
// relay/test.py compares the two. faces.mjs comes from the FACE of each through build.py. Nothing in this file names a face.
// A pairing belongs to one face: its code, its device and both credentials mean nothing under another path.
import {faces} from './faces.mjs'
const REACTIONS=['greet','tease','celebrate','relax','leave'], HISTORY=500
// The numbers of python/wrist_core.py, which explains them.
const CHECK_GAP=900, AWAY=2700, GREETING_KEPT=86400, ANSWER_KEPT=86400, LATER_LIMIT=4, LATER_FIRST=2700, LATER_STEP=1800, LATER_LAST=21600, LATER_KEPT=3600
// The request of a line that its message carried for later. No client can send one: a name has no slash.
const PREPARED='later/'
// Per 10 minutes: wrong digits, and digits that wait for their watch. As in backend/enrollment.py of pacepal-wink.
const MISSES=30, MISSES_ALL=200, WAITING=60, WAITING_ALL=100
/** What the rules below need to know of a face. */
const KNOWN=new Map(Object.entries(faces).map(([id,{ref,face}])=>{
 const actions=Object.keys(face.actions), expressions=face.expressions??[], looks=Object.keys(face.looks??{})
 return [id,{id,ref,face,actions,expressions,looks,poseKeys:expressions.length?['action','expression']:['action'],
  DEFAULTS:{action:actions[0],...(expressions.length?{expression:'deadpan'}:{})}}]
}))
const OPEN='idx is null and closed is null and replaced is null and expires>'

const now=()=>Math.floor(Date.now()/1000)
const random=()=>encode(crypto.getRandomValues(new Uint8Array(32)))
const encode=b=>btoa(String.fromCharCode(...b)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','')
const hash=async s=>encode(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))))
const newId=()=>crypto.randomUUID().replaceAll('-','')
const json=(data,status=200)=>Response.json(data,{status,headers:{'cache-control':'no-store'}})
const fail=(status,error,allowed)=>{throw json({error,...(allowed?{allowed}:{})},status)}
const has=(o,k)=>Object.hasOwn(o,k)
const plain=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const whole=(v,min,max)=>Number.isInteger(v)&&v>=min&&v<=max
const only=(o,keys)=>Object.keys(o).every(k=>keys.includes(k))
const stable=v=>JSON.stringify(v,(k,x)=>plain(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x)
const line=(v,max)=>typeof v==='string'&&v.length>0&&v.trim()===v&&[...v].length<=max&&!/[\p{C}\p{Z}]/u.test(v.replaceAll(' ',''))
const name=v=>typeof v==='string'&&/^[A-Za-z0-9_:-]{1,80}$/.test(v)

/** Only what this watch can show. A name or feature the face learned later needs the level in face.since. */
function supported({face,actions,expressions,looks},level,body){
 const known=n=>(face.since?.[n]??0)<=level
 for(const part of [body,...(body.stages??[]),...(body.hold??[]),...(body.later??[])])
  for(const [field,names] of [['expression',expressions],['action',actions],['look',looks]])
   if(has(part,field)&&!(names.includes(part[field])&&known(part[field])))fail(422,'unsupported_'+field,names.filter(known))
 for(const field of ['more','hold'])if(has(body,field)&&!(face[field]&&known(field)))fail(422,'unsupported_'+field,[])
}
function dialogue({face},body){
 const {text,more,choices,replies,reactions}=body, lines=face.replies?face.text:0
 const beside=(rows,ok)=>choices&&lines&&Array.isArray(rows)&&rows.length===choices.length&&rows.some(Boolean)&&rows.every(x=>x===null||ok(x))
 if(has(body,'choices')&&!has(body,'text'))fail(422,'question_requires_text')
 if(has(body,'text')&&!line(text,face.text))fail(422,'invalid_text')
 if(has(body,'more')&&!(has(body,'text')&&line(more,90)))fail(422,'invalid_more')
 if(has(body,'choices')&&!(Array.isArray(choices)&&choices.length===2
  &&choices.every(x=>line(x,face.choice))&&new Set(choices.map(x=>x.toLowerCase())).size===choices.length))fail(422,'invalid_choices')
 if(has(body,'replies')&&!beside(replies,x=>line(x,lines)))fail(422,'invalid_replies')
 if(has(body,'reactions')&&!beside(reactions,x=>REACTIONS.includes(x)))fail(422,'invalid_reactions')
}
/** Lines for the time when the assistant sleeps: each a say or an ask without a longer note, `after` seconds from the message. */
function later(self,body){
 let earliest=LATER_FIRST
 const lines=body.later, bad=()=>fail(422,'invalid_later')
 if(!has(body,'text')||!Array.isArray(lines)||!lines.length||lines.length>LATER_LIMIT)bad()
 for(const x of lines){
  if(!plain(x)||!has(x,'text')||!only(x,['after','text','choices','replies','reactions',...self.poseKeys])||!whole(x.after,earliest,LATER_LAST))bad()
  try{dialogue(self,x)}catch{bad()}
  earliest=x.after+LATER_STEP
 }
}
/** What the wearer did with the character today, as the watch tells it. */
function visit({face},query,at){
 const when=k=>/^\d{1,10}$/.test(query.get(k)??'')?Math.min(Number(query.get(k)),at):null
 const counts=/^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$/.exec(query.get('played')??''), on=when('playedAt')
 const saw=(query.get('saw')??'').split('.')
 return {played:counts&&on!==null?{pokes:Number(counts[1]),feeds:Number(counts[2]),calls:Number(counts[3]),saw:Object.keys(face.sights??{}).filter(x=>saw.includes(x)),at:on}:null}
}
/** A mood, or up to six stages in a row. Returns the plan the watch keeps and its length. */
function mood({poseKeys,DEFAULTS},body){
 const pose=(x,extra)=>plain(x)&&poseKeys.every(k=>has(x,k))&&only(x,[...poseKeys,...extra])
 let plan
 if(has(body,'stages')){
  if(!only(body,['stages','hold','requestId','conversationRef']))fail(422,'sequence_is_standalone')
  const s=body.stages
  if(!(Array.isArray(s)&&s.length>0&&s.length<=6&&s.every(x=>pose(x,['duration','look'])&&whole(x.duration,1,86400))))fail(422,'invalid_sequence')
  plan={...s[0],duration:s.reduce((t,x)=>t+x.duration,0),stages:s}
  if(plan.duration>86400)fail(422,'invalid_sequence')
 }else{
  if(!only(body,['requestId','conversationRef','duration','look','hold',...poseKeys]))fail(422,'invalid_express_fields')
  if(!poseKeys.some(k=>has(body,k)))fail(422,'empty_expression')
  plan={...DEFAULTS,...Object.fromEntries(poseKeys.filter(k=>has(body,k)).map(k=>[k,body[k]])),duration:body.duration??1800}
  if(!whole(plan.duration,1,86400))fail(422,'invalid_performance')
  if(has(body,'look'))plan.look=body.look
 }
 if(has(body,'hold')){
  if(!(Array.isArray(body.hold)&&body.hold.length>0&&body.hold.length<=8&&body.hold.every(x=>pose(x,[]))))fail(422,'invalid_hold')
  plan.hold=body.hold
 }
 return plan
}
function view(ref,r,agent){
 const {later,...cue}=JSON.parse(r.body), choices=cue.choices // Later stays here until its time.
 if(!agent)return {id:r.id,expiresAt:r.expires,...cue}
 const {replies,reactions,...rest}=cue
 const item={id:r.id,expiresAt:r.expires,...rest,conversationRef:ref,requestId:r.request,acknowledged:r.ack!==null,firstSeenAt:r.seen,viewCount:r.views}
 if(r.idx!==null){
  item.status='answered'
  item.answer={choiceIndex:r.idx,label:choices[r.idx],answeredAt:r.answered}
  if(replies?.[r.idx])item.answer.plannedReply=replies[r.idx]
  if(reactions?.[r.idx])item.answer.plannedReaction=reactions[r.idx]
 }else if(r.closed!==null)Object.assign(item,{status:'dismissed',dismissedAt:r.closed})
 else if(r.replaced!==null)Object.assign(item,{status:'replaced',replacedAt:r.replaced})
 else if(r.expires<=now())item.status='expired'
 else if(!choices)item.status='display_only'
 else Object.assign(item,{status:'pending',pollAfterSec:Math.min(r.seen===null?30:10,r.expires-now())})
 return item
}
const isOpen=r=>r.idx===null&&r.closed===null&&r.replaced===null&&r.expires>now()
/** Whether the watch ever displayed a message, and whether it is still waiting there. A tap proves the display.
 *  Prepared: written ahead, and sent while the assistant said nothing. It names the message that brought it. */
const outcome=r=>({id:r.id,at:r.created,shown:r.seen!==null||r.idx!==null,...(r.read_at!==null?{read:true}:{}),
 ...(r.request.startsWith(PREPARED)?{prepared:r.request.split('/')[1]}:{}),open:isOpen(r)})

async function route(req,env){
 const url=new URL(req.url), verb=req.method, query=url.searchParams
 const sql=(s,...args)=>env.DB.prepare(s).bind(...args)
 const one=(s,...args)=>sql(s,...args).first()
 const all=async(s,...args)=>(await sql(s,...args).all()).results
 if(verb==='GET'&&url.pathname==='/healthz')return json({ok:!!await one('select count(*) n from pairs')})
 if(verb==='GET'&&url.pathname==='/faces.json')return json(Object.fromEntries([...KNOWN.values()].map(({id,face})=>[id,{label:face.label??face.target,url:url.origin+'/'+id}])))
 const [,id,inner]=/^\/([a-z]+)(\/.*)$/.exec(url.pathname)??[], self=KNOWN.get(id)
 if(!self)fail(404,'route_not_found')
 const {ref,face,expressions,looks,poseKeys,DEFAULTS}=self
 if(verb==='GET'&&inner==='/face.json')return json({ref,face})
 if(!inner.startsWith('/v1/muse/'))fail(404,'route_not_found')
 const path=inner.slice('/v1/muse/'.length)
 if(Number(req.headers.get('content-length')||0)>8192)fail(413,'invalid_body_size')
 let body={}
 if(verb!=='GET'){
  const raw=await req.text()
  if(raw.length>8192)fail(413,'invalid_body_size')
  try{body=raw?JSON.parse(raw):{}}catch{fail(400,'invalid_json')}
  if(!plain(body))fail(422,'expected_json_object')
 }

 // Pairing. Either side may bring the six digits first.
 if(verb==='POST'&&(path==='link'||path==='watch/pair/poll')){
  const secret=env.PAIRING_SECRET
  if(typeof secret!=='string'||secret.length<32)fail(503,'pairing_not_configured')
  if(typeof body.code!=='string'||!/^\d{6}$/.test(body.code))fail(422,'expected_six_digits')
  const at=now(), code=await hash(secret+':code:'+id+':'+body.code)
  const caller=await hash(secret+':caller:'+(req.headers.get('cf-connecting-ip')??''))
  const counted=async(bucket,until=at+600)=>(await one('insert into limits values(?,1,?) on conflict(bucket) do update set n=n+1 returning n',bucket,until)).n
  /** How much of a kind there is, from this caller and in total. */
  const sums=what=>one('select coalesce(sum(case when substr(bucket,1,?)=? then n end),0) mine,coalesce(sum(n),0) total from limits where substr(bucket,1,?)=?',
   what.length+caller.length,what+caller,what.length,what)
  await sql('delete from limits where until<=?',at).run()
  await sql('delete from pairs where (agent is null or device is null) and until<=?',at).run()
  await sql('update pairs set code=null where until<=? and code is not null',at).run()
  if(path==='link'){
   const wrong=await sums('miss:'), waiting=await sums('wait:')
   if(wrong.mine>=MISSES||wrong.total>=MISSES_ALL)fail(429,'slow_down')
   if((waiting.mine>=WAITING||waiting.total>=WAITING_ALL)&&!await one('select 1 from pairs where code=?',code))fail(429,'slow_down')
   const token=random()
   const r=await one('insert into pairs(id,face,code,until,agent) values(?,?,?,?,?) on conflict(code) do update set agent=excluded.agent where agent is null returning id,device',newId(),id,code,at+600,await hash(token))
   if(!r){
    await counted('miss:'+caller+':'+Math.floor(at/60),at-at%60+660) // The tries of one minute run out together, ten minutes after its end.
    fail(409,'code_taken')
   }
   // The digits wait for their watch. They are no wrong ones, and once it comes they no longer count.
   if(r.device===null)await counted('wait:'+caller+':'+r.id)
   return json({agentToken:token})
  }
  if(typeof body.deviceSecret!=='string'||!/^v[0-9a-f]{32}$/.test(body.deviceSecret))fail(422,'invalid_device')
  const device=await hash(id+':'+body.deviceSecret), key=await hash(secret+':watch:'+id+':'+body.deviceSecret)
  const mine=()=>one('select * from pairs where device=?',device)
  let r=await mine()
  if(!r){
   if(await counted('watch:'+caller)>40)fail(429,'slow_down')
   await sql('insert into pairs(id,face,device,code,until,watch) values(?,?,?,?,?,?) on conflict(code) do update set device=excluded.device,watch=excluded.watch where device is null',newId(),id,device,code,at+600,await hash(key)).run()
   r=await mine()
   if(r?.agent)await sql("delete from limits where substr(bucket,1,5)='wait:' and substr(bucket,-32)=?",r.id).run()
  }
  if(!r||(r.agent===null&&r.code!==code))fail(409,'code_taken')
  return json(r.agent===null?{code:body.code,expiresAt:r.until}:{credential:key})
 }

 const watch=path.startsWith('watch/'), rest=watch?path.slice(6):path
 const token=/^Bearer ([\w-]{43})$/i.exec(req.headers.get('authorization')||'')
 const pair=token&&(await one('select id from pairs where '+(watch?'watch':'agent')+'=? and face=?',await hash(token[1]),id))?.id
 if(!pair)fail(401,'unauthorized')
 // The user takes everything back: the pairing and all that was said. Either side may ask, and both have to pair again.
 if(path==='pair'&&verb==='DELETE'){
  await env.DB.batch([sql('delete from displays where cue in (select id from cues where pair=?)',pair),
   ...['cues','acts','moods','greetings','looks','visits','watches'].map(t=>sql('delete from '+t+' where pair=?',pair)),
   sql('delete from pairs where id=?',pair)])
  return json({deleted:true})
 }
 const last=async()=>await one('select * from watches where pair=?',pair)??{seen:null,level:0,express:0,sequence:0,branches:0,reactions:0}
 const greeting=async()=>{
  const g=await one('select * from greetings where pair=?',pair)
  const active=g&&g.at>now()-GREETING_KEPT
  return {revision:g?.rev??0,value:active?{intent:'greet',occurredAt:g.at}:null,expiresAt:active?g.at+GREETING_KEPT:null}
 }
 const performance=async()=>{
  const r=await one('select * from moods where pair=? and expires>?',pair,now())
  if(!r)return null
  const plan={...JSON.parse(r.plan),expiresAt:r.expires,startedAt:r.started}
  let end=r.started
  for(const stage of plan.stages??[]){
   end+=stage.duration
   if(now()>=end)continue
   delete plan.look
   for(const k of [...poseKeys,'look'])if(has(stage,k))plan[k]=stage[k]
   plan.stageEndsAt=end
   break
  }
  return plan
 }

 if(rest==='presence/intent'){
  if(verb==='GET')return json(await greeting())
  if(verb!=='PUT'||!watch)fail(405,'method_not_allowed')
  const {revision,value}=body, at=now()
  if(!Number.isSafeInteger(revision)||revision<0)fail(422,'invalid_revision')
  if(!only(body,['revision','value'])||!plain(value)||!only(value,['intent','occurredAt'])||value.intent!=='greet'||!Number.isSafeInteger(value.occurredAt))fail(422,'invalid_intent')
  const old=await one('select * from greetings where pair=?',pair)
  // A repeat of the last report, with or without its answer received.
  if(old?.at===value.occurredAt&&[old.rev,old.rev-1].includes(revision))return json(await greeting())
  if(revision!==(old?.rev??0))fail(409,'stale_revision')
  if(value.occurredAt<=at-GREETING_KEPT||value.occurredAt>at+60)fail(422,'invalid_time')
  if(old&&value.occurredAt<old.at)fail(409,'older_intent')
  const r=await one('insert into greetings values(?,1,?) on conflict(pair) do update set rev=rev+1,at=excluded.at where rev=? returning rev',pair,value.occurredAt,revision)
  if(!r)fail(409,'stale_revision')
  return json(await greeting())
 }

 if(rest==='interactions/express'&&!watch){
  if(verb==='GET'){
   const w=await last()
   return json({watchCalled:w.seen!==null,level:w.level,canReact:!!w.reactions,canBranch:!!w.branches,canSequence:!!(w.express&&w.sequence),canPerform:!!w.express,performance:await performance(),intent:await greeting(),
    look:await one('select name,at from looks where pair=?',pair)??null,...JSON.parse((await one('select told from visits where pair=?',pair))?.told??'{"played":null}')})
  }
  if(verb!=='POST')fail(405,'method_not_allowed')
  if(!name(body.requestId)||body.conversationRef!==ref)fail(422,'invalid_reference')
  const plan=mood(self,body), text=stable(body), at=now()
  const again=async()=>{
   const r=await one('select * from acts where pair=? and request=?',pair,body.requestId)
   if(r&&r.body!==text)fail(409,'request_id_conflict')
   return r&&json(JSON.parse(r.receipt))
  }
  const before=await again()
  if(before)return before
  supported(self,(await last()).level,body)
  const receipt={requestId:body.requestId,expiresAt:at+plan.duration}
  // Both or neither: a repeat only gets the receipt, so it must not find one without the mood.
  const [,fresh]=await env.DB.batch([
   sql('insert or replace into moods select ?,?,?,? where not exists(select 1 from acts where pair=? and request=?)',pair,JSON.stringify(plan),at,receipt.expiresAt,pair,body.requestId),
   sql('insert or ignore into acts values(?,?,?,?) returning request',pair,body.requestId,text,JSON.stringify(receipt))])
  return fresh.results.length?json(receipt,201):await again()
 }

 const newest='(select rowid from cues where pair=? order by created desc,rowid desc limit 1)'
 /** known: the newest message when the caller looked. Once another one has come in, this one stays out. */
 const insert=(request,body,ttl,answerWindow,at,known=null)=>one('insert or ignore into cues(id,pair,request,body,ttl,answer_window,created,expires) select ?,?,?,?,?,?,?,? where ? is null or '+newest+'=? returning *',
  newId(),pair,request,body,ttl,answerWindow,at,at+ttl,known,pair,known)
 /** Open the line that the assistant's latest message carries for this moment, if there is one. A newer message brings
  *  its own lines, so the earlier ones are gone with it. seen: the watch's previous call. */
 const prepare=async(seen,at)=>{
  if(seen===null||at-seen>=AWAY||await one('select 1 from cues where pair=? and '+OPEN+'?',pair,at))return
  const m=await one("select *,coalesce(answered,closed,expires) ended,(select max(answered) from cues where pair=?) last,"+newest+" newest from cues where pair=? and request not like '"+PREPARED+"%' and json_type(body,'$.text')='text' order by created desc,rowid desc limit 1",pair,pair,pair)
  const lines=(m&&JSON.parse(m.body).later)??[], n=lines.findLastIndex(x=>m.created+x.after<=at)
  if(n<0||at>=m.created+lines[n].after+LATER_KEPT||at<Math.max(m.ended,m.last??0)+CHECK_GAP)return
  const {after,...line}=lines[n], left=lines[n+1]?m.created+lines[n+1].after-at:LATER_KEPT
  // It leaves in time for the next one. When that is close, only the next one comes.
  if(left>=CHECK_GAP)await insert(PREPARED+m.id+'/'+n,stable({...DEFAULTS,durationSec:8,...line}),Math.min(LATER_KEPT,left),null,at,m.newest)
 }

 if(rest==='interactions'&&watch&&verb==='GET'){
  const on=k=>query.get(k)==='1'?1:0, level=query.get('level')??'0', at=now()
  if(!/^\d{1,3}$/.test(level))fail(422,'invalid_level')
  await prepare((await last()).seen,at)
  await sql('insert or replace into watches values(?,?,?,?,?,?,?)',pair,at,Number(level),on('express'),on('sequence'),on('branches'),on('reactions')).run()
  // Where the wearer last saw the character. A name that FACE does not have is no reason to hold back a message.
  if(looks.length){
   const look=query.get('look'), when=query.get('lookAt')??''
   if(looks.includes(look)&&/^\d{1,10}$/.test(when))await sql('insert into looks values(?,?,?) on conflict(pair) do update set name=excluded.name,at=excluded.at where name<>excluded.name or at<>excluded.at',pair,look,Math.min(Number(when),at)).run()
   else await sql('delete from looks where pair=?',pair).run()
  }
  const told=stable(visit(self,query,at))
  await sql('insert into visits values(?,?) on conflict(pair) do update set told=excluded.told where told<>excluded.told',pair,told).run()
  // A line is shown once. A question may be opened again until it is answered or runs out.
  const r=await one("select * from cues where pair=? and "+OPEN+"? and (views=0 or json_type(body,'$.choices')='array') order by rowid desc limit 1",pair,at)
  const interaction=r?view(ref,r,false):null
  if(interaction&&!on('branches'))delete interaction.replies
  if(interaction&&!on('reactions'))delete interaction.reactions
  return json({interaction,performance:await performance(),intentRevision:(await greeting()).revision})
 }

 if(rest==='interactions'&&!watch&&verb==='POST'){
  const {requestId,conversationRef,ttlSec=2700,answerWindowSec=null,durationSec=8}=body
  if(!name(requestId)||conversationRef!==ref)fail(422,'invalid_reference')
  if(!only(body,['requestId','conversationRef','text','more','durationSec','ttlSec','choices','answerWindowSec','replies','reactions','later',...poseKeys])
   ||(expressions.length&&!has(body,'expression')))fail(422,'invalid_publish_fields')
  if(!whole(ttlSec,1,3600))fail(422,'invalid_ttl')
  if(has(body,'answerWindowSec')&&!(whole(answerWindowSec,1,3600)&&has(body,'choices')))fail(422,'invalid_answer_window')
  if(!whole(durationSec,1,30))fail(422,'invalid_duration')
  dialogue(self,body)
  if(has(body,'later'))later(self,body)
  const cue={...DEFAULTS,durationSec}
  for(const k of [...poseKeys,'text','more','choices','replies','reactions','later'])if(has(body,k))cue[k]=body[k]
  const text=stable(cue)
  const again=async()=>{
   const r=await one('select * from cues where pair=? and request=?',pair,requestId)
   if(r&&!(r.body===text&&r.ttl===ttlSec&&r.answer_window===answerWindowSec))fail(409,'request_id_conflict')
   return r&&json(view(ref,r,true))
  }
  const before=await again()
  if(before)return before
  const w=await last(), at=now()
  supported(self,w.level,cue)
  const waiting=await one('select body from cues where pair=? and '+OPEN+'?',pair,at)
  if(waiting&&!cue.text&&JSON.parse(waiting.body).text)fail(409,'message_waiting')
  if(/^greet-\d+$/.test(requestId)){
   const g=await greeting()
   if(!g.value||requestId!=='greet-'+g.revision)fail(409,'greeting_changed')
  }
  const parts=[cue,...(cue.later??[])]
  if(parts.some(x=>x.replies)&&!w.branches)fail(409,'branch_face_required')
  if(parts.some(x=>x.reactions)&&!w.reactions)fail(409,'reaction_face_required')
  const r=await insert(requestId,text,ttlSec,answerWindowSec,at)
  return r?json(view(ref,r,true),201):await again()
 }

 if(!watch&&verb==='GET'&&['interactions/results','interactions/context','interactions/history'].includes(rest)){
  if(query.get('conversationRef')!==ref)fail(422,'invalid_reference')
  const at=now(), asked="json_type(body,'$.choices')='array'", said="json_type(body,'$.text')='text'"
  if(rest==='interactions/results'){
   // A question written ahead that nobody answered is no news: the assistant has to speak anyway, and history tells.
   const rows=await all('select * from cues where pair=? and ack is null and '+asked+" and (idx is not null or (replaced is null and request not like '"+PREPARED+"%' and (closed is not null or expires<=?))) order by coalesce(answered,closed,expires),rowid limit 50",pair,at)
   // Only the face on the wrist fetches, so the assistant can tell which of the user's faces that is.
   return json({results:rows.map(r=>view(ref,r,true)),watchSeenAt:(await last()).seen})
  }
  if(rest==='interactions/history'){
   const after=query.get('after')??'0'
   if(!/^\d{1,10}$/.test(after))fail(422,'invalid_time')
   const rows=await all('select * from cues where pair=? and created>=? and '+said+' order by created desc,rowid desc limit '+HISTORY,pair,Number(after))
   return json({messages:rows.reverse().map(r=>{
    const {text,choices}=JSON.parse(r.body)
    return {...outcome(r),text,...(choices?{choices}:{}),...(choices&&r.idx!==null?{answer:choices[r.idx]}:{})}
   })})
  }
  const newest=' order by created desc,rowid desc limit 1'
  const question=await one('select * from cues where pair=? and '+asked+newest,pair)
  const message=await one('select * from cues where pair=? and '+said+newest,pair)
  const answered=(await one('select max(answered) at from cues where pair=?',pair)).at
  const busy=!!await one('select 1 from cues where pair=? and '+OPEN+'?',pair,at)
  const intent=await greeting(), extra={}
  if(intent.value){
   const reply='greet-'+intent.revision
   Object.assign(extra,{intent,greetingHandled:!!await one('select 1 from cues where pair=? and request=? union all select 1 from acts where pair=? and request=?',pair,reply,pair,reply)})
  }
  return json({now:at,busy,lastMessage:message&&outcome(message),lastQuestion:question&&{...view(ref,question,true),createdAt:question.created},
   lastAnsweredAt:answered,secondsSinceAnswer:answered===null?null:Math.max(0,at-answered),...extra})
 }

 const match=/^interactions\/([0-9a-f]{32})(?:\/(choice|view|ack))?$/.exec(rest)
 if(!match)fail(404,'route_not_found')
 const [,cid,op]=match, at=now()
 const read=()=>one('select * from cues where pair=? and id=?',pair,cid)
 const r=await read()
 if(!r)fail(404,'interaction_not_found')
 const cue=JSON.parse(r.body)
 if(!watch&&verb==='GET'&&!op)return json(view(ref,r,true))
 if(verb!=='PUT'||!op||watch!==(op!=='ack'))fail(405,'method_not_allowed')
 if(op==='ack'){
  if(r.ack===null&&(!cue.choices||(r.idx===null&&r.closed===null&&at<r.expires)))fail(409,'no_terminal_result')
  await sql('update cues set ack=coalesce(ack,?) where id=?',at,cid).run()
  return json({id:cid,acknowledged:true})
 }
 if(op==='choice'){
  const index=body.choiceIndex
  if(!only(body,['choiceIndex'])||![0,1].includes(index))fail(422,'invalid_choice_index')
  if(r.idx===null){
   if(r.closed!==null)fail(410,'interaction_dismissed')
   if(r.expires+ANSWER_KEPT<=at)fail(410,'interaction_expired')
   if(!cue.choices)fail(409,'interaction_has_no_choices')
   if(index>=cue.choices.length)fail(422,'invalid_choice_index')
  }
  // The watch only offers an open question, so the user answered it in time, whatever became of it since. The assistant
  // may have heard that it ran out; the answer is news again.
  await sql('update cues set idx=?,answered=?,ack=null where id=? and idx is null and closed is null and expires>?',index,at,cid,at-ANSWER_KEPT).run()
  const done=await read()
  if(done.idx===null)fail(410,done.closed!==null?'interaction_dismissed':'interaction_expired')
  if(done.idx!==index)fail(409,'choice_already_recorded')
  return json({id:cid,choiceIndex:index,answeredAt:done.answered})
 }
 // Displays. The watch may have been offline: one of a message that has closed since is recorded and changes nothing else.
 const {viewId,state}=body, when=query.get('at')
 if(!only(body,['viewId','state'])||!['shown','hidden'].includes(state))fail(422,'invalid_view_event')
 if(!name(viewId))fail(422,'invalid_reference')
 if(when!==null&&!/^\d{1,10}$/.test(when))fail(422,'invalid_time')
 const moment=when===null?at:Math.max(r.created,Math.min(Number(when),at)), open=isOpen(r)
 const receipt=async()=>{const c=await read();return json({id:cid,viewId,state,viewCount:c.views,expiresAt:c.expires,dismissed:c.closed!==null})}
 const recorded=await one('select * from displays where cue=? and view=?',cid,viewId)
 if(query.get('read')==='1'&&state==='hidden'&&recorded&&!cue.choices)await sql('update cues set read_at=coalesce(read_at,?) where id=?',moment,cid).run()
 if(recorded&&(state==='shown'||recorded.hidden!==null))return receipt()
 if(state==='shown'){
  if(open&&!cue.choices&&r.views>0)fail(410,'wrist_view_limit')
  if(open&&await one('select 1 from displays where cue=? and hidden is null',cid))fail(409,'previous_view_still_open')
  const span=cue.choices?r.answer_window:cue.durationSec
  const expires=open&&r.seen===null&&span!==null?Math.min(r.expires,at+span):r.expires
  const added=await one('insert or ignore into displays values(?,?,?,null) returning view',cid,viewId,moment)
  if(added)await sql('update cues set seen=coalesce(seen,?),views=views+1,expires=? where id=?',moment,expires,cid).run()
 }else{
  if(!recorded&&open)fail(409,'view_not_shown')
  await sql('update displays set hidden=? where cue=? and view=?',moment,cid,viewId).run()
  if(open&&!cue.choices&&r.views===1)await sql('update cues set closed=coalesce(closed,?) where id=?',at,cid).run()
 }
 return receipt()
}

export default {async fetch(req,env){
 try{return await route(req,env)}
 catch(e){
  if(e instanceof Response)return e
  console.error(e.name) // No request data in the log.
  return json({error:'internal'},500)
 }
}}
