import Toybox.Application;
import Toybox.Background;
import Toybox.Communications;
import Toybox.System;
import Toybox.Time;
import Toybox.Lang;
(:background) function readKey(k){return Application.Storage.getValue(k);}
(:background) function saveKey(k,v){Application.Storage.setValue(k,v);}
(:background) function dropKey(k){Application.Storage.deleteValue(k);}
(:background) function syncEnabled(){return Application.Properties.getValue("winkSync")==true;}
(:background) function greetEnabled(){return syncEnabled() && Application.Properties.getValue("winkGreet")==true;}
// Only fixed labels and numeric codes go to the device log. No request data.
(:background) function wristTrace(event,code){
    try{System.println("WR1 "+Time.now().value().toString()+" "+event+" "+code.toString());}
    catch(e){} // Diagnostics must never interrupt delivery.
}
// Everything tied to one pairing. The next pairing starts from a new device secret.
(:background) function forgetPairing(){
    var keys=["tickle","replyTiming","replyReceipt","open","closedId","greetAt","lastText","performance",
              "watch","device","events","inbox","next","attempt","digits","ownCode","joined","syncedAt","look","wakes",
              "private","public","seal","refused","acked","tries","played","told"];
    for(var i=0;i<keys.size();i++){dropKey(keys[i]);}
}
// Muse may redeem a code while the watch is out of reach. The credential waits a day at the relay,
// so rounds go on after the pairing screen has closed.
(:background) function awaitingPair(){
    var attempt=readKey("attempt");
    return readKey("device")!=null && attempt!=null && Time.now().value()<attempt+86400;
}
// One message at a time. A newer one takes the place of the last, seen or not. A question has two
// choices. Anything else is a line to read, and never answers for the wearer.
(:background) function newInbox(item){
    var choices=item["choices"];
    if(choices!=null && !(choices instanceof Array && choices.size()==2 && choices[0] instanceof Lang.String
            && choices[1] instanceof Lang.String && !choices[0].equals(choices[1]))){
        item.remove("choices");item.remove("replies");item.remove("reactions");
    }
    if(item["choices"]==null && item["durationSec"]==null){item["durationSec"]=8;}
    dropKey("next");dropKey("lastText");saveKey("count",0);saveKey("inbox",item);
}
(:background) function schedule(){
    if(!syncEnabled()){return;}
    var last=Background.getLastTemporalEventTime();
    var now=Time.now().value();
    if(last!=null && now<last.value()+300){now=last.value()+300;}
    try{Background.registerForTemporalEvent(new Time.Moment(now));}
    catch(e){Background.registerForTemporalEvent(new Time.Duration(300));}
}
// The face alone writes "events", and the background round alone writes "acked", the marks of those that are
// through. Both may run at the same moment, and neither can save an old list over what the other has just added.
(:background) function markOf(event){
    if(event[1].equals("choice")){return event[0];}
    return event[2]["viewId"]+event[2]["state"]+(event.size()>4?"read":"");
}
(:background) function among(list,item){
    for(var i=0;list!=null && i<list.size();i++){if(item.equals(list[i])){return true;}}
    return false;
}
(:background) function waiting(){
    var all=readKey("events"),acked=readKey("acked"),left=[];
    for(var i=0;all!=null && i<all.size();i++){if(!among(acked,markOf(all[i]))){left.add(all[i]);}}
    return left;
}
// When it happened comes with it. A choice keeps this local; a view reports it, since it may arrive much later.
function queueEvent(id,op,body){addEvent([id,op,body,Time.now().value()]);}
function addEvent(event){
    if(!syncEnabled()){return;}
    var queue=waiting();
    // Out of reach for long, only the latest displays are kept. An answer is never dropped.
    for(var i=0;i<queue.size() && queue.size()>=12;i++){
        if(queue[i][1].equals("view")){
            var rest=queue.slice(0,i);
            rest.addAll(queue.slice(i+1,queue.size()));
            queue=rest;i--;
        }
    }
    queue.add(event);saveKey("events",queue);
}
// The wearer held the line to say they have read it. It travels with the end of that display.
function queueRead(id,viewId){
    addEvent([id,"view",{"viewId"=>viewId,"state"=>"hidden"},Time.now().value(),true]);
}
(:background)
class Sync extends System.ServiceDelegate {
    var op="",sent,ran=0,greeting=null,device=null;
    var views=0,fetched=false;
    function initialize(){ServiceDelegate.initialize();}
    function keepPolling(){
        if(syncEnabled() && (readKey("watch")!=null || awaitingPair())){
            try{Background.registerForTemporalEvent(new Time.Duration(300));}
            catch(e){wristTrace("timerFailed",0);} // The next wake restores a missing timer.
        }
    }
    // Where the wearer last saw the character. No request of its own: it goes along with the question for messages.
    function seenLook(){
        var look=readKey("look");
        return look==null?"":"&look="+look[0]+"&lookAt="+look[1];
    }
    // What the wearer did with the character today. See python/wrist_core.py, read_visit. No
    // number of Garmin's is in it.
    function playedToday(){
        var s="",day=readKey("played");
        if(day!=null && day[4]>=Time.today().value()){
            s+="&played="+day[0]+"."+day[1]+"."+day[2]+"&playedAt="+day[4];
            for(var i=0;i<day[3].size();i++){s+=(i==0?"&saw=":".")+day[3][i];}
        }
        return s;
    }
    // Rounds that ran since the last good one, without this one. After a long silence they tell a phone out of reach,
    // where the rounds go on and fail, from a face that was not running.
    function missed(){
        var n=readKey("tries");
        return n==null || n<2?"&missed=0":"&missed="+(n-1);
    }
    // Register the next round before the transfer. A round the system ends early still has a successor.
    function onTemporalEvent(){
        wristTrace("timer",0);keepPolling();
        var n=readKey("tries");
        saveKey("tries",n==null?1:n<999?n+1:n);
        pump();
    }
    function done(state){
        wristTrace("done."+state,ran);
        keepPolling(); // The credential may have arrived during this round.
        Background.exit(state);
    }
    function pump(){
        sent=null;device=readKey("device");
        if(!syncEnabled()){dropKey("greetAt");done("paused");return;}
        if(!greetEnabled()){dropKey("greetAt");}
        var token=readKey("watch");
        var path="interactions";
        var headers={"Content-Type"=>Communications.REQUEST_CONTENT_TYPE_JSON};
        var verb=Communications.HTTP_REQUEST_METHOD_GET;
        var body=null;
        if(token==null){
            if(!awaitingPair()){done("idle");return;}
            op="poll";path="pair/poll";body={"deviceSecret"=>device};
            // A face may make its own six digits and show them before any request.
            var own=readKey("ownCode");
            if(own!=null){body.put("code",own);}
            var open=readKey("public"); // For words that the relay cannot read. See Seal.mc.
            if(open!=null){body.put("key",open);}
            verb=Communications.HTTP_REQUEST_METHOD_POST;
        }else{
            headers["Authorization"]="Bearer "+token;
            var events=waiting();
            if(events.size()>0){
                // A choice is valid without a view receipt. Prioritize even legacy queues.
                for(var i=0;i<events.size() && sent==null;i++){
                    if(events[i][1].equals("choice")){sent=events[i];}
                }
                // After a long time out of reach the displays share a round with the question for messages.
                if(sent==null && (views<3 || fetched)){sent=events[0];views++;}
            }
            if(sent!=null){
                op=sent[1];body=sent[2];
                path+="/"+sent[0]+"/"+op;if(op.equals("view")){path+="?surface=face";if(sent.size()>3){path+="&at="+sent[3];}if(sent.size()>4){path+="&read=1";}}verb=Communications.HTTP_REQUEST_METHOD_PUT;
            }else if(fetched){
                done("sent");return;
            }else{
                var cached=readKey("inbox");
                if(cached!=null && cached["expiresAt"]<=Time.now().value()){dropKey("inbox");}
                // level says which names this face knows. See LEVEL in python/wrist_core.py.
                op="get";path+="?surface=face&express=1&sequence=1&branches=1&reactions=1&level=2"+seenLook()+playedToday()+missed();
            }
        }
        ran++;
        send(path,body,headers,verb);
    }
    // A choice may arrive while a request is in flight. Do not wait for another
    // timer or re-cache the question from a stale GET response.
    function pendingChoice(){
        var q=waiting();
        for(var i=0;i<q.size();i++){if(q[i][1].equals("choice")){return true;}}
        return false;
    }
    // A line that has been on screen, while the relay does not know that yet.
    function reported(id){
        var q=waiting();
        for(var i=0;i<q.size();i++){if(q[i][0].equals(id)){return true;}}
        return false;
    }
    // These events are done with. A mark goes once the face has taken its event off the list.
    function acknowledge(marks){
        var all=readKey("events"),old=readKey("acked");
        for(var i=0;all!=null && i<all.size();i++){
            var mark=markOf(all[i]);
            if(among(old,mark) && !among(marks,mark)){marks.add(mark);}
        }
        saveKey("acked",marks);
    }
    // Whether a refusal ends this pairing. The relay says so in words. Something between it and the watch
    // can refuse as well, and a watch may pass on the number alone: that counts after an hour without one good reply.
    function ended(code,data){
        if(code!=401){return false;}
        if(data instanceof Dictionary && "unauthorized".equals(data["error"])){return true;}
        var now=Time.now().value();
        var since=readKey("refused");
        if(since==null){since=[now,0];}
        since[1]++;saveKey("refused",since);
        return since[1]>=3 && now-since[0]>=3600;
    }
    // The relay will never take this event, so it must not hold up the ones behind it. A refusal in other
    // words than the relay's own, or one that asks to come back later, leaves the event where it is.
    function hopeless(code,data){
        if(code<400 || code>=500 || code==401 || code==403 || code==408 || code==425 || code==429){return false;}
        return !(data instanceof Dictionary) || data["error"]!=null;
    }
    // The wearer may start a new pairing while a request is in flight. Its reply, or its
    // refusal, belongs to the old pairing and must not touch the new one.
    function samePairing(){
        var current=readKey("device");
        return current==null?device==null:current.equals(device);
    }
    function send(path,body,headers,verb){
        wristTrace("send."+op,ran);
        try{Communications.makeWebRequest("https://wrist.invalid/v1/muse/watch/"+path,body,
          {:headers=>headers,:method=>verb,:responseType=>Communications.HTTP_RESPONSE_CONTENT_TYPE_JSON},method(:received));}
        catch(e){wristTrace("sendFailed",0);done("offline");}
    }
    function received(code as Number,data as Dictionary or String or Null) as Void {
        wristTrace("reply."+op,code);
        if(!syncEnabled()){dropKey("greetAt");done("paused");return;}
        if(!samePairing()){
            if(ran<5){pump();}else{done("replaced");}
            return;
        }
        if(ended(code,data)){
            forgetPairing();done("reset");return;
        }
        if(code==200){dropKey("refused");}
        if(op.equals("poll") && code==409){
            // Another watch holds the same digits. The face has to make new ones.
            dropKey("attempt");dropKey("digits");done("unpaired");return;
        }
        if(op.equals("get") && pendingChoice()){
            if(ran<5){pump();}else{done("queued");}
            return;
        }
        if(op.equals("greet")){
            if((code==200 || code==422) && greeting==readKey("greetAt")){dropKey("greetAt");}
            if(ran<5 && pendingChoice()){pump();return;}
            done(code==200?"greeted":"later");return;
        }
        if(code==200 && data instanceof Dictionary){
            if(op.equals("poll")){
                if(data["credential"]!=null){
                    if(data["key"]!=null && readKey("private")!=null){agreeKeys(data["key"]);}
                    saveKey("watch",data["credential"]);dropKey("digits");dropKey("attempt");dropKey("ownCode");
                    saveKey("joined",true); // The face welcomes the assistant once.
                    if(ran<5){pump();}else{done("linked");}
                    return;
                }
                var attempt=readKey("attempt");
                var last=readKey("digits");
                if(attempt==null || attempt<=Time.now().value() || (last!=null && !last["code"].equals(data["code"]))){
                    // One code per attempt. A different one means the last ran out unused, whatever the
                    // watch's clock says. Do not keep asking for new ones.
                    dropKey("attempt");dropKey("digits");done("unpaired");return;
                }
                saveKey("digits",data);
                // Keep the screen for as long as the code works.
                if(data["expiresAt"]!=null && data["expiresAt"]>attempt){saveKey("attempt",data["expiresAt"]);}
                done("pair");return;
            }
            if(op.equals("get")){
                fetched=true;
                saveKey("syncedAt",Time.now().value());dropKey("tries");
                if(data.hasKey("performance")){
                    var plan=data["performance"];
                    if(plan==null){dropKey("performance");}
                    else{saveKey("performance",plan);}
                }
                var old=readKey("inbox");
                if(old!=null && old["expiresAt"]<=Time.now().value()){dropKey("inbox");old=null;}
                var item=data["interaction"];
                if(item!=null && item["expiresAt"]>Time.now().value() && !item["id"].equals(readKey("closedId"))
                        && (old==null || !item["id"].equals(old["id"])) && (item["choices"]!=null || !reported(item["id"]))){
                    // Never swap a message the wearer is looking at. See takeNext.
                    if(!openWords(item)){wristTrace("unreadable",0);}
                    else if(readKey("open")==null){newInbox(item);}else{saveKey("next",item);}
                }
                greeting=readKey("greetAt");
                if(greeting!=null && (!greetEnabled() || Time.now().value()-greeting>=86400)){
                    dropKey("greetAt");greeting=null;
                }
                if(greeting!=null && data["intentRevision"]!=null && ran<5 && greetEnabled()){
                    op="greet";
                    var payload={"revision"=>data["intentRevision"],
                        "value"=>{"intent"=>"greet","occurredAt"=>greeting}};
                    var h={"Content-Type"=>Communications.REQUEST_CONTENT_TYPE_JSON,
                        "Authorization"=>"Bearer "+readKey("watch")};
                    ran++;
                    send("presence/intent",payload,h,Communications.HTTP_REQUEST_METHOD_PUT);
                    return;
                }
                if(ran<5 && waiting().size()>0){pump();return;}
                done("linked");return;
            }
        }else if(!hopeless(code,data)){
            if(op.equals("view") && ran<5 && pendingChoice()){pump();return;}
            done("offline");return;
        }
        if(sent==null){done("offline");return;}
        if(op.equals("choice")){
            if(code==200 && (!sent[0].equals(data["id"]) || data["choiceIndex"]!=sent[2]["choiceIndex"] || data["answeredAt"]==null)){
                done("offline");return;
            }
            // Last delivery only, with no question, answer, or pairing identifiers.
            saveKey("replyTiming",[sent.size()>3?sent[3]:null,code==200?data["answeredAt"]:null,Time.now().value(),code]);
            saveKey("closedId",sent[0]);saveKey("replyReceipt",code);
        }
        var inbox=readKey("inbox");
        if(inbox!=null && inbox["id"].equals(sent[0])){
            if(op.equals("choice") || code==410 || code==404){dropKey("inbox");}
            else if(code==200 && data instanceof Dictionary && data["expiresAt"]!=null && data["expiresAt"]<inbox["expiresAt"]){
                inbox["expiresAt"]=data["expiresAt"];saveKey("inbox",inbox);
            }
        }
        var marks=[markOf(sent)];
        if(op.equals("choice")){
            // Of the views still waiting for this question, only the first display says anything new.
            var queue=waiting(),seen=false;
            for(var j=0;j<queue.size();j++){
                var e=queue[j];
                if(!e[0].equals(sent[0]) || !e[1].equals("view")){continue;}
                if(!seen && e[2]["state"].equals("shown")){seen=true;}else{marks.add(markOf(e));}
            }
        }
        acknowledge(marks);
        if(ran<5){pump();}else{done("sent");}
    }
}
