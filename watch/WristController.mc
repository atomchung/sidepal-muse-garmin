import Toybox.Background;
import Toybox.WatchUi;
import Toybox.System;
import Toybox.Time;

// Wrist Core input dispatch. Views own geometry and character reactions.
function clearDisabledGreeting(){if(!greetEnabled()){dropKey("greetAt");}}
class WristController extends WristFace {
    var lit=true;
    function initialize(){
        WristFace.initialize();
        wristTrace("init",syncEnabled()?1:0);
        clearDisabledGreeting();
        if(!syncEnabled()){return;}
        var old=readKey("open");
        if(old!=null){queueEvent(old[0],"view",{"viewId"=>old[1],"state"=>"hidden"});closeOpen();}
        if(readKey("watch")!=null || awaitingPair()){schedule();}
    }
    // Host views forward onShow/onHide here. Sleep and hiding are distinct.
    function traceVisibility(visible){wristTrace(visible?"show":"hide",0);}
    function msg(s){}
    function hitChoice(x,y){return -1;}
    function hitInbox(x,y){return false;}
    function hitMore(x,y){return false;}
    function turnPage(){return false;}
    function zone(x,y){return null;}
    function allowOfflineDemo(){return false;}
    function offlinePress(x,y){return false;}
    function footerPress(){return false;}
    function previewPress(){return false;}
    function beforePair(){}
    function onChosen(index,online){}
    function middlePress(){return false;}
    function onDelivery(){}
    function idleReaction(){}
    function linkedNote(){return "Linked";}
    function localPrompt(){return null;}
    function endSession(){
        lit=false;linking=false;
        if(remote){closeRemote();}
        if(cue!=null || answered>=0){clearCue();}
    }
    function needsPairing(){return syncEnabled() && readKey("watch")==null;}
    function pairingPending(){
        var attempt=readKey("attempt");
        return needsPairing() && attempt!=null && attempt>Time.now().value();
    }
    // Call on every wake. The pairing screen returns until the attempt ends, with or without a code.
    function resumeSession(){
        if(pairingPending()){linking=true;}
        takeNext();
        if(syncOverdue()){schedule();}
    }
    // Rounds run every 5 minutes. A missing timer or three missed rounds means the timer was lost.
    function syncOverdue(){
        if(!syncEnabled() || (readKey("watch")==null && !awaitingPair())){return false;}
        var last=Background.getLastTemporalEventTime();
        return Background.getTemporalEventRegisteredTime()==null
            || (last!=null && Time.now().value()-last.value()>900);
    }
    function updateSession(now,time){
        expireCue(now,time);
        if(linking && readKey("watch")!=null){linking=false;}
        showInbox(false);
    }
    function receive(data){
        if(data==null){return;}
        onDelivery();
        if(data.equals("linked") && linking){linking=false;msg("Linked");}
        if(data.equals("offline") && linking){msg("Check phone");}
    }
    function press(x,y){
        if(!lit){return false;}
        if(!syncEnabled() && !allowOfflineDemo()){return offlinePress(x,y);}
        if(linking){linking=false;WatchUi.requestUpdate();return true;}
        if(opened){if(turnPage()){readOn();}else{closeMore();}WatchUi.requestUpdate();return true;}
        if(canOpen() && hitMore(x,y)){openMore();WatchUi.requestUpdate();return true;}
        if(cue!=null && cue["choices"]!=null){
            if(answered>=0){return false;}
            var index=hitChoice(x,y);
            if(!shown){return false;}
            // Holding the question itself puts it off. It waits behind the three dots.
            if(index==-1 && remote && hitMore(x,y)){closeMore();WatchUi.requestUpdate();return true;}
            if(index<0){return index==-2 && remote && middlePress();}
            var online=remote;
            if(!choose(index)){return false;}
            onChosen(index,online);
        }else if(hasMore() && hitInbox(x,y)){
            showInbox(true);
        }else if(zone(x,y)==:footerArea && cue==null){
            return footerPress();
        }else if(zone(x,y)==:header && cue==null){if(!syncEnabled()){return previewPress();}
            if(readKey("watch")!=null){msg(linkedNote());schedule();}
            else{beginPairing();}
        }else if(zone(x,y)==:character && cue==null){
            return characterPress();
        }else{return false;}
        WatchUi.requestUpdate();return true;
    }
    function beginPairing(){
        beforePair();
        if(readKey("device")==null){saveKey("device",uid());}
        // A code about to run out would be replaced during this attempt, which ends it.
        var last=readKey("digits");
        if(last!=null && last["expiresAt"]<Time.now().value()+60){dropKey("digits");}
        linking=true;saveKey("attempt",Time.now().value()+650);schedule();
    }
    // Asked for in the phone settings. Drops the old credential and waits for a new code.
    function pairAgain(){
        remote=false;clearCue();pending=false;recall=false;reopenId=null;
        forgetPairing();beginPairing();
    }
    function characterPress(){
        if(pending){showInbox(true);}
        if(cue!=null){WatchUi.requestUpdate();return true;}
        if(readKey("watch")!=null){
            started=System.getTimer();until=started+2900;idleReaction();
            recordGreeting(true);if(!greetEnabled()){msg("No new message");}schedule();WatchUi.requestUpdate();return true;
        }
        return startLocal();
    }
    function startLocal(){
        var item=localPrompt();
        if(item==null){return false;}
        started=System.getTimer();answered=-1;shown=false;
        cue=item;until=started+18000;
        WatchUi.requestUpdate();return true;
    }
}
