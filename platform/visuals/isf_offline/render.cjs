// node render.cjs <siteDir> <out.mp4> <query> [seconds]
// Offline render with the pinned upstream textmode.js 0.19.0 + textmode.filters.js 1.3.1 (MIT). Loopback only; all other requests blocked.
const {chromium}=require(process.env.PW||'playwright-core'); const http=require('http'),fs=require('fs'),path=require('path'),{spawn}=require('child_process');
const [site,out,query,secs]=process.argv.slice(2);
const types={'.html':'text/html','.js':'text/javascript','.webm':'video/webm','.mp4':'video/mp4'};
const srv=http.createServer((q,r)=>{const p=path.join(path.resolve(site),decodeURIComponent(q.url.split('?')[0]));if(!p.startsWith(path.resolve(site))||!fs.existsSync(p)){r.writeHead(404);return r.end();}
  const ct=types[path.extname(p)]||'application/octet-stream', size=fs.statSync(p).size, m=/bytes=(\d*)-(\d*)/.exec(q.headers.range||'');
  if(m){const s=m[1]?+m[1]:0, e=m[2]?+m[2]:size-1; r.writeHead(206,{'Content-Type':ct,'Accept-Ranges':'bytes','Content-Range':`bytes ${s}-${e}/${size}`,'Content-Length':e-s+1}); return fs.createReadStream(p,{start:s,end:e}).pipe(r);}
  r.writeHead(200,{'Content-Type':ct,'Accept-Ranges':'bytes','Content-Length':size});fs.createReadStream(p).pipe(r);}).listen(0,'127.0.0.1',async()=>{
  const b=await chromium.launch({channel:process.env.CHANNEL||'chrome',args:['--autoplay-policy=no-user-gesture-required']});
  const pg=await b.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1});
  pg.on('pageerror',e=>console.log('pageerror:',e.message));pg.on('response',r=>{if(r.status()>=400)console.log('http',r.status(),r.url())});
  await pg.route(u=>!u.href.startsWith(`http://127.0.0.1:${srv.address().port}/`),r=>r.abort());
  await pg.goto(`http://127.0.0.1:${srv.address().port}/render.html?${query}`);
  const dur=await pg.evaluate(()=>window.ready); const n=Math.round((isFinite(dur)?Math.min(+secs||dur,dur):+secs)*30);
  const ff=spawn('ffmpeg',['-loglevel','error','-y','-f','image2pipe','-framerate','30','-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','18','-r','30',out],{stdio:['pipe','inherit','inherit']});
  const c=await pg.$('#c'); const t0=Date.now();
  for(let i=0;i<n;i++){await pg.evaluate(s=>window.frameAt(s),i/30); ff.stdin.write(await c.screenshot({type:'png'}));}
  ff.stdin.end(); await new Promise(r=>ff.on('close',r)); await b.close(); srv.close();
  console.log(`rendered ${n} frames in ${((Date.now()-t0)/1000).toFixed(1)} s -> ${out}`);});
