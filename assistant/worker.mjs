// Run a face's Cloudflare Worker on this computer for assistant/test.py. Node 22.14+, no Wrangler, network or credentials.
// Usage: node assistant/worker.mjs WORKER_FOLDER [FACE], then one command per line on stdin, as in test.py.
// Three more are for what only happens between two statements: hold WORD stops the next one that mentions WORD and says
// so, go lets it continue, and fail WORD makes it an error. When the next request has no such statement, it says missed.
import {createServer} from 'node:http'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {createInterface} from 'node:readline'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
const folder=resolve(process.argv[2])
// Every face has its own path on the relay.
const face=process.argv[3]??Object.keys((await import(pathToFileURL(folder+'/faces.mjs'))).faces)[0]
const {default:worker}=await import(pathToFileURL(folder+'/worker.mjs'))
// Every relay in the test follows the clock of test.py.
let clock=Math.floor(Date.now()/1000)
Date.now=()=>clock*1000
const db=new DatabaseSync(':memory:')
db.function('unixepoch',()=>clock)
db.exec(readFileSync(folder+'/schema.sql','utf8'))
let trap=null, go
async function pass(said){
 if(!trap||!said.includes(trap.word))return
 const {fails,open}=trap
 trap=null
 if(fails)throw Error('The database failed')
 console.log('held');await open
}
const DB={prepare(query){const stmt=db.prepare(query);return {bind(...args){
 const once=f=>async()=>{await pass([query,...args].join(' '));return f()}
 return {said:[query,...args].join(' '),now:()=>({results:stmt.all(...args)}),
  first:once(()=>stmt.get(...args)??null),run:once(()=>stmt.run(...args)),all:once(()=>({results:stmt.all(...args)}))}}}},
 // One transaction, as in D1.
 async batch(list){
  db.exec('begin')
  try{const out=[];for(const s of list){await pass(s.said);out.push(s.now())};db.exec('commit');return out}
  catch(error){db.exec('rollback');throw error}
 }}
const random=()=>Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('base64url')
const digest=async s=>Buffer.from(await crypto.subtle.digest('SHA-256',Buffer.from(s))).toString('base64url')
const secret=random(), env=new Proxy({DB},{get:(t,k)=>k in t?t[k]:/SECRET$/.test(String(k))?secret:undefined})
const agent=random();let watch=random()
db.prepare('insert into pairs(id,watch,agent,face) values(?,?,?,?)').run('test',await digest(watch),await digest(agent),face)
const server=createServer(async(req,res)=>{
 const parts=[];for await(const x of req)parts.push(x)
 const body=['GET','HEAD'].includes(req.method)?undefined:Buffer.concat(parts)
 const answer=await worker.fetch(new Request('http://'+req.headers.host+req.url,{method:req.method,headers:req.headers,body}),env)
 if(trap){trap=null;console.log('missed')}
 res.writeHead(answer.status,{'content-type':'application/json'}).end(await answer.text())
})
await new Promise(done=>server.listen(0,'127.0.0.1',done))
const base='http://127.0.0.1:'+server.address().port+'/'+face
async function send(method,path,data,open=false){
 const res=await fetch(base+'/v1/muse/watch/'+path,{method,headers:open?{}:{Authorization:'Bearer '+watch},body:data&&JSON.stringify(data)})
 const text=await res.text()
 if(!res.ok)throw Error([method,path.replace(/[0-9a-f]{32}/,'<id>'),res.status,text].join(' '))
 return JSON.parse(text)
}
console.log(base,agent,watch)
for await(const line of createInterface({input:process.stdin})){
 const [now,what,...rest]=line.trim().split(/\s+/)
 clock=Number(now)
 if(['hold','fail','go'].includes(what)){
  if(what==='go')go()
  else trap={word:rest[0],fails:what==='fail',open:new Promise(done=>{go=done})}
  console.log('ok')
  continue
 }
 if(what==='greet')await send('PUT','presence/intent',{revision:0,value:{intent:'greet',occurredAt:clock}})
 else if(what==='seen')for(const state of ['shown','hidden'])await send('PUT','interactions/'+rest[0]+'/view',{viewId:'v',state})
 else if(what==='pick')await send('PUT','interactions/'+rest[0]+'/choice',{choiceIndex:1})
 else if(what==='pair')watch=(await send('POST','pair/poll',{deviceSecret:'v'+'a'.repeat(32),code:rest[0]},true)).credential
 if(what!=='wait')await send('GET','interactions?surface=face&branches=1&reactions=1&express=1&level=1')
 console.log('ok')
}
server.close();db.close()
