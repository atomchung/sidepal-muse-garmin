// The squares come from another encoder, written from the standard. The letters are those of python/test_wrist_seal.py.
import Toybox.Test;
import Toybox.Lang;
function sameRows(rows,expected){
    for(var i=0;i<29;i++){if(rows[i]!=expected[i]){return false;}}
    return rows.size()==29;
}
(:test) function theCodeHoldsTheLink(logger){
    setupSeal();
    Test.assert(keyPrint().equals("TO2NYFUAXW4M"));
    // As long as such a code can be, and a short one that needs filling.
    return sameRows(qrRows(qrWords("https://paceandstaystrong.com/pair#123456"+keyPrint())),
        [0x1fc03e7f,0x10463641,0x1751535d,0x1741375d,0x17403e5d,0x104f3641,0x1fd5557f,0x1acb00,0x1df1d8c4,0x1b13c9c9,0x7501877,0x13f8c02,0x16d4cccb,0x172bd1c9,0x19e508ab,0x815eaea,0x1941facb,0x693d9cd,0x13e88cf3,0x882aeaa,0x16e219f0,0x1fd317,0x1fd11b5b,0x105dad18,0x175709f3,0x17471235,0x175183b9,0x1054dda2,0x1fd4ff9b])
        && sameRows(qrRows(qrWords("https://paceandstaystrong.com/pair#000000")),
        [0x1fc43e7f,0x1048a641,0x1752535d,0x1749375d,0x17493e5d,0x1047b641,0x1fd5557f,0x128b00,0x1df1d8c4,0xabbc9c9,0xef75877,0x79d8c02,0x1066cccb,0x18ed1c9,0x1e6848ab,0x1492aaea,0xeedfacb,0xb37d9cd,0x14774cf3,0xf91aeaa,0x17fe59f0,0x161317,0x1fd49b5b,0x10522d18,0x175109f0,0x174b9237,0x175b43b9,0x1051dda2,0x1fd67f9b]);
}
// The code comes first and the digits after a hold. Each half of the work has a picture of its own.
(:test) function theDigitsComeAfterTheCode(logger){
    var w=new Wearer(false);
    if(w.v.pairPage()==null){return true;}
    Test.assert(w.v.pairPage().length()<=35 && w.hold(:words) && w.v.scanning());
    w.see();w.see();
    Test.assert(w.v.scan.size()==29 && w.v.half==null);
    var first=w.v.scan;
    w.lower();w.raise();
    Test.assert(w.v.scanning() && w.v.scan==first);
    Test.assert(w.hold(:character) && w.v.linking && !w.v.scanning());
    w.lower();w.raise();
    Test.assert(w.v.linking && !w.v.scanning() && w.v.shownCode()!=null);
    Test.assert(w.hold(:character) && !w.v.linking);
    // Asking again begins with the code. A new pairing has new squares.
    Test.assert(w.hold(:words) && w.v.scanning() && w.v.scan==first);
    w.v.pairAgain();w.see();w.see();w.see();
    return w.v.scanning() && w.v.scan.size()==29 && w.v.scan!=first;
}
