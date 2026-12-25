// The same wearer in front of every face. Each face runs these against its own view, with its own places
// to hold, and draws every state on the way. tests/Face.mc of the face supplies:
//   newFace()    its view
//   spot(name)   a point to hold: :character :header :left :right :middle :message :words
import Toybox.Application;
import Toybox.Graphics;
import Toybox.Lang;
import Toybox.System;
import Toybox.Test;
import Toybox.Time;

// A watch shows one face at a time and has few timers and little room for pictures.
var lastFace=null,screen=null;
class Wearer {
    var v,dc;
    function initialize(paired){
        if(lastFace!=null){lastFace.onHide();lastFace=null;}
        setupDelivery();
        var keys=["wakes","holds","opens","performance","count","joined","attempt","digits","ownCode","device"];
        for(var i=0;i<keys.size();i++){dropKey(keys[i]);}
        Application.Properties.setValue("winkSync",true);
        Application.Properties.setValue("winkGreet",true);
        if(!paired){dropKey("watch");}
        var size=System.getDeviceSettings();
        if(screen==null){screen=Graphics.createBufferedBitmap({:width=>size.screenWidth,:height=>size.screenHeight});}
        dc=screen.get().getDc();
        v=newFace();lastFace=v;v.onLayout(dc);raise();
    }
    function raise(){v.onExitSleep();see();}
    function lower(){v.onEnterSleep();see();}
    function see(){v.onUpdate(dc);v.onUpdate(dc);}
    function hold(name){
        var at=spot(name);
        var done=v.press(at[0],at[1]);
        see();return done;
    }
    // As if the wearer had been looking for this long.
    function wait(ms){v.started-=ms;if(v.until>0){v.until-=ms;}if(v.nextAt>0){v.nextAt-=ms;}see();}
    // Raises that end without a hold, until a line no longer shows by itself.
    function letGo(){for(var i=0;i<2;i++){wait(4000);lower();raise();}}
    // Lets whatever the character is playing out come to its end.
    function rest(){for(var i=0;i<8 && (v.busy() || v.cue==null && (v.until>0 || v.nextAt>System.getTimer()));i++){wait(4000);}}
    function send(id,extra){
        var item={"id"=>id,"expiresAt"=>Time.now().value()+900,"durationSec"=>8,"text"=>"Hello","expression"=>"smile","action"=>"idle"};
        var names=extra.keys();
        for(var i=0;i<names.size();i++){item[names[i]]=extra[names[i]];}
        newInbox(item);see();
    }
    function asks(id){send(id,{"choices"=>["Yes","No"]});}
    function answers(){
        var n=0;var q=waiting();
        for(var i=0;q!=null && i<q.size();i++){if(q[i][1].equals("choice")){n++;}}
        return n;
    }
    // Displays that ended because the wearer had read the line.
    function reads(){
        var n=0;var q=waiting();
        for(var i=0;q!=null && i<q.size();i++){if(q[i].size()==5){n++;}}
        return n;
    }
}
function says(w,id){return w.v.words!=null && w.v.words.equals(w.v.line(id));}

