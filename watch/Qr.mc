import Toybox.Lang;

// A QR code for the phone camera. One kind only: version 3, 29 squares wide, level L, mask 0. It holds up to 53
// letters. The work comes in two halves, because a watch stops a face that does too much in one go.

// First half: the text and what repairs a misread square, as 70 bytes.
(:extendedCode) function qrWords(text){
    var t=letters(text),n=t.size(),w=new [70],i,j;
    // Kind and length take twelve bits, so every letter lies across two bytes.
    w[0]=0x40|(n>>4);w[1]=(n&15)<<4;
    for(i=0;i<n;i++){w[i+1]|=t[i]>>4;w[i+2]=(t[i]&15)<<4;}
    for(i=n+2;i<55;i++){w[i]=(i-n)%2==0?0xEC:0x11;}
    // Reed-Solomon over GF(256): powers, their logarithms and the generator for fifteen bytes.
    var power=new [255],log=new [256],g=[8,183,61,91,202,37,51,58,58,237,140,124,5,99,105],v=1;
    for(i=0;i<255;i++){
        power[i]=v;log[v]=i;
        v=v<<1;if(v>255){v=v^0x11D;}
    }
    var r=[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0];
    for(i=0;i<55;i++){
        v=w[i]^r[0];
        if(v==0){for(j=0;j<15;j++){r[j]=r[j+1];}}
        else{
            v=log[v];
            for(j=0;j<15;j++){r[j]=r[j+1]^power[(v+g[j])%255];}
        }
    }
    for(i=0;i<15;i++){w[55+i]=r[i];}
    return w;
}
// Second half: one number per row. The highest of its 29 bits is the square on the left.
(:extendedCode) function qrRows(w){
    // The squares that are the same in every such code: which they are, and which of them are dark.
    var taken=[0x1ff000ff,0x1ff000ff,0x1ff000ff,0x1ff000ff,0x1ff000ff,0x1ff000ff,0x1fffffff,0x1ff000ff,0x1ff000ff,
        0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,0x400000,
        0x4001f0,0x1ff001f0,0x1ff001f0,0x1ff001f0,0x1ff001f0,0x1ff00000,0x1ff00000,0x1ff00000,0x1ff00000];
    var rows=[0x1fc0007f,0x10400041,0x1750005d,0x1740005d,0x1740005d,0x10400041,0x1fd5557f,0x100000,0x1df000c4,
        0,0x400000,0,0x400000,0,0x400000,0,0x400000,0,0x400000,0,
        0x4001f0,0x100110,0x1fd00150,0x10500110,0x175001f0,0x17400000,0x17500000,0x10500000,0x1fd00000];
    // The bits run up and down in columns of two, from the lower right.
    var at=0,up=true;
    for(var x=28;x>0;x-=2){
        if(x==6){x=5;}
        for(var i=0;i<29;i++){
            var y=up?28-i:i;
            for(var c=x;c>x-2;c--){
                var bit=1<<(28-c);
                if((taken[y]&bit)!=0){continue;}
                var dark=at<560 && (w[at>>3]>>(7-(at&7))&1)==1;at++;
                if(dark!=((c+y)%2==0)){rows[y]|=bit;}
            }
        }
        up=!up;
    }
    return rows;
}
