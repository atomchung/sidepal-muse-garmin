// The same words as in python/test_wrist_seal.py, sealed there and opened here.
import Toybox.Test;
import Toybox.Lang;
const ASSISTANT_KEY="O6iUUo0BmLpZ7ScsYq8z/IqISKBPuX7xaqxfoGgxr+Xxif2MwS8bNrKw3I2OK1kzwl9WndyS0bTOySy9DwyonQ==";
function setupSeal(){
    saveKey("private","CAcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwc=");
    saveKey("public","hJKL00kf/eetQqEaoT8dWHCxlmI07wL3/kJ7JCxf3kX7Xag3QaSAgaeuL3RR+gFUp4boRkhec+UrueFF0OBZkw==");
    dropKey("seal");
}
(:test) function bothSidesGetTheSameKeys(logger){
    setupSeal();agreeKeys(ASSISTANT_KEY);
    var keys=readKey("seal");
    logger.debug(keys[0]+" "+keys[1]);
    return keys[0].equals("1z/kEHLpK9X7SIARdAiRQyfUgy0y5/Ev04jPK/3AX8g=")
        && keys[1].equals("gz8iXOa/n/JMqQEzcDYfmusBRoMa1zWDTnKMEcfXUR4=") && readKey("private")==null;
}
(:test) function sealedWordsOpen(logger){
    setupSeal();agreeKeys(ASSISTANT_KEY);
    var item={"text"=>"s1.arif+8nRV52qxXRY1A28yFRItkHWlZ24R4+ibgoTOgBMOB/31HFVcHCHvIdaV6hE8vCrjLYDN2ERvCW6Hhhr2jt/biewjgKeYm/dmQWODad2HIugU4FEAZDofZA4OyWYG1E+WBpLT1JPDif9EVZsnshrLtS4XUHUH2DuEDEsX5yrDLySmCUjmkvCI/AzNivJ3MbSRQIaVJhhUy4iByOyWw==","choices"=>["1","2"]};
    Test.assert(openWords(item));
    logger.debug(item.toString());
    Test.assert(item["text"].equals("今天走了嗎？") && item["more"].equals("長一點的說明 🐟"));
    Test.assert(item["choices"][0].equals("走了") && item["choices"][1].equals("還沒"));
    Test.assert(item["replies"][0]==null && item["replies"][1].equals("那等一下"));
    var line={"text"=>"s1.IrIasr6U2R4/F0kpXXb8RG2Qr9W+1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It"};
    return openWords(line) && line["text"].equals("Hi") && line["more"]==null && line["choices"]==null && line["replies"]==null;
}
(:test) function changedOrPlainWordsAreRefused(logger){
    setupSeal();
    // Without keys plain words are fine: this pairing is older than the seal.
    Test.assert(openWords({"text"=>"Hi"}) && !openWords({"text"=>"s1.IrIasr6U2R4/F0kpXXb8RG2Qr9W+1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It"}));
    agreeKeys(ASSISTANT_KEY);
    return !openWords({"text"=>"s1.IrIasr6U2R4/F0kpXXb8RG2Qr9W/1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It"})
        && !openWords({"text"=>"Hi"}) && openWords({"expression"=>"smile"});
}
(:test) function wordsBesideTheSealedOnesAreDropped(logger){
    setupSeal();agreeKeys(ASSISTANT_KEY);
    var line={"text"=>"s1.IrIasr6U2R4/F0kpXXb8RG2Qr9W+1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It",
        "more"=>"Not from Muse","choices"=>["1","2"],"replies"=>["a","b"],"id"=>"q"};
    return openWords(line) && line["text"].equals("Hi") && line["more"]==null && line["choices"]==null && line["replies"]==null
        && line["id"].equals("q");
}
(:test) function aNewPairingGetsNewKeys(logger){
    newKeys();var first=readKey("public");newKeys();
    return toBytes(first).size()==64 && !first.equals(readKey("public")) && toBytes(readKey("private")).size()==32;
}
// Pairing again leaves none of the old keys, so the first line of the new pairing opens.
(:test) function pairingAgainReadsTheFirstLine(logger){
    newKeys();agreeKeys(ASSISTANT_KEY);saveKey("watch","old");
    var line="s1.IrIasr6U2R4/F0kpXXb8RG2Qr9W+1TIhN0M6oIkEKpnbQuz/lU1HuceZXKBNZLyg0VxlduTK+UDQHbGskkE+eHwJkQdxuB4f/98oMJZfaOe8s1eicJMcY//dR+58L5It";
    Test.assert(!openWords({"text"=>line})); // Sealed for another watch.
    forgetPairing();
    Test.assert(readKey("seal")==null && readKey("public")==null && readKey("watch")==null);
    setupSeal();agreeKeys(ASSISTANT_KEY);
    var item={"text"=>line};
    return openWords(item) && item["text"].equals("Hi");
}