(:test) function sharedLineIsRead(logger){
    var w=new Wearer(true);
    w.send("a",{});
    Test.assert(w.v.plainLine() && w.v.shown && w.v.holdHint().equals(w.v.line(Rez.Strings.HoldReply)));
    // Holding the character is only play. The line stays and nothing is sent about it.
    Test.assert(w.hold(:character) && w.v.plainLine() && w.reads()==0 && readKey("greetAt")==null);
    Test.assert(w.hold(:message) && w.reads()==1 && w.answers()==0);
    w.rest();
    Test.assert(w.v.cue==null && !w.v.hasMore() && readKey("inbox")==null && readKey("lastText")==null);
    // Not held on two raises, it waits behind the dots, and holding the character opens it.
    w.send("b",{});w.letGo();
    Test.assert(w.v.cue==null && w.v.hasMore() && w.reads()==1);
    Test.assert(w.hold(:character) && w.v.plainLine() && w.hold(:message) && w.reads()==2);
    w.rest();
    return !w.v.hasMore();
}
// A line leaves by itself and shows on two raises, one time on each.
(:test) function sharedLineLeaves(logger){
    var w=new Wearer(true);
    w.send("a",{});
    // The first display has been reported meanwhile, and the relay has closed the line.
    dropKey("inbox");
    for(var i=0;i<2;i++){
        w.wait(9000);
        Test.assert(w.v.plainLine() && !w.v.hasMore());
        w.wait(1500);
        Test.assert(w.v.cue==null && w.v.hasMore());
        w.wait(60000);
        Test.assert(w.v.cue==null && w.v.hasMore());
        w.lower();w.raise();
    }
    Test.assert(w.v.cue==null && w.v.hasMore() && w.reads()==0);
    // Only the first display goes to the relay.
    Test.assert(waiting().size()==2);
    // Opened by hand it leaves as well, and so does every page of a longer one.
    Test.assert(w.hold(:character) && w.v.plainLine());
    w.wait(11000);
    Test.assert(w.v.cue==null && w.v.hasMore());
    w=new Wearer(true);w.send("m",{"more"=>"One more thing."});
    Test.assert(w.hold(:message) && w.v.opened);
    w.wait(29000);Test.assert(w.v.opened);
    w.wait(2000);Test.assert(w.v.cue==null && w.v.hasMore());
    // A screen that lights up for a moment does not use up a turn.
    w=new Wearer(true);w.send("s",{});
    for(var k=0;k<5;k++){Test.assert(w.v.plainLine());w.wait(1000);w.lower();w.raise();}
    for(var n=0;n<2;n++){Test.assert(w.v.plainLine());w.wait(4000);w.lower();w.raise();}
    Test.assert(w.v.cue==null && w.v.hasMore());
    // Held on the second raise, it does not come back.
    w=new Wearer(true);w.send("b",{});w.wait(4000);w.lower();w.raise();
    Test.assert(w.v.plainLine() && w.hold(:message) && w.reads()==1);
    w.rest();w.lower();w.raise();
    Test.assert(w.v.cue==null && !w.v.hasMore());
    // A newer line takes its place and starts from nothing.
    w.send("c",{});w.letGo();w.send("d",{"text"=>"New"});
    for(var j=0;j<2;j++){Test.assert(w.v.plainLine() && w.v.displayText().equals("New"));w.wait(4000);w.lower();w.raise();}
    Test.assert(w.v.cue==null && w.v.hasMore());
    // Nothing outlives its time.
    w=new Wearer(true);w.send("e",{});w.lower();
    var old=readKey("lastText");old["expiresAt"]=Time.now().value();saveKey("lastText",old);
    w.raise();
    Test.assert(w.v.cue==null && !w.v.hasMore());
    // A short act without words ends by itself.
    w=new Wearer(true);w.send("f",{"text"=>null});w.wait(9000);
    return w.v.cue==null && !w.v.hasMore();
}
// What came in the meantime follows as soon as the wearer is done with the message on screen.
(:test) function sharedNextFollows(logger){
    for(var kind=0;kind<4;kind++){
        var w=new Wearer(true);
        // A line on its first display, a line on its second, a question that is answered, a question put off.
        if(kind<2){w.send("a",{});}else{w.asks("a");}
        if(kind==1){w.lower();w.raise();}
        arrive("b",kind==1);
        w.see();
        // Nothing takes the place of what is being read.
        Test.assert(w.v.cue["id"].equals("a"));
        Test.assert(w.hold(kind==2?:left:(:message)));
        // The reaction comes first.
        Test.assert(w.v.cue==null || w.v.cue["id"].equals("a"));
        w.rest();w.wait(6000);w.rest();
        Test.assert(w.v.cue!=null && w.v.cue["id"].equals("b") && w.v.shown && readKey("next")==null);
        Test.assert(w.answers()==(kind==2?1:0) && w.reads()==(kind<2?1:0));
        // The second one is a message like any other.
        Test.assert(w.hold(kind==1?:right:(:message)));
        w.rest();w.wait(6000);w.rest();
        Test.assert(w.v.cue==null && !w.v.hasMore());
    }
    // Left alone, the first one leaves by itself and the other follows.
    var x=new Wearer(true);x.send("a",{});arrive("b",false);x.wait(9000);
    Test.assert(x.v.cue["id"].equals("a"));
    x.wait(1500);x.see();
    Test.assert(x.v.cue["id"].equals("b"));
    // One that comes after a hold and is cut off at once has not used up a raise.
    x=new Wearer(true);x.send("a",{});arrive("b",false);x.hold(:message);x.rest();x.wait(6000);x.rest();
    Test.assert(x.v.cue["id"].equals("b"));
    for(var i=0;i<4;i++){x.lower();x.raise();}
    return x.v.cue!=null && x.v.cue["id"].equals("b");
}
(:test) function sharedQuestionTakesOneAnswer(logger){
    for(var side=0;side<2;side++){
        var w=new Wearer(true);
        w.asks("q");
        // Between the choices is the character, which never answers.
        w.hold(:middle);
        Test.assert(w.v.cue!=null && w.v.answered<0 && w.answers()==0);
        // The answer is final and waits for the relay at once. No other hold changes it.
        Test.assert(w.hold([:left,:right][side]) && w.v.answered==side && w.answers()==1);
        w.hold([:right,:left][side]);w.hold(:message);
        Test.assert(w.v.answered==side && w.answers()==1);
        w.wait(6000);w.rest();
        Test.assert(w.v.cue==null && !w.v.hasMore() && readKey("inbox")==null);
        var events=waiting();
        for(var i=0;i<events.size();i++){if(events[i][1].equals("choice")){Test.assert(events[i][2]["choiceIndex"]==side);}}
    }
    return true;
}
(:test) function sharedQuestionWaits(logger){
    var w=new Wearer(true);
    w.asks("q");
    // Holding the question puts it off. It does not come back by itself.
    Test.assert(w.hold(:message) && w.v.cue==null && w.v.hasMore() && w.answers()==0);
    w.lower();w.raise();
    Test.assert(w.v.cue==null && w.v.hasMore());
    Test.assert(w.hold(:header) && w.v.cue!=null && w.hold(:right) && w.v.answered==1 && w.answers()==1);
    return true;
}
// Nobody has to answer. A question folds by itself, on every raise and on every page, and can be answered later.
(:test) function sharedQuestionLeaves(logger){
    var w=new Wearer(true);w.asks("q");
    for(var i=0;i<2;i++){
        w.wait(19000);
        Test.assert(w.v.cue!=null && !w.v.hasMore());
        w.wait(1500);
        Test.assert(w.v.cue==null && w.v.hasMore());
        w.wait(60000);
        Test.assert(w.v.cue==null && w.v.hasMore() && w.answers()==0);
        w.lower();w.raise();
    }
    Test.assert(w.v.cue==null && w.v.hasMore());
    // Opened by hand it leaves as well and does not open again by itself.
    Test.assert(w.hold(:character) && w.v.cue!=null);
    w.wait(21000);
    Test.assert(w.v.cue==null && w.v.hasMore());
    w.lower();w.raise();
    Test.assert(w.v.cue==null && w.v.hasMore());
    Test.assert(w.hold(:character) && w.hold(:left) && w.answers()==1);
    w=new Wearer(true);w.send("m",{"more"=>"One more thing.","choices"=>["Yes","No"]});
    Test.assert(w.hold(:message) && w.v.opened);
    w.wait(31000);
    Test.assert(w.v.cue==null && w.v.hasMore());
    // A new question does not wait for the next raise.
    w=new Wearer(true);w.asks("a");w.wait(21000);w.asks("b");
    return w.v.cue!=null && w.v.cue["id"].equals("b");
}
// The touch areas of a message and of a choice may meet. A finger there means the choice.
(:test) function sharedChoiceComesFirst(logger){
    for(var side=0;side<2;side++){
        var x=spot([:left,:right][side])[0];
        var w=new Wearer(true);w.asks("q");
        var y=150;while(w.v.hitChoice(x,y)!=side){y++;Test.assert(y<=spot(:left)[1]);} // The top edge of the choice.
        Test.assert(w.v.press(x,y) && w.v.answered==side && w.answers()==1);
    }
    return true;
}
(:test) function sharedPages(logger){
    var more="Three things. First, tell him you got it and that it comes at ten tomorrow. Second, send the file from yesterday and leave the title alone. Third, keep Friday free, he is out all day.";
    for(var kind=0;kind<2;kind++){
        var w=new Wearer(true);
        w.send("m",kind==0?{"more"=>more}:{"more"=>more,"choices"=>["Yes","No"]});
        Test.assert(w.v.holdHint()!=null && w.hold(:message) && w.v.opened && w.reads()==0);
        var pages=w.v.leaves();
        Test.assert(pages>=1 && pages<=3 && w.v.onLeaf()<=w.v.pageRows());
        // Every page has its own half minute.
        for(var i=1;i<pages;i++){w.wait(20000);Test.assert(w.hold(:message) && w.v.opened && w.v.leaf==i);}
        w.wait(20000);
        // After the last page a line has been read, and a question waits to be answered.
        Test.assert(w.hold(:message) && !w.v.opened && w.reads()==(kind==0?1:0) && w.answers()==0);
        w.rest();
        Test.assert(w.v.cue==null && w.v.hasMore()==(kind==1));
        if(kind==1){Test.assert(w.hold(:character) && w.hold(:left) && w.answers()==1);}
    }
    return true;
}
// Whatever arrives, only two choices are a question.
(:test) function sharedTwoChoicesOrNone(logger){
    var sets=[["OK"],[],["A","B","C"],"OK",["A","A"],[null,"A"]];
    for(var i=0;i<sets.size();i++){
        var w=new Wearer(true);
        w.send("x",{"choices"=>sets[i]});
        Test.assert(w.v.plainLine());
        w.hold(:left);w.hold(:right);
        Test.assert(w.answers()==0);
        w=new Wearer(true);w.send("x",{"choices"=>sets[i]});
        Test.assert(w.hold(:message) && w.reads()==1 && w.answers()==0);
    }
    return true;
}
(:test) function sharedThreeOpenings(logger){
    var w=new Wearer(true);
    w.asks("q");w.hold(:message);
    for(var i=0;i<3;i++){
        Test.assert(w.v.hasMore() && w.hold(:character) && w.v.cue!=null);
        Test.assert(w.hold(:message) && w.v.cue==null);
    }
    w.rest();
    // Three times opened and let go: it leaves, without an answer in the wearer's name.
    Test.assert(!w.v.hasMore() && readKey("inbox")==null && readKey("closedId").equals("q") && w.answers()==0);
    // A new one starts from nothing.
    w.send("n",{});
    return w.v.plainLine();
}
(:test) function sharedDimming(logger){
    var w=new Wearer(true);
    w.send("a",{});w.letGo();
    Test.assert(w.hold(:character) && w.v.plainLine());
    // The screen went dark right after. The next raise goes on with the line.
    w.lower();w.raise();
    Test.assert(w.v.plainLine() && w.v.displayText().equals("Hello"));
    return true;
}
// The screen goes dark over an open note. The next raise goes on with the same page.
(:test) function sharedNoteComesBack(logger){
    var more="Three things. First, tell him you got it and that it comes at ten tomorrow. Second, send the file from yesterday and leave the title alone. Third, keep Friday free, he is out all day.";
    for(var kind=0;kind<2;kind++){
        var w=new Wearer(true);
        w.send("m",kind==0?{"more"=>more}:{"more"=>more,"choices"=>["Yes","No"]});
        Test.assert(w.hold(:message) && w.v.opened);
        var last=w.v.leaves()-1;
        for(var i=0;i<last;i++){w.hold(:message);}
        w.lower();
        Test.assert(w.v.cue==null && w.reads()==0 && w.answers()==0);
        w.raise();
        Test.assert(w.v.cue!=null && w.v.opened && w.v.leaf==last);
        // Put away by the wearer, it stays away.
        w.hold(:message);w.rest();w.lower();w.raise();
        Test.assert(!w.v.opened && w.reads()==(kind==0?1:0));
    }
    // A question that the screen cut off at once has not used up its turn.
    var x=new Wearer(true);x.asks("q");
    for(var n=0;n<4;n++){x.wait(1000);x.lower();x.raise();Test.assert(x.v.cue!=null && x.v.answered<0);}
    // Something new takes the place of the note.
    x=new Wearer(true);x.send("m",{"more"=>more});x.hold(:message);x.lower();x.send("n",{});x.raise();
    return x.v.cue["id"].equals("n") && !x.v.opened;
}
// Holding the character counts, whatever it does then. Without a pairing, or with sync off, nothing is kept.
(:test) function sharedPlayCounts(logger){
    var w=new Wearer(true);
    w.hold(:character);w.rest();w.hold(:character);
    var day=readKey("played");
    Test.assert(day[0]==2 && day[1]==0 && day[2]==0 && day[3].size()==0);
    w=new Wearer(false);w.hold(:character);
    return readKey("played")==null;
}
// A phone out of reach is told where the wearer looks, and seldom by itself.
(:test) function sharedOutOfTouch(logger){
    var w=new Wearer(true),now=Time.now().value();
    saveKey("syncedAt",now-3000);w.lower();w.raise();
    Test.assert(!says(w,Rez.Strings.CheckPhone) && w.v.outOfTouch(2700));
    saveKey("syncedAt",now-8000);w.lower();w.raise();
    Test.assert(says(w,Rez.Strings.CheckPhone));
    w.lower();w.raise();w.v.noteUntil=0;w.lower();w.raise();
    Test.assert(!says(w,Rez.Strings.CheckPhone));
    // A pairing that got no answer says so on its card until a round gets through.
    w=new Wearer(false);w.hold(:words);
    Test.assert(w.v.linking && w.v.trouble()==null);
    w.v.receive("offline");w.see();
    Test.assert(w.v.trouble().equals(w.v.line(Rez.Strings.CheckPhone)));
    w.lower();w.raise();
    Test.assert(w.v.trouble()!=null);
    w.v.receive("pair");w.see();
    return w.v.trouble()==null;
}
// The dark screen may show that something waits.
(:test) function sharedUnread(logger){
    var w=new Wearer(true);
    Test.assert(!w.v.unread());
    w.asks("q");w.lower();
    Test.assert(w.v.unread());
    w.raise();w.hold(:left);w.lower();
    Test.assert(!w.v.unread());
    w=new Wearer(true);w.send("l",{});w.lower();
    Test.assert(w.v.unread());
    w.raise();w.hold(:message);w.rest();w.lower();
    return !w.v.unread();
}
(:test) function sharedPairing(logger){
    var w=new Wearer(false);
    Test.assert(w.v.needsPairing() && says(w,Rez.Strings.Hey));
    // The character is only for play. Holding what it says shows the code at once.
    Test.assert(w.hold(:character) && !w.v.linking && readKey("device")==null);
    w.rest();
    Test.assert(w.hold(:words) && w.v.cue==null && w.v.linking && w.v.shownCode().length()==7);
    var code=readKey("ownCode");
    // The screen dims while the wearer types it. The same code is there on the next raise.
    w.lower();Test.assert(!w.v.linking);
    w.raise();Test.assert(w.v.linking && w.v.shownCode()!=null && readKey("ownCode").equals(code));
    if(w.v.pairPage()!=null){w.hold(:character);} // The digits, after the QR code.
    w.hold(:character);
    Test.assert(!w.v.linking && says(w,Rez.Strings.SeeCode));
    // The same code comes back, also after the next raise.
    Test.assert(w.hold(:words) && w.v.linking && readKey("ownCode").equals(code));
    w.lower();w.raise();
    Test.assert(w.v.linking);
    // Muse has used it. The watch says so once, and from then on the time is only a time.
    var a=new Sync();a.pump();a.received(200,{"credential"=>"fresh"});
    w.v.receive("linked");w.see();
    Test.assert(!w.v.linking && !w.v.needsPairing() && says(w,Rez.Strings.FoundMe));
    w.wait(5000);
    // A character that walks may come to it. Nothing else happens.
    var at=spot(:header);var comes=w.v.zone(at[0],at[1])==:scene;
    Test.assert(w.v.words==null && w.hold(:header)==comes && w.v.cue==null && !w.v.linking);
    return true;
}
(:test) function sharedInvitationLeaves(logger){
    var w=new Wearer(false);
    saveKey("wakes",20);w.see();
    Test.assert(says(w,Rez.Strings.StillHere));
    // It no longer asks, and the time still leads there.
    saveKey("wakes",21);w.see();
    Test.assert(w.v.words==null && readKey("device")==null);
    Test.assert(w.hold(:header) && w.v.linking && w.v.shownCode()!=null);
    // A pairing that is lost invites again.
    forgetPairing();Test.assert(readKey("wakes")==null);
    // A code that ran out says so and goes straight to a new one.
    w=new Wearer(false);
    saveKey("device","d");saveKey("ownCode","123456");w.see();
    Test.assert(says(w,Rez.Strings.Expired) && w.hold(:words) && w.v.linking && !readKey("ownCode").equals("123456"));
    // Just after its ten minutes Muse may still have used it. After that the bubble says what a hold will do.
    w=new Wearer(false);
    var now=Time.now().value();
    saveKey("device","d");saveKey("ownCode","123456");saveKey("attempt",now-1);
    saveKey("digits",{"code"=>"123456","expiresAt"=>now-30});w.see();
    Test.assert(says(w,Rez.Strings.Waiting));
    saveKey("digits",{"code"=>"123456","expiresAt"=>now-361});w.see();
    Test.assert(says(w,Rez.Strings.Expired) && w.hold(:words) && w.v.linking && !readKey("ownCode").equals("123456"));
    return true;
}
(:test) function sharedGreeting(logger){
    var w=new Wearer(true);
    Test.assert(w.hold(:character) && readKey("greetAt")!=null && w.answers()==0 && w.reads()==0);
    // With sync off everything stays on the watch, and it says so.
    w=new Wearer(true);
    Application.Properties.setValue("winkSync",false);w.v.applySettings();w.see();
    Test.assert(w.hold(:character) && readKey("greetAt")==null && waiting().size()==0);
    w.rest();
    Test.assert(w.hold(:header) && says(w,Rez.Strings.SyncPaused));
    Application.Properties.setValue("winkSync",true);w.v.applySettings();
    // Pairing again starts from a new secret, and the switch turns itself off.
    saveKey("device","old");
    Application.Properties.setValue("winkPairAgain",true);w.v.applySettings();w.see();
    var ok=w.v.linking && !readKey("device").equals("old") && readKey("watch")==null
        && Application.Properties.getValue("winkPairAgain")==false;
    forgetPairing();
    return ok;
}
// Three answers retire the hint for that hold. Two weeks without any bring it back.
(:test) function sharedHintsRetire(logger){
    var w=new Wearer(true);
    for(var i=0;i<3;i++){w.send("h"+i,{});Test.assert(w.v.holdHint()!=null && w.hold(:message));w.rest();}
    w.send("i",{});
    Test.assert(w.v.holdHint()==null && w.v.tip(1));
    w.v.known[2]-=1209600;
    Test.assert(w.v.holdHint()!=null);
    dropKey("holds");
    return true;
}
(:test) function sharedClockFollowsTheWatch(logger){
    var v=newFace();
    Test.assert(v.clock(0,5,true).equals("00:05") && v.clock(0,5,false).equals("12:05"));
    Test.assert(v.clock(13,40,true).equals("13:40") && v.clock(13,40,false).equals("1:40"));
    var s=v.dateLine(Time.Gregorian.info(new Time.Moment(1798156800),Time.FORMAT_SHORT));
    return s.find("/")!=null && s.find("$")==null;
}

// Where the wearer last saw the character goes along with the next round. No round is made for it.
(:test) function sharedSceneIsReported(logger){
    var w=new Wearer(true);
    var look=w.v.shownLook();
    w.lower();
    var kept=readKey("look");
    if(look==null){Test.assert(kept==null && new Sync().seenLook().equals(""));return true;}
    Test.assert(kept[0].equals(look) && (Time.now().value()-kept[1]).abs()<5);
    Test.assert(new Sync().seenLook().equals("&look="+look+"&lookAt="+kept[1]));
    // The same scene within five minutes is not written again. Later, or in another scene, it is.
    var early=Time.now().value()-100;saveKey("look",[look,early]);
    w.raise();w.lower();
    Test.assert(readKey("look")[1]==early);
    saveKey("look",[look,early-300]);w.raise();w.lower();
    Test.assert(readKey("look")[1]>early);
    saveKey("look",["elsewhere",early]);w.raise();w.lower();
    Test.assert(readKey("look")[0].equals(look));
    // Nothing is kept for a watch that has no pairing.
    forgetPairing();
    Test.assert(readKey("look")==null);
    w.raise();w.lower();
    return readKey("look")==null;
}
