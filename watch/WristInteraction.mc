import Toybox.WatchUi;
import Toybox.System;
import Toybox.Cryptography;
import Toybox.Time;

// Input and delivery rules are independent of character art, motion and layout.
function recordGreeting(available){
    if(!available || !greetEnabled() || readKey("watch")==null){return;}
    var item=readKey("inbox");
    var now=Time.now().value();
    if(item!=null && item["expiresAt"]>now){return;}
    saveKey("greetAt",now);
    schedule();
}
function closeOpen(){dropKey("open");}
// A message that arrived while another one was on screen waits for the next raise.
function takeNext(){
    var next=readKey("next");
    if(next!=null && readKey("open")==null && next["expiresAt"]>Time.now().value()){newInbox(next);}
}
function queueChoice(id,index){
    dropKey("replyReceipt");
    queueEvent(id,"choice",{"choiceIndex"=>index});
    dropKey("inbox");closeOpen();
    schedule();
}
class WristPlan {
    var plan=null,selected=null;
    function refresh(){
        plan=readKey("performance");selected=null;
        if(plan!=null && plan["stages"]==null){selected=plan;resolve(plan["expression"],plan["action"]);}
    }
    function resolve(expression,action){}
    // Muse's own reactions to a held character, in the face's own terms, or null.
    function holds(){return null;}
    function active(seconds){
        if(plan==null || plan["expiresAt"]==null || seconds>=plan["expiresAt"]){return false;}
        if(plan["stages"]==null){return true;}
        var end=plan["startedAt"];
        if(end==null || seconds<end){return false;}
        for(var i=0;i<plan["stages"].size();i++){
            var stage=plan["stages"][i];
            end+=stage["duration"];
            if(seconds<end){
                if(selected!=stage){selected=stage;resolve(stage["expression"],stage["action"]);}
                return true;
            }
        }
        return false;
    }
}

function uid() {
    var bytes=Cryptography.randomBytes(16);
    var str="v";
    for(var i=0;i<16;i++){ str+=bytes[i].format("%02x"); }
    return str;
}

