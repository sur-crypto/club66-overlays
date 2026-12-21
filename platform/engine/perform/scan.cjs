// Pipe 512x288 RGBA from FFmpeg. The browser uses this same scan function.
const fs=require('node:fs'), scan=require('./receiver.js').receiver();
const parameters=JSON.parse(process.argv[2]);
const frame=Buffer.alloc(512*288*4);
let count=0,pos=0;
while(true){
  const n=fs.readSync(0,frame,pos,frame.length-pos,null);
  if(!n)break;
  pos+=n;
  if(pos===frame.length){
    const out=scan(frame,parameters,count/24);
    fs.writeFileSync(1,out);
    count++;pos=0;
  }
}
if(pos||!count)throw Error('Incomplete RGBA input');
