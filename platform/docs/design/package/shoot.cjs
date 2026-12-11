// Transparent capture of the package timeline (every animation paused at t), overlaid on a programme picture.
const {chromium}=require('playwright'); const {spawn}=require('child_process'); const path=require('path');
(async()=>{
  const [page_, bg, out, secs]=process.argv.slice(2);
  const b=await chromium.launch(); const p=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
  await p.goto('file://'+path.resolve(page_)); await p.evaluate(()=>document.fonts.ready);
  const ff=spawn('ffmpeg',['-loglevel','error','-y','-stream_loop','-1','-i',bg,'-f','image2pipe','-framerate','30','-i','-',
    '-filter_complex','[0]scale=1920:1080,fps=30[b];[b][1]overlay=format=auto:shortest=1,format=yuv420p','-c:v','libx264','-crf','18','-r','30',out],{stdio:['pipe','inherit','inherit']});
  for(let i=0;i<secs*30;i++){
    await p.evaluate(t=>document.getAnimations().forEach(a=>{a.pause();a.currentTime=t;}), i*1000/30);
    ff.stdin.write(await p.screenshot({type:'png',omitBackground:true}));
  }
  ff.stdin.end(); await new Promise(r=>ff.on('close',r)); await b.close(); console.log('ok',out);
})();
