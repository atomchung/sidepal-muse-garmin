// Exercise the controller with a fixture view outside the Garmin runtime.
const assert=require('node:assert/strict')
const fs=require('fs')
const base=['../watchface/source','../source','../watch'].find(p=>fs.existsSync(__dirname+'/'+p+'/WristController.mc'))
const raw=fs.readFileSync(__dirname+'/'+base+'/WristController.mc','utf8')
const body=raw.slice(raw.indexOf('    function press'),raw.lastIndexOf('}')).replace(/:(header|character|footerArea)/g,'"*$1"')
const run=Function('assert',`
let opened=false,pages=1,lit=true,linking=false,answered=-1,cue=null,shown=false,remote=false,pending=false,started,until,db={},selected=[],looks=[]
let closeMore=()=>{opened=false}
const WatchUi={requestUpdate(){}},Time={now:()=>({value:()=>100})},System={getTimer:()=>10},
readKey=k=>db[k],saveKey=(k,v)=>db[k]=v,schedule=()=>{},uid=()=>1,syncEnabled=()=>true,
hitChoice=x=>x===0||x==='*bubble'?-1:1,choose=i=>{selected.push(i);answered=i;return true},
canOpen=()=>cue!=null && shown && answered<0 && cue.more!=null,hitMore=x=>x==='*bubble',openMore=()=>{opened=true},turnPage=()=>--pages>0,readOn=()=>{},hasMore=()=>false,zone=x=>x,footerPress=()=>{looks.push(false);return true},beforePair=()=>{},onChosen=()=>{},localPrompt=()=>({choices:['a','b']})
`+body+`
assert(press('*footerArea'));assert.deepEqual(looks,[false])
assert(press('*header'));assert(linking);assert.equal(db.attempt,750)
assert(press('*character'));assert(!linking && !cue)
assert(press('*character'));assert(cue)
assert(!press(1));shown=true;assert(!press(0));assert(!opened)
cue.more='why';pages=2;assert(press('*bubble'));assert(opened);assert(press(1));assert(opened);assert(press(1));assert(!opened && answered<0)
delete cue.more;remote=true;let put=0;closeMore=()=>{put++}
assert(press('*bubble'));assert.equal(put,1);assert(answered<0);remote=false
assert(press(1));assert(!press(1))
assert.deepEqual(selected,[1]);lit=false;assert(!press('*header'))
`)
run(assert)
console.log('Controller fixture passed')