// Shared message lifecycle. Subclasses supply artwork and hit testing.
class WristFace extends WatchUi.WatchFace {
    var cue,remote=false,shown=false,viewId,linking=false,answered=-1;
    var recall=false,replaying=false,opened=false;
    var pending=false,reopenId=null,reopenUntil=0,started=0,until=0;
    function initialize(){WatchFace.initialize();}
    // A face ends whatever it was playing out.
    function resetReaction(){}
    // A face takes the expression and the action of a message.
    function presentCue(item){}
    // The lines of an open note, and the page of them on screen. See WristController.fold.
    var page=null,leaf=0;
    function reset(){page=null;leaf=0;resetReaction();}
    function clearCue(){
        reset();
        replaying=false;opened=false;cue=null;remote=false;shown=false;viewId=null;answered=-1;until=0;
    }
    function selectedGesture(){
        if(cue==null || answered<0 || answered>1){return null;}
        var pair=cue["reactions"];
        if(!(pair instanceof Toybox.Lang.Array) || cue["choices"]==null || pair.size()!=cue["choices"].size()){return null;}
        var g=pair[answered];
        if(!(g instanceof Toybox.Lang.String)){return null;}
        if(g.equals("greet") || g.equals("tease") || g.equals("celebrate") || g.equals("relax") || g.equals("leave")){return g;}
        return null;
    }
    function replyLine(){
        if(cue==null || answered<0){return null;}
        var lines=cue["replies"];
        if(!(lines instanceof Toybox.Lang.Array) || cue["choices"]==null || lines.size()!=cue["choices"].size()){return null;}
        var line=lines[answered];
        if(!(line instanceof Toybox.Lang.String) || line.length()==0 || line.length()>24){return null;}
        return line;
    }
    function displayText(){
        var line=replyLine();
        return line==null?cue["text"]:line;
    }
    function choose(index){
        if(cue==null || cue["choices"]==null || !shown || answered>=0 || index<0 || index>=cue["choices"].size()){return false;}
        if(remote){
            if(!syncEnabled() || !currentQuestion()){closeRemote();return false;}
            queueChoice(cue["id"],index);
            reopenId=null;reopenUntil=0;
        }
        remote=false;viewId=null;answered=index;
        started=System.getTimer();until=started+(replyLine()==null?3800:5000);
        return true;
    }
    function closeRemote(){
        if(viewId!=null){
            wristTrace("hidden",0);
            if(taken){queueRead(cue["id"],viewId);}
            else{queueEvent(cue["id"],"view",{"viewId"=>viewId,"state"=>"hidden"});}
            var cached=readKey("inbox");
            if(cached!=null && cue["id"].equals(cached["id"]) && (cue["choices"]==null || Time.now().value()>=cue["expiresAt"])){
                dropKey("inbox");
            }
            closeOpen();
            schedule();
        }
        clearCue();
    }
    // The wearer held a line without choices: they have read it, now or on a second look. It does
    // not come back.
    var taken=false;
    function takeLine(){
        if(remote){taken=true;closeRemote();taken=false;}
        else{
            var id=cue["id"];var view=cue["view"];
            clearCue();
            if(view!=null){queueRead(id,view);schedule();}
        }
        dropKey("lastText");recall=false;
    }
    function hasMore(){return pending || recall;}
    // A message may carry a longer note. Holding its bubble opens the note, holding again
    // turns the page, and after the last page returns to the clock.
    function canOpen(){return cue!=null && shown && answered<0 && cue["more"] instanceof Toybox.Lang.String;}
    function openMore(){
        if(!canOpen()){return false;}
        if(cue["choices"]==null){
            // The relay closes a statement within seconds. Read on from a copy.
            if(remote){var item=cue;closeRemote();replay(item);}
        }
        opened=true;readOn();return true;
    }
    function readOn(){if(cue["choices"]==null){until=System.getTimer()+30000;}}
    // Leaves the message waiting behind its three dots. A question must not reopen by itself.
    function closeMore(){
        if(!remote){clearCue();return;}
        var id=cue["id"];
        closeRemote();
        reopenId=null;reopenUntil=0;
        var left=readKey("inbox");
        if(left==null || !left["id"].equals(id)){return;}
        var n=readKey("count");
        if(n==null || n<2){saveKey("count",2);}
    }
    function replayEnded(seconds){
        return replaying && !opened && (seconds>=cue["expiresAt"] || readKey("watch")==null);
    }
    function expireCue(now,time){
        if(replayEnded(time) || (until>0 && now>=until) || (remote && (time>=cue["expiresAt"] || !currentQuestion()))){
            if(remote){closeRemote();}else{clearCue();}
        }
    }
    function replay(item){
        reset();cue=item;remote=false;replaying=true;shown=false;
        started=System.getTimer();until=started+8000;
        presentCue(cue);
    }
    function showInbox(manual){
        pending=false;recall=false;
        if(!syncEnabled() || cue!=null || linking){return;}
        var inbox=readKey("inbox");
        if(inbox==null){
            var saved=readKey("lastText");
            if(saved==null){return;}
            if(saved["expiresAt"]<=Time.now().value() || readKey("watch")==null){
                dropKey("lastText");return;
            }
            if(!manual){recall=true;return;}
            replay(saved);
            return;
        }
        if(inbox["expiresAt"]<=Time.now().value()){dropKey("inbox");return;}
        var count=readKey("count");
        if(manual && inbox["choices"]!=null){
            reopenId=inbox["id"];reopenUntil=Time.now().value()+45;
        }
        var resume=reopenId!=null && inbox["id"].equals(reopenId) && Time.now().value()<reopenUntil;
        if(!manual && !resume && inbox["choices"]!=null && count!=null && count>=2){pending=true;return;}
        if(!manual && until>System.getTimer()){return;}
        reset();until=0;cue=inbox;remote=true;started=System.getTimer();answered=-1;
        presentCue(cue);
        if(cue["choices"]==null){until=started+cue["durationSec"]*1000;}
    }
    function markShown(){
        if(!remote || viewId!=null){return;}
        viewId=uid();
        // Save the original expiry before a view receipt shortens the relay window.
        if(cue["choices"]==null && cue["text"]!=null){
            cue["view"]=viewId;
            saveKey("lastText",cue);
            saveKey("closedId",cue["id"]);
        }else{dropKey("lastText");}
        var n=readKey("count");
        if(n==null){n=0;}
        saveKey("count",n+1);
        wristTrace("shown",n+1);
        saveKey("open",[cue["id"],viewId]);
        queueEvent(cue["id"],"view",{"viewId"=>viewId,"state"=>"shown"});
        schedule();
    }
    function currentQuestion(){
        var cached=readKey("inbox");
        return cached!=null && cached["id"].equals(cue["id"]) && cached["expiresAt"]>Time.now().value();
    }
}
