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
        var keys=["later","wakes","guide","holds","opens","performance","count","joined","attempt","digits","ownCode","device"];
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
    function wait(ms){v.started-=ms;if(v.until>0){v.until-=ms;}see();}
    // Lets whatever the character is playing out come to its end.
    function rest(){for(var i=0;i<8 && (v.busy() || v.cue==null && v.until>0);i++){wait(4000);}}
    function send(id,extra){
        var item={"id"=>id,"expiresAt"=>Time.now().value()+900,"durationSec"=>8,"text"=>"Hello","expression"=>"smile","action"=>"idle"};
        var names=extra.keys();
        for(var i=0;i<names.size();i++){item[names[i]]=extra[names[i]];}
        newInbox(item);see();
    }
    function asks(id){send(id,{"choices"=>["Yes","No"]});}
    function answers(){
        var n=0;var q=readKey("events");
        for(var i=0;q!=null && i<q.size();i++){if(q[i][1].equals("choice")){n++;}}
        return n;
    }
    // Displays that ended because the wearer had read the line.
    function reads(){
        var n=0;var q=readKey("events");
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
    // Not held, it waits behind the dots, and holding the character opens it.
    w.send("b",{});w.wait(9000);
    Test.assert(w.v.cue==null && w.v.hasMore() && w.reads()==1);
    Test.assert(w.hold(:character) && w.v.plainLine() && w.hold(:message) && w.reads()==2);
    w.rest();
    return !w.v.hasMore();
}
(:test) function sharedQuestionTakesOneAnswer(logger){
    for(var side=0;side<2;side++){
        var w=new Wearer(true);
        w.asks("q");
        // Between the choices is the character, which never answers.
        w.hold(:middle);
        Test.assert(w.v.cue!=null && w.v.answered<0 && w.answers()==0);
        Test.assert(w.hold([:left,:right][side]) && w.v.answered==side && w.answers()==1);
        w.hold([:right,:left][side]);w.hold(:message);
        Test.assert(w.v.answered==side && w.answers()==1);
        w.wait(6000);w.rest();
        Test.assert(w.v.cue==null && !w.v.hasMore() && readKey("inbox")==null);
        var events=readKey("events");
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
        for(var i=1;i<pages;i++){Test.assert(w.hold(:message) && w.v.opened && w.v.leaf==i);}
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
    w.see();
    // Three times opened and let go: it leaves, without an answer in the wearer's name.
    Test.assert(!w.v.hasMore() && readKey("inbox")==null && readKey("closedId").equals("q") && w.answers()==0);
    // A new one starts from nothing.
    w.send("n",{});
    return w.v.plainLine();
}
(:test) function sharedDimming(logger){
    var w=new Wearer(true);
    w.send("a",{});w.wait(9000);
    Test.assert(w.hold(:character) && w.v.plainLine());
    // The screen went dark right after. The next raise goes on with the line.
    w.lower();w.raise();
    Test.assert(w.v.plainLine() && w.v.displayText().equals("Hello"));
    return true;
}
(:test) function sharedPairing(logger){
    var w=new Wearer(false);
    Test.assert(w.v.needsPairing() && says(w,Rez.Strings.Hey));
    // The character is only for play. What it says leads to the question.
    Test.assert(w.hold(:character) && !w.v.linking && readKey("device")==null);
    w.rest();
    Test.assert(w.hold(:words) && w.v.cue["choices"].size()==2);
    Test.assert(w.hold(:left) && w.v.guiding && !w.v.linking && readKey("digits")==null);
    w.lower();w.raise();
    Test.assert(!w.v.guiding && says(w,Rez.Strings.Ready));
    Test.assert(w.hold(:words) && w.v.linking && w.v.shownCode().length()==7);
    var code=readKey("ownCode");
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
    Test.assert(w.v.words==null && !w.hold(:header) && w.v.cue==null && !w.v.linking);
    return true;
}
(:test) function sharedPairingLater(logger){
    var w=new Wearer(false);
    w.hold(:words);
    Test.assert(w.hold(:right) && w.v.answered==1 && w.answers()==0 && readKey("device")==null);
    w.wait(6000);w.rest();
    // It no longer asks, and the time still leads there.
    Test.assert(w.v.words==null && readKey("later")==true);
    Test.assert(w.hold(:header) && w.v.cue["choices"].size()==2);
    // A code that ran out says so and goes straight to a new one.
    w=new Wearer(false);
    saveKey("device","d");saveKey("ownCode","123456");w.see();
    Test.assert(says(w,Rez.Strings.Expired) && w.hold(:words) && w.v.linking && !readKey("ownCode").equals("123456"));
    return true;
}
(:test) function sharedGreeting(logger){
    var w=new Wearer(true);
    Test.assert(w.hold(:character) && readKey("greetAt")!=null && w.answers()==0 && w.reads()==0);
    // With sync off everything stays on the watch, and it says so.
    w=new Wearer(true);
    Application.Properties.setValue("winkSync",false);w.v.applySettings();w.see();
    Test.assert(w.hold(:character) && readKey("greetAt")==null && readKey("events").size()==0);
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
