// Identical FR570 cases for both watch faces. No HTTP requests or live storage.
import Toybox.Test;
import Toybox.Time;
function setupDelivery(){
    saveKey("watch","local");saveKey("events",[]);dropKey("replyTiming");
    dropKey("inbox");dropKey("next");dropKey("open");dropKey("closedId");dropKey("lastText");
    dropKey("greetAt");dropKey("replyReceipt");dropKey("look");dropKey("refused");
    dropKey("acked");dropKey("tries");dropKey("played");dropKey("syncedAt");dropKey("told");
    dropKey("seal"); // A pairing left in the simulator would refuse plain words.
}
(:test) function answerDuringFetch(logger){
    setupDelivery();
    var a=new Sync();a.pump();
    Test.assert(a.op.equals("get"));
    queueChoice("tap",0);
    var tapped=waiting()[0][3];
    a.received(200,{"interaction"=>{"id"=>"tap","expiresAt"=>Time.now().value()+100}});
    Test.assert(a.op.equals("choice") && a.sent[2].size()==1 && readKey("inbox")==null);
    a.received(200,{"id"=>"tap","choiceIndex"=>0,"answeredAt"=>tapped+2});
    var t=readKey("replyTiming");
    return t[0]==tapped && t[1]==tapped+2 && t[3]==200 && waiting().size()==0;
}
(:test) function answerAfterViewFailure(logger){
    setupDelivery();queueEvent("tap","view",{"viewId"=>"v","state"=>"shown"});
    var a=new Sync();a.pump();queueChoice("tap",1);a.received(503,null);
    Test.assert(a.op.equals("choice") && a.sent[2]["choiceIndex"]==1);
    a.received(503,null);
    Test.assert(waiting().size()==2 && readKey("replyTiming")==null);
    var b=new Sync();b.pump();b.received(200,{"id"=>"tap","choiceIndex"=>1,"answeredAt"=>123});
    // The answer is in. The display is reported next.
    Test.assert(waiting().size()==1 && readKey("replyTiming")[1]==123 && b.op.equals("view"));
    b.received(200,{"id"=>"tap"});
    return waiting().size()==0;
}
(:test) function answerAtLimit(logger){
    setupDelivery();var a=new Sync();a.pump();a.ran=5;
    queueChoice("tap",1);a.received(200,{"interaction"=>{"id"=>"tap","expiresAt"=>Time.now().value()+100}});
    Test.assert(a.ran==5 && readKey("inbox")==null && waiting().size()==1);
    var b=new Sync();b.pump();b.received(410,null);
    return readKey("replyTiming")[1]==null && readKey("replyTiming")[3]==410;
}
function arrive(id,choices){
    var item={"id"=>id,"expiresAt"=>Time.now().value()+900,"durationSec"=>8,"text"=>"Text "+id,"expression"=>"smile","action"=>"idle"};
    if(choices){item["choices"]=["A","B"];}
    var a=new Sync();a.pump();
    while(!a.op.equals("get")){a.received(200,{"id"=>a.sent[0],"expiresAt"=>Time.now().value()+900,"choiceIndex"=>a.sent[2]["choiceIndex"],"answeredAt"=>9});}
    a.received(200,{"interaction"=>item});
}
// A newer message replaces the one before, but never while the wearer reads or answers it.
(:test) function newerMessage(logger){
    setupDelivery();
    arrive("one",true);saveKey("count",2);arrive("two",true);
    Test.assert(readKey("inbox")["id"].equals("two") && readKey("count")==0);
    var v=new WristFace();v.showInbox(false);v.shown=true;v.markShown();
    arrive("three",false);
    Test.assert(readKey("inbox")["id"].equals("two") && readKey("next")["id"].equals("three") && v.currentQuestion());
    // A tap on the question on screen still goes out. The new message waits for the next raise.
    Test.assert(v.choose(1) && readKey("inbox")==null);
    var a=new Sync();a.pump();
    Test.assert(a.op.equals("choice") && a.sent[0].equals("two"));
    v.clearCue();v.showInbox(false);
    Test.assert(v.cue==null);
    takeNext();v.showInbox(false);v.shown=true;
    Test.assert(v.cue["id"].equals("three") && readKey("next")==null);v.markShown();
    arrive("four",true);takeNext();
    Test.assert(readKey("inbox")["id"].equals("three"));
    v.closeRemote();takeNext();
    Test.assert(readKey("inbox")["id"].equals("four") && readKey("count")==0);
    // One that waited gives way to a newer one.
    saveKey("next",{"id"=>"old","expiresAt"=>Time.now().value()+900});arrive("five",true);takeNext();
    Test.assert(readKey("inbox")["id"].equals("five"));
    // One put away unread keeps its place until something newer comes.
    v.showInbox(false);v.shown=true;v.markShown();v.closeRemote();
    return readKey("inbox")["id"].equals("five") && readKey("count")==1;
}
(:test) function firstDisplayAfterAnswer(logger){
    setupDelivery();
    for(var i=0;i<2;i++){
        queueEvent("q","view",{"viewId"=>"v"+i,"state"=>"shown"});queueEvent("q","view",{"viewId"=>"v"+i,"state"=>"hidden"});
    }
    queueEvent("other","view",{"viewId"=>"w","state"=>"shown"});queueChoice("q",0);
    var a=new Sync();a.pump();a.received(200,{"id"=>"q","choiceIndex"=>0,"answeredAt"=>9});
    var left=waiting();
    Test.assert(left.size()==2 && a.op.equals("view") && a.sent[2]["viewId"].equals("v0") && a.sent[3]!=null);
    a.received(410,null);
    return a.sent[0].equals("other");
}
// Holding a line says that it was read. Only the end of its display carries that, and it does not come back.
(:test) function heldLine(logger){
    for(var i=0;i<2;i++){
        setupDelivery();arrive("line",false);
        var v=new WristFace();v.showInbox(false);v.shown=true;v.markShown();
        if(i==1){v.closeRemote();v.showInbox(true);Test.assert(v.replaying);} // On a second look.
        v.takeLine();
        var sent=waiting();
        Test.assert(sent.size()==2+i && sent[0].size()==4 && sent[1+i].size()==5);
        Test.assert(sent[1+i][2]["viewId"].equals(sent[0][2]["viewId"]) && sent[1+i][2]["state"].equals("hidden"));
        v.showInbox(false);
        Test.assert(v.cue==null && !v.hasMore() && readKey("lastText")==null && readKey("inbox")==null);
    }
    // One that only ends on its own is not reported as read.
    setupDelivery();arrive("line",false);
    var w=new WristFace();w.showInbox(false);w.shown=true;w.markShown();w.closeRemote();
    return waiting()[1].size()==4;
}
// One more event of a kind that needs no answer.
function displayed(id){queueEvent(id,"view",{"viewId"=>"v"+id,"state"=>"shown"});}
// Only the relay's own words end a pairing at once. A number alone may come from something in between.
(:test) function onlyTheRelayEndsAPairing(logger){
    var others=[[403,null],[403,{"error"=>"unauthorized"}],[401,{"message"=>"Log in"}],[401,{"error"=>"login_required"}],[401,null]];
    for(var i=0;i<others.size();i++){
        setupDelivery();queueChoice("q",1);dropKey("refused");
        var a=new Sync();a.pump();a.received(others[i][0],others[i][1]);
        Test.assert(readKey("watch")!=null && waiting().size()==1);
    }
    // The same number again and again, for an hour, without a good reply.
    var b=new Sync();b.pump();b.received(401,null);
    Test.assert(readKey("watch")!=null);
    saveKey("refused",[Time.now().value()-3600,1]);
    b=new Sync();b.pump();b.received(401,null);
    Test.assert(readKey("watch")!=null);
    b=new Sync();b.pump();b.received(401,null);
    Test.assert(readKey("watch")==null && readKey("refused")==null);
    // A good reply starts the hour over.
    setupDelivery();saveKey("refused",[Time.now().value()-7200,9]);
    b=new Sync();b.pump();b.received(200,{"interaction"=>null});
    Test.assert(readKey("refused")==null);
    b=new Sync();b.pump();b.received(401,null);
    Test.assert(readKey("watch")!=null);
    b=new Sync();b.pump();b.received(401,{"error"=>"unauthorized"});
    return readKey("watch")==null;
}
// What the relay will never take does not hold up the rest. What it may take later stays.
(:test) function refusedEventMakesRoom(logger){
    var never=[400,404,409,410,413,422];
    for(var i=0;i<never.size();i++){
        setupDelivery();displayed("a");
        var a=new Sync();a.pump();a.received(never[i],i%2==0?null:{"error"=>"invalid_view_event"});
        Test.assert(a.op.equals("get") && waiting().size()==0);
        setupDelivery();queueChoice("q",0);
        a=new Sync();a.pump();a.received(never[i],null);
        Test.assert(a.op.equals("get") && waiting().size()==0 && readKey("closedId").equals("q"));
    }
    var later=[[403,null],[408,null],[429,{"error"=>"slow_down"}],[500,null],[503,null],[-104,null],[404,{"message"=>"Application not found"}]];
    for(var j=0;j<later.size();j++){
        setupDelivery();queueChoice("q",0);
        var b=new Sync();b.pump();b.received(later[j][0],later[j][1]);
        Test.assert(b.op.equals("choice") && b.ran==1 && waiting().size()==1 && readKey("closedId")==null);
    }
    return true;
}
// Back in reach after hours: the answer goes first, and the new message still comes in the same round.
(:test) function newsAfterALongTimeAway(logger){
    setupDelivery();
    for(var i=0;i<40;i++){displayed("m"+i);if(i==2){queueChoice("q",1);}}
    var q=waiting();var answers=0;
    for(var j=0;j<q.size();j++){if(q[j][1].equals("choice")){answers++;}}
    Test.assert(q.size()==12 && answers==1 && q[11][0].equals("m39"));
    var a=new Sync();a.pump();
    Test.assert(a.op.equals("choice"));
    a.received(200,{"id"=>"q","choiceIndex"=>1,"answeredAt"=>9});
    while(a.op.equals("view")){a.received(200,{"id"=>a.sent[0]});}
    Test.assert(a.op.equals("get") && a.ran==5);
    // The relay has not heard yet that this line was on screen. It does not come back as a new one.
    a.received(200,{"interaction"=>{"id"=>"m39","expiresAt"=>Time.now().value()+900,"text"=>"Old","durationSec"=>8}});
    Test.assert(readKey("inbox")==null);
    // Without an answer there is room for one more after the message.
    a=new Sync();a.pump();
    for(var k=0;k<3;k++){Test.assert(a.op.equals("view"));a.received(200,{"id"=>a.sent[0]});}
    Test.assert(a.op.equals("get"));
    a.received(200,{"interaction"=>{"id"=>"new","expiresAt"=>Time.now().value()+900,"text"=>"New","durationSec"=>8}});
    Test.assert(readKey("inbox")["id"].equals("new") && a.op.equals("view") && a.ran==5);
    a.received(200,{"id"=>a.sent[0]});
    return a.ran==5;
}
// The relay keeps a greeting for a day, and so does a watch that is out of reach.
(:test) function greetingWaitsADay(logger){
    var ages=[7200,86000,86400];
    for(var i=0;i<ages.size();i++){
        setupDelivery();Toybox.Application.Properties.setValue("winkGreet",true);
        saveKey("greetAt",Time.now().value()-ages[i]);
        var a=new Sync();a.pump();a.received(200,{"interaction"=>null,"intentRevision"=>0});
        Test.assert(a.op.equals("greet")==(ages[i]<86400));
        Test.assert((readKey("greetAt")!=null)==(ages[i]<86400));
    }
    dropKey("greetAt");
    return true;
}
// The face adds to its list while the background round works. Neither may write what the other one writes.
(:test) function answerSurvivesTheRound(logger){
    setupDelivery();displayed("a");displayed("b");
    var before=readKey("events").size();
    var a=new Sync();a.pump();
    // The face has read its list, the round ends one event, and the face saves what it had read.
    var stale=readKey("events");
    a.received(200,{"id"=>"a"});
    Test.assert(readKey("events").size()==before && waiting().size()==1);
    stale.add(["q","choice",{"choiceIndex"=>1},Time.now().value()]);saveKey("events",stale);
    Test.assert(waiting().size()==2 && a.pendingChoice());
    a.received(200,{"id"=>"b"});
    Test.assert(a.op.equals("choice"));
    a.received(200,{"id"=>"q","choiceIndex"=>1,"answeredAt"=>9});
    Test.assert(waiting().size()==0);
    // The next event clears what is through, and the marks go with it.
    displayed("c");
    Test.assert(readKey("events").size()==1);
    a=new Sync();a.pump();a.received(200,{"id"=>"c"});
    Test.assert(readKey("acked").size()==1);
    // Reading a line again is news, even though the end of its display is through.
    setupDelivery();queueEvent("l","view",{"viewId"=>"v","state"=>"hidden"});
    a=new Sync();a.pump();a.received(200,{"id"=>"l"});queueRead("l","v");
    return waiting().size()==1;
}
// What a round tells about the wearer: the counts of today, and how many rounds failed before it.
(:test) function roundTellsThePlay(logger){
    setupDelivery();
    var a=new Sync();
    Test.assert(a.playedToday().equals("") && a.missed().equals("&missed=0"));
    countPlay(0,null);countPlay(0,null);countPlay(1,null);countPlay(2,null);countPlay(0,"crab");countPlay(0,"crab");countPlay(0,"whale");
    var s=a.playedToday();
    Test.assert(s.find("&played=2.1.1&playedAt=")==0 && s.find("&saw=crab.whale")!=null);
    // Yesterday is over.
    var day=readKey("played");day[4]=Time.today().value()-1;saveKey("played",day);
    Test.assert(a.playedToday().find("played")==null);
    countPlay(1,null);
    Test.assert(a.playedToday().find("&played=0.1.0&")!=null && a.playedToday().find("saw")==null);
    saveKey("tries",4);
    Test.assert(a.missed().equals("&missed=3"));
    a.pump();a.received(200,{"interaction"=>null});
    return readKey("tries")==null;
}
