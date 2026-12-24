import Toybox.Application;
import Toybox.Background;
import Toybox.Complications;
import Toybox.Cryptography;
import Toybox.Lang;
import Toybox.System;
import Toybox.Time;
import Toybox.WatchUi;

// How every character face talks with its wearer: long presses, pairing, hints, reading, waiting lines
// and sleep. A face says where things are, draws this state and acts. It adds no rule of its own, so a
// rule changed here changes on every face. See docs/interaction.md.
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

    // ---- What a face says about itself ----

    // The part of the face at a point: :header (date and time), :character, :footerArea or null.
    function zone(x,y){return null;}
    // 0 or 1 on a button, -2 on the character between them, -1 elsewhere.
    function hitChoice(x,y){return -1;}
    // The message on screen.
    function hitMore(x,y){return false;}
    // The small bubble that shows `words`.
    function hitWords(x,y){return false;}
    // The Garmin page behind the number drawn at this point, as a complication type.
    function metricAt(x,y){return null;}
    // Its own subclass of WristPlan, which turns names into what it draws.
    function newPerformance(){return new WristPlan();}
    // A held character does something at once. free: nothing waits, so there is room to move.
    function react(free){}
    // Something of its own in the lower numbers.
    function footerPress(){return false;}
    // The wearer picked an answer. selectedGesture() is what Muse planned for it.
    function onChosen(index){}
    // The wearer has read the line. A face may play it out, and has to call takeLine().
    function finishLine(x){takeLine();}
    // Playing something out that a long press must not interrupt.
    function busy(){return false;}
    // A step of the pairing begins: :invite, :guide, :code or :welcome. A face may pose for it.
    function onMoment(moment){}
    // Lines of a longer note that fit on one page.
    function pageRows(){return 6;}
    // Where the character is, as one of the looks in FACE, or null on a face that has none. The clock, the calendar, the
    // weather or Muse put it there. Never answer with a place that follows from heart rate, steps, sleep or energy.
    function shownLook(){return null;}
    // The screen is lit: start moving. It is dark or gone: stop every timer. See "Awake and asleep".
    function awake(){}
    function asleep(){}

    // ---- Words of its own ----

    // Fixed lines follow the language of the watch. Muse writes in its own.
    var said={},note="",noteUntil=0;
    function line(id){
        var s=said[id];
        if(s==null){s=WatchUi.loadResource(id);said[id]=s;}
        return s;
    }
    function msg(s){note=s;noteUntil=System.getTimer()+3200;}
    // A line the character says by itself, without a message from the assistant.
    function say(item,ms){
        clearCue();cue=item;started=System.getTimer();until=started+ms;
        WatchUi.requestUpdate();
    }
    // Such a line without choices is short: it goes in the small bubble and the time stays large.
    function aside(){return cue!=null && cue["id"]==null && cue["choices"]==null;}
    // A message from the assistant that offers no choices, fresh or read again.
    function plainLine(){return cue!=null && cue["id"]!=null && cue["text"]!=null && cue["choices"]==null;}
    // What the small bubble says: a line of the character's own, or how to pair until that is done or put off.
    var words=null;
    function hint(){
        if(busy()){return null;}
        if(aside()){return cue["text"];}
        if(cue==null && noteUntil>System.getTimer()){return note;}
        return needsPairing() && cue==null && !linking && !guiding?pairingHint():null;
    }
    function pairingHint(){
        if(awaitingPair()){
            // The code can be shown again only while it still works.
            var last=readKey("digits");
            return line(last!=null && Time.now().value()<last["expiresAt"]?Rez.Strings.SeeCode:Rez.Strings.Waiting);
        }
        if(codeEnded()){return line(Rez.Strings.Expired);}
        if(readKey("guide")!=null){return line(Rez.Strings.Ready);}
        if(readKey("later")!=null){return null;}
        var seen=readKey("wakes");
        return line(seen==null || seen<=5?Rez.Strings.Hey:Rez.Strings.StillHere);
    }
    // The time and the date as this watch is set to show them. "TUE 12/22", or "12/22 週二". The day names
    // share one string of seven equal parts.
    function clock(hour,min,is24){
        if(is24){return hour.format("%02d")+":"+min.format("%02d");}
        return (hour%12==0?12:hour%12).toString()+":"+min.format("%02d");
    }
    function clockAt(seconds){
        var t=Time.Gregorian.info(new Time.Moment(seconds),Time.FORMAT_SHORT);
        return clock(t.hour,t.min,System.getDeviceSettings().is24Hour);
    }
    function dateLine(date){
        var days=line(Rez.Strings.Days);var n=days.length()/7;var d=(date.day_of_week-1)*n;
        return Lang.format(line(Rez.Strings.Stamp),[days.substring(d,d+n),date.month,date.day]);
    }
    // How often the wearer answered a message and opened a longer one, and when they last did. It stays
    // on the watch. Three times retire the hint for that hold, and two weeks without any bring it back.
    var known=readKey("holds");
    function learn(kind){
        if(known==null){known=[0,0,0];}
        known[kind]++;known[2]=Time.now().value();saveKey("holds",known);
    }
    function tip(kind){return known==null || known[kind]<3 || Time.now().value()-known[2]>=1209600;}
    // The hint above the message on screen, or null. An open note has to be folded first.
    function holdHint(){
        if(opened){return tip(1)?line(leaf+1<leaves()?Rez.Strings.HoldNext:Rez.Strings.HoldClose):null;}
        if(cue==null || cue["text"]==null || aside()){return null;}
        if(cue["intro"]!=null){return answered<0?line(Rez.Strings.HoldReply):null;}
        if((plainLine() && !paged() || remote && cue["choices"]!=null) && tip(0)){return line(Rez.Strings.HoldReply);}
        return paged() && tip(1)?line(Rez.Strings.HoldNext):null;
    }

    // ---- Pairing ----

    var guiding=false,digits="",expireCode=0;
    function needsPairing(){return syncEnabled() && readKey("watch")==null;}
    function pairingPending(){
        var attempt=readKey("attempt");
        return needsPairing() && attempt!=null && attempt>Time.now().value();
    }
    // The last code is over without a pairing. The wearer already agreed, so skip the question.
    function codeEnded(){return needsPairing() && readKey("ownCode")!=null && !awaitingPair();}
    function askToPair(){
        say({"text"=>line(Rez.Strings.AskPair),"choices"=>[line(Rez.Strings.Sure),line(Rez.Strings.Later)],"intro"=>true,
            "replies"=>[null,line(Rez.Strings.LaterReply)],"reactions"=>["celebrate","leave"]},18000);
        onMoment(:invite);
    }
    function newCode(){
        var b=Cryptography.randomBytes(4);
        return ((((b[0]&127)<<24)|(b[1]<<16)|(b[2]<<8)|b[3])%1000000).format("%06d");
    }
    // The first time the phone comes first: Muse has to be set up before it can ask for a code, and a
    // code lasts ten minutes. The card with those steps waits as long as that takes.
    function beginPairing(){
        digits="";guiding=false;dropKey("guide");onMoment(:code);
        var now=Time.now().value();
        var last=readKey("digits");
        if(awaitingPair() && last!=null && now<last["expiresAt"]+360){
            // Muse may have used this code already. Keep it until the next round has settled it.
            if(now<last["expiresAt"]){linking=true;}
            else{say({"text"=>line(Rez.Strings.NotYet)},3500);}
            return;
        }
        // The relay ties a code to one device secret, so new digits need a new secret.
        var code=newCode();
        saveKey("device",uid());saveKey("ownCode",code);dropKey("later");
        saveKey("digits",{"code"=>code,"expiresAt"=>now+600});
        saveKey("attempt",now+650);linking=true;
        // Rounds are five minutes apart. Hold the first one for a minute, the time it takes to
        // pass the code on, so that it can already bring the pairing back.
        var first=now+60;
        var round=Background.getLastTemporalEventTime();
        if(round!=null && first<round.value()+300){first=round.value()+300;}
        try{Background.registerForTemporalEvent(new Time.Moment(first));}catch(e){schedule();}
    }
    // The background round drops a code the relay no longer accepts.
    function loadCode(){
        var info=readKey("digits");
        digits=info==null?"":info["code"];
        expireCode=info==null?0:info["expiresAt"];
    }
    // "123 456" while the code works, else null. Then the pairing card says Checking.
    function shownCode(){
        return digits.length()==6 && Time.now().value()<expireCode?digits.substring(0,3)+" "+digits.substring(3,6):null;
    }
    // Asked for in the phone settings. Drops the old credential and starts over with a new code.
    function pairAgain(){
        remote=false;clearCue();pending=false;recall=false;reopenId=null;performance=null;
        forgetPairing();beginPairing();
    }
    // Once per pairing, on the first look after the watch has its credential.
    function welcome(){
        if(!lit || readKey("joined")==null || readKey("watch")==null){return;}
        dropKey("joined");linking=false;noteUntil=0;
        say({"text"=>line(Rez.Strings.FoundMe)},4000);
        onMoment(:welcome);
    }

    // ---- Every long press ----

    function press(x,y){
        if(!lit){return false;}
        if(busy()){return true;}
        if(guiding){beginPairing();return changed();}
        var garmin=pageAt(x,y);
        if(garmin!=null){return openPage(garmin);}
        if(!syncEnabled()){return offlinePress(x,y);}
        if(linking){linking=false;return changed();}
        if(plainLine()){return pressLine(x,y);}
        if(cue!=null && cue["choices"]!=null){return pressQuestion(x,y);}
        if(cue!=null){return false;}
        var part=zone(x,y);
        if(needsPairing() && (part==:header || hint()!=null && hitWords(x,y))){return pressPairing(x,y);}
        // A line waits behind the three dots. Holding the character or anything above it opens the line.
        if(hasMore() && (part==:header || part==:character)){showInbox(true);return changed();}
        if(part==:footerArea){return footerPress();}
        return part==:character?characterPress():false; // Once paired, holding the time does nothing.
    }
    function changed(){WatchUi.requestUpdate();return true;}
    // The bubble leads through the pairing, never the character itself. The time still does after "later".
    function pressPairing(x,y){
        var bubble=hint()!=null && hitWords(x,y);
        if(awaitingPair() || codeEnded()){beginPairing();}
        else if(readKey("guide")==null){askToPair();}
        else if(bubble){beginPairing();}
        else{guiding=true;onMoment(:guide);}
        return changed();
    }
    // Holding a line without choices says it was read. A longer note opens first.
    function pressLine(x,y){
        if(!shown && !opened){return false;}
        if(opened){
            if(turnPage()){readOn();}else{finishLine(x);}
        }else if(hitMore(x,y)){
            if(!openMore()){learn(0);finishLine(x);}
        }else if(zone(x,y)==:character){return characterPress();} // The line stays for the rest of its time.
        else{return false;}
        return changed();
    }
    // A question takes one answer. Holding the question itself puts it off: it waits behind the dots.
    function pressQuestion(x,y){
        if(answered>=0 || !shown){return false;}
        if(opened){
            if(turnPage()){readOn();}else{closeMore();}
            return changed();
        }
        if(canOpen() && hitMore(x,y)){openMore();return changed();}
        // Where a choice and the question meet, the choice counts.
        var index=hitChoice(x,y);
        if(index==-1 && remote && hitMore(x,y)){closeMore();return changed();}
        if(index==-2 && remote){return characterPress();}
        var online=remote;
        if(index<0 || !choose(index)){return false;}
        if(online){learn(0);}
        else if(cue["intro"]!=null){
            if(index==0){clearCue();dropKey("later");saveKey("guide",true);guiding=true;onMoment(:guide);return changed();}
            saveKey("later",true);
        }
        noteUntil=0;
        onChosen(index);
        return changed();
    }
    // With sync off the character and its own things still work.
    function offlinePress(x,y){
        var part=zone(x,y);
        if(part==:footerArea){return footerPress();}
        if(part==:character){return characterPress();}
        if(part==null){return false;}
        msg(line(Rez.Strings.SyncPaused));return changed();
    }
    function characterPress(){
        var free=cue==null && !pending;
        recordGreeting(free);
        react(free);
        return changed();
    }
    // The numbers are hidden while there is something to read, to answer or to pair.
    function pageAt(x,y){return linking || guiding || busy() || (cue!=null && !aside())?null:metricAt(x,y);}
    // Not every watch has every page.
    function openPage(type){
        try{Complications.exitTo(new Complications.Id(type));}catch(e){return false;}
        return true;
    }

    // ---- Muse's lasting mood ----

    var performance=null,planAt=0,pet=0,holdKey=null;
    // The next of a row of reactions to a hold: Muse's own while its mood lasts, from the first one on,
    // else the ones the face brings.
    function nextHold(own){
        var set=null;var key=null;
        if(syncEnabled() && performance!=null && performance.active(Time.now().value())){
            set=performance.holds();
            if(set!=null){key=performance.plan["startedAt"];}
        }
        if(holdKey!=key){holdKey=key;pet=0;}
        if(set==null){set=own;}
        if(set==null || set.size()==0){return null;}
        pet=(pet+1)%set.size();
        return set[(pet+set.size()-1)%set.size()];
    }

    // ---- The longer note ----

    // The message itself is page one of a longer one.
    function paged(){return cue["more"] instanceof Lang.String && answered<0;}
    function fold(dc,s,f,width){
        if(page!=null){return;}
        leaf=0;page=wrap(dc,s,f,width,false);
        // Narrower lines carry a stray last word along.
        if(page.size()>1 && page[page.size()-1].length()<3){page=wrap(dc,s,f,width-32,true);}
    }
    // Pages share the lines evenly, so none is left with a single one.
    function leaves(){return page==null?1:(page.size()+pageRows()-1)/pageRows();}
    function perLeaf(){return (page.size()+leaves()-1)/leaves();}
    function onLeaf(){var left=page.size()-leaf*perLeaf();return left<perLeaf()?left:perLeaf();}
    function turnPage(){
        if(page==null || leaf+1>=leaves()){return false;}
        leaf++;return true;
    }
    function openMore(){
        if(!WristFace.openMore()){return false;}
        learn(1);return true;
    }

    // ---- A line that waits ----

    // The dots leave after the wearer has opened the line three times and let it go each time. An
    // opening counts once, when it is over. One the screen cut off within three seconds goes on.
    var tried=readKey("opens"),byHand=false,owed=false,dimmed=false,backUntil=0;
    function settle(){
        if(!owed || tried==null){return;}
        owed=false;tried[1]++;saveKey("opens",tried);
    }
    function showInbox(manual){
        if(cue==null && !linking){
            var now=Time.now().value();
            if(dimmed && now>=backUntil){dimmed=false;owed=false;}
            if(!dimmed){settle();retire();}
            else if(!manual && lit){
                var saved=readKey("lastText");
                if(saved!=null && tried!=null && saved["id"].equals(tried[0]) && saved["expiresAt"]>now && readKey("inbox")==null){
                    pending=false;recall=false;dimmed=false;byHand=true;replay(saved);return;
                }
            }
        }
        var had=cue;
        WristFace.showInbox(manual);
        if(cue==null || had!=null){return;}
        if(manual){
            if(tried==null || !tried[0].equals(cue["id"])){tried=[cue["id"],0];}
            backUntil=Time.now().value()+45;owed=true;byHand=true;
        }else{
            // A question opened by hand and cut off is back by itself.
            byHand=dimmed && tried!=null && tried[0].equals(cue["id"]);
        }
        dimmed=false;
    }
    function retire(){
        if(tried==null || tried[1]<3){return;}
        var id=tried[0];tried=null;dropKey("opens");
        var item=readKey("inbox");
        if(item!=null && id.equals(item["id"])){saveKey("closedId",id);dropKey("inbox");reopenId=null;reopenUntil=0;}
        item=readKey("lastText");
        if(item!=null && id.equals(item["id"])){dropKey("lastText");}
    }

    // ---- Awake and asleep ----

    // The watch may show a face while it saves power, and a timer started then ends the face. So the
    // faces do not answer these four calls themselves: they start in awake() and stop in asleep().
    var moving=false;
    function onShow(){
        traceVisibility(true);
        lit=!resting();
        if(lit){onExitSleep();}
        WatchUi.requestUpdate();
    }
    function onHide(){traceVisibility(false);onEnterSleep();}
    function onEnterSleep(){
        if(moving){rememberLook();}
        asleep();moving=false;
        endSession();WatchUi.requestUpdate();
    }
    function onExitSleep(){
        asleep();resumeSession();
        moving=true;awake();WatchUi.requestUpdate();
    }
    // What the wearer last saw, and when. The next round takes it along, so once in five minutes is enough.
    function rememberLook(){
        if(!syncEnabled() || readKey("watch")==null){return;}
        var look=shownLook(),last=readKey("look"),now=Time.now().value();
        if(look==null){if(last!=null){dropKey("look");}}
        else if(last==null || !look.equals(last[0]) || now-last[1]>=300 || now<last[1]){saveKey("look",[look,now]);}
    }
    // First in every onUpdate. A gap between updates is not sleep: only the watch says it saves power.
    function checkPower(){
        if(!lit){return;}
        if(!moving){if(resting()){onEnterSleep();}}
        else if(stalled && !resting()){asleep();awake();}
    }
    // Every timer of a face starts here. For a moment the watch may save power and not have said so.
    // The face then stands still, and moves again once the watch is awake.
    var stalled=false;
    function startTimer(timer,step,ms,again){
        stalled=false;
        try{timer.start(step,ms,again);}catch(e){stalled=true;}
    }
    // Older watches do not have the call.
    function resting(){return System has :getDisplayMode && System has :DISPLAY_MODE_HIGH_POWER && System.getDisplayMode()!=System.DISPLAY_MODE_HIGH_POWER;}
    // Sleep and hiding are distinct.
    function traceVisibility(visible){
        wristTrace(visible?"show":"hide",0);
        said={}; // The language may have changed.
    }
    // Before anything moves. The pairing screen returns until the attempt ends.
    function resumeSession(){
        performance=null;lit=true;
        if(pairingPending()){linking=true;}
        takeNext();
        if(syncOverdue()){schedule();}
        welcome();
        if(needsPairing()){var seen=readKey("wakes");saveKey("wakes",seen==null?1:seen+1);}
    }
    // The watch decides when the screen dims, and a hold does not put that off. A line opened just before
    // comes back on the next raise, and one cut off at once was not let go by the wearer.
    function endSession(){
        if(cue!=null && lit && byHand){
            dimmed=true;
            if(System.getTimer()-started>=3000){settle();}
        }
        byHand=false;lit=false;linking=false;guiding=false;
        if(remote){closeRemote();}
        clearCue();
    }

    // ---- Called by the view and the app ----

    // In every onUpdate while the screen is lit, before drawing.
    function updateSession(now,time){
        expireCue(now,time);
        if(linking && readKey("watch")!=null){linking=false;}
        // A transport receipt says nothing about the character's mood.
        if(readKey("replyReceipt")!=null){dropKey("replyReceipt");}
        if(syncEnabled() && (performance==null || now>=planAt)){
            if(performance==null){performance=newPerformance();}
            performance.refresh();planAt=now+1000;
        }
        if(!busy()){showInbox(false);}
        if(linking){loadCode();}
        words=hint();
    }
    // Last in every onUpdate that drew the cue.
    function drewCue(){if(cue!=null){shown=true;markShown();}}
    // From onBackgroundData.
    function receive(data){
        if(data==null){return;}
        performance=null;
        if(data.equals("linked") && linking){linking=false;msg(line(Rez.Strings.Linked));}
        if(data.equals("offline") && linking){msg(line(Rez.Strings.CheckPhone));}
        welcome();
    }
    // From onSettingsChanged.
    function applySettings(){
        clearDisabledGreeting();
        // A one-time switch: it turns itself off so the phone shows it ready for the next use.
        // With sync off it stays on and works once sync is back.
        if(syncEnabled() && Application.Properties.getValue("winkPairAgain")==true){
            Application.Properties.setValue("winkPairAgain",false);
            pairAgain();return;
        }
        if(!syncEnabled()){
            if(remote && viewId!=null){saveKey("open",[cue["id"],viewId]);}
            clearCue();performance=null;pending=false;recall=false;linking=false;guiding=false;reopenId=null;noteUntil=0;
        }else{
            var old=readKey("open");
            if(old!=null && !remote){queueEvent(old[0],"view",{"viewId"=>old[1],"state"=>"hidden"});closeOpen();}
            if(readKey("watch")!=null || readKey("attempt")!=null){schedule();}
        }
    }
    // Rounds run every 5 minutes. A missing timer or three missed rounds means the timer was lost. The
    // first round of a pairing is late on purpose, and a wake must not bring it forward.
    function syncOverdue(){
        if(!syncEnabled() || (readKey("watch")==null && !awaitingPair())){return false;}
        var next=Background.getTemporalEventRegisteredTime();
        if(needsPairing() && next instanceof Time.Moment && next.value()>Time.now().value()){return false;}
        var last=Background.getLastTemporalEventTime();
        return next==null || (last!=null && Time.now().value()-last.value()>900);
    }
}
