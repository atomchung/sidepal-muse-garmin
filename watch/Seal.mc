import Toybox.Application;
import Toybox.Cryptography;
import Toybox.StringUtil;
import Toybox.Lang;
// Words that only the assistant and the watch can read. python/wrist_seal.py is the other end and says how it
// works. The private key never leaves the watch, and goes once both sides have their keys.
(:background) function toBytes(text){
    return StringUtil.convertEncodedString(text,{:fromRepresentation=>StringUtil.REPRESENTATION_STRING_BASE64,
        :toRepresentation=>StringUtil.REPRESENTATION_BYTE_ARRAY});
}
(:background) function toBase64(bytes){
    return StringUtil.convertEncodedString(bytes,{:fromRepresentation=>StringUtil.REPRESENTATION_BYTE_ARRAY,
        :toRepresentation=>StringUtil.REPRESENTATION_STRING_BASE64});
}
(:background) function toText(bytes){
    return StringUtil.convertEncodedString(bytes,{:fromRepresentation=>StringUtil.REPRESENTATION_BYTE_ARRAY,
        :toRepresentation=>StringUtil.REPRESENTATION_STRING_PLAIN_TEXT,:encoding=>StringUtil.CHAR_ENCODING_UTF8});
}
// Garmin keeps the lowest byte of a number first. Everyone else sends the highest first.
(:background) function flipped(bytes){
    var out=[]b;
    for(var start=0;start<bytes.size();start+=32){
        for(var i=31;i>=0;i--){out.add(bytes[start+i]);}
    }
    return out;
}
(:background) function signed(key,parts){
    var code=new Cryptography.HashBasedMessageAuthenticationCode({:algorithm=>Cryptography.HASH_SHA256,:key=>key});
    for(var i=0;i<parts.size();i++){code.update(parts[i]);}
    return code.digest();
}
(:background) function letters(text){
    return StringUtil.convertEncodedString(text,{:fromRepresentation=>StringUtil.REPRESENTATION_STRING_PLAIN_TEXT,
        :toRepresentation=>StringUtil.REPRESENTATION_BYTE_ARRAY,:encoding=>StringUtil.CHAR_ENCODING_UTF8});
}
// A new key pair for a new pairing. The public half goes out with the code.
function newKeys(){
    var pair=new Cryptography.KeyPair({:algorithm=>Cryptography.KEY_PAIR_ELLIPTIC_CURVE_SECP256R1});
    saveKey("private",toBase64(pair.getPrivateKey().getBytes()));
    saveKey("public",toBase64(flipped(pair.getPublicKey().getBytes())));
}
// Twelve letters that stand for the public key of this watch. They go to the assistant by the phone camera and never
// through the relay, so a key that the relay puts in its place does not fit them. "" before there is a key.
function keyPrint(){
    var key=readKey("public"),out="";
    if(key==null){return out;}
    var b=signed(letters("sidepal code 1"),[toBytes(key)]);
    for(var i=0;i<60;i+=5){
        var n=((b[i>>3]<<8|b[(i>>3)+1])>>(11-(i&7)))&31;
        out+="ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".substring(n,n+1);
    }
    return out;
}
// The assistant's public key came with the credential. From now on both sides have the same two keys.
(:background) function agreeKeys(theirs){
    var curve=Cryptography.KEY_PAIR_ELLIPTIC_CURVE_SECP256R1;
    var mine=new Cryptography.KeyPair({:algorithm=>curve,:privateKey=>toBytes(readKey("private"))});
    var other=toBytes(theirs);
    var deal=new Cryptography.KeyAgreement({:protocol=>Cryptography.KEY_AGREEMENT_ECDH,:privateKey=>mine.getPrivateKey()});
    deal.addKey(Cryptography.createPublicKey(curve,flipped(other)));
    var root=signed(letters("sidepal words 1"),[flipped(deal.generateSecret())]);
    var both=[toBytes(readKey("public")),other,[1]b];
    saveKey("seal",[toBase64(signed(root,[letters("encrypt")].addAll(both))),
        toBase64(signed(root,[letters("check")].addAll(both)))]);
    dropKey("private");
}
// Puts the words back into a message. False when they were changed on the way or belong to another pairing.
(:background) function openWords(item){
    var keys=readKey("seal");
    var text=item["text"];
    if(keys==null || text==null){return keys!=null || text==null || text.find("s1.")!=0;}
    if(text.find("s1.")!=0){return false;} // This pairing agreed on sealed words, so nobody else puts words in.
    var raw=toBytes(text.substring(3,text.length()));
    var end=raw.size()-16;
    if(end<32 || end%16!=0){return false;}
    var body=raw.slice(0,end);
    var tag=signed(toBytes(keys[1]),[body]);
    var wrong=0;
    for(var i=0;i<16;i++){wrong|=tag[i]^raw[end+i];}
    if(wrong!=0){return false;}
    var plain=new Cryptography.Cipher({:algorithm=>Cryptography.CIPHER_AES256,:mode=>Cryptography.MODE_CBC,
        :key=>toBytes(keys[0]),:iv=>body.slice(0,16)}).decrypt(body.slice(16,end));
    // text, longer text, two choices, two replies: one line each. Empty lines fill the last block.
    var lines=[];var from=0;
    for(var i=0;i<=plain.size() && lines.size()<6;i++){
        if(i==plain.size() || plain[i]==10){lines.add(i>from?toText(plain.slice(from,i)):null);from=i+1;}
    }
    while(lines.size()<6){lines.add(null);}
    // Words that came beside the sealed ones are not from Muse.
    item.remove("more");item.remove("choices");item.remove("replies");
    item["text"]=lines[0];
    if(lines[1]!=null){item["more"]=lines[1];}
    if(lines[2]!=null && lines[3]!=null){item["choices"]=[lines[2],lines[3]];}
    if(lines[4]!=null || lines[5]!=null){item["replies"]=[lines[4],lines[5]];}
    return lines[0]!=null;
}
