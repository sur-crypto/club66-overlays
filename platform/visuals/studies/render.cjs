// node render.cjs <shader.fs> <out.mp4> <seconds> [query extras, e.g. 'set={...}&mod=[...]'] [WxH]
// With SEAM=1: no video; writes <out>-seam-{a,b,c,d}.png, the last two frames of the loop and the first two, straight
// from the renderer, so the loop's seam is measured without the encoder's keyframe noise.
// Renders a CLUB66 study (an ISF generator) offline, frame by frame, at full size, with the pinned ISF renderer in
// headless Chromium. Loopback only: every other request is blocked. Frames are read from the canvas itself.
const {chromium}=require(process.env.PW||'playwright');
const http=require('http'),fs=require('fs'),path=require('path'),{spawn}=require('child_process');
const [fsPath,out,secs,extra,size]=process.argv.slice(2);
const [W,H]=(size||'1920x1080').split('x').map(Number);
const site=path.join(__dirname,'site'), shaders=path.resolve(path.dirname(fsPath));
const types={'.html':'text/html','.js':'text/javascript','.fs':'text/plain'};
const srv=http.createServer((q,r)=>{const name=decodeURIComponent(q.url.split('?')[0]).replace(/^\//,'');
  const p=name.endsWith('.fs')?path.join(shaders,path.basename(name)):path.join(site,name);
  if(!(p.startsWith(site)||p.startsWith(shaders))||!fs.existsSync(p)){r.writeHead(404);return r.end();}
  r.writeHead(200,{'Content-Type':types[path.extname(p)]||'application/octet-stream'});fs.createReadStream(p).pipe(r);
}).listen(0,'127.0.0.1',async()=>{
  const b=await chromium.launch({args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']});
  const pg=await b.newPage({viewport:{width:640,height:360}});
  pg.on('pageerror',e=>{console.log('pageerror:',e.message);process.exitCode=1;});
  const base=`http://127.0.0.1:${srv.address().port}/`;
  await pg.route(u=>!u.href.startsWith(base),r=>r.abort());
  await pg.goto(`${base}render.html?fs=${encodeURIComponent(path.basename(fsPath))}&w=${W}&h=${H}&${extra||''}`);
  await pg.evaluate(()=>window.ready);
  const n=Math.round(+secs*30);
  if(process.env.SEAM){
    const at={a:(n-2)/30,b:(n-1)/30,c:0,d:1/30};
    for(const [k,t] of Object.entries(at)){const url=await pg.evaluate(s=>window.frameAt(s),t);
      fs.writeFileSync(`${out}-seam-${k}.png`,Buffer.from(url.split(',')[1],'base64'));}
    await b.close();srv.close();return;
  }
  const ff=spawn('ffmpeg',['-loglevel','error','-y','-f','image2pipe','-framerate','30','-i','-','-c:v','libx264',
    '-pix_fmt','yuv420p','-crf','16','-preset','slow','-r','30','-movflags','+faststart',out],{stdio:['pipe','inherit','inherit']});
  const t0=Date.now();
  for(let i=0;i<n;i++){const url=await pg.evaluate(s=>window.frameAt(s),i/30);ff.stdin.write(Buffer.from(url.split(',')[1],'base64'));}
  ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();srv.close();
  console.log(`rendered ${n} frames in ${((Date.now()-t0)/1000).toFixed(1)} s -> ${out}`);
});
