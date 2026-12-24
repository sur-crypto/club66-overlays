// CLUB66 SYNTH: the knobs (controls.js, synthRanges) as synth.frag draws them, moved by the beat and the sound. See
// README.md, "SYNTH". The patches are SIMPLE's menu: each sets every one of SYNTH's knobs (PRO shows them).
const synthPatches={
  BARS:{synthFreq:40,synthAngle:0,synthWave:75,synthSpread:45,synthCross:0,synthRate:50,synthScale:40,synthWarp:0,synthNoise:0,
    synthSides:2,synthSize:0,synthKey:0,synthFm:0,synthBass:40,synthMids:30,synthHats:25,synthPush:60},
  RINGS:{synthFreq:0,synthAngle:0,synthWave:35,synthSpread:60,synthCross:0,synthRate:60,synthScale:40,synthWarp:0,synthNoise:0,
    synthSides:2,synthSize:0,synthKey:0,synthFm:50,synthBass:60,synthMids:20,synthHats:30,synthPush:70},
  CHECKER:{synthFreq:45,synthAngle:25,synthWave:95,synthSpread:15,synthCross:100,synthRate:40,synthScale:40,synthWarp:0,synthNoise:0,
    synthSides:2,synthSize:0,synthKey:0,synthFm:0,synthBass:35,synthMids:20,synthHats:30,synthPush:50},
  MARBLE:{synthFreq:15,synthAngle:60,synthWave:10,synthSpread:80,synthCross:0,synthRate:35,synthScale:25,synthWarp:85,synthNoise:0,
    synthSides:2,synthSize:0,synthKey:0,synthFm:0,synthBass:25,synthMids:70,synthHats:30,synthPush:40},
  WINDOW:{synthFreq:50,synthAngle:100,synthWave:85,synthSpread:30,synthCross:0,synthRate:50,synthScale:40,synthWarp:0,synthNoise:0,
    synthSides:4,synthSize:40,synthKey:100,synthFm:0,synthBass:50,synthMids:20,synthHats:20,synthPush:60},
  HEX:{synthFreq:0,synthAngle:0,synthWave:65,synthSpread:50,synthCross:0,synthRate:70,synthScale:40,synthWarp:0,synthNoise:0,
    synthSides:6,synthSize:0,synthKey:0,synthFm:75,synthBass:50,synthMids:25,synthHats:35,synthPush:70},
};
// The motion and the sound's reach, once a draw. v: the knobs as drawn (LFOs, motion lanes, MOD and MIDI on them);
// heard: BASS, MIDS and HATS, 0 to 1 (all 0 with no sound); beat: the count; dt: seconds since the last draw.
// The motion follows the beat count, so with no sound it moves on the BPM, and each hit pushes it ahead: x1 at no
// bass to x(1 + 1.5 PUSH) at full, x2.5 at PUSH 100. A count put back does not run it backwards, and one jumped ahead
// (a stall) moves it at most two beats. Silence settles it: each band falls back over about a second, as it rises at
// once, and the motion runs on at the BPM.
function synthMotion(){
  const TAU=2*Math.PI;
  let phase=0,dx=0,dy=0,turn=0,last=null,bass=0,mids=0,hats=0;
  return {
    // SYNTH coming in (from another source): from the count as it is now, with nothing heard yet.
    reset(){phase=dx=dy=turn=0;last=null;bass=mids=hats=0},
    step(v,heard,beat,dt){
      // A redraw with no time passing (paused, or the first draw of a run) holds what was heard.
      const fall=Math.exp(-dt/.35),level=k=>Math.min(1,Math.max(0,+heard?.[k]||0));
      if(dt>0){bass=Math.max(level('bass'),bass*fall);mids=Math.max(level('mids'),mids*fall);hats=Math.max(level('hats'),hats*fall)}
      const moved=last===null||!Number.isFinite(beat)?0:Math.min(2,Math.max(0,beat-last));
      if(Number.isFinite(beat))last=beat;
      const rate=v.synthRate>0?Math.pow(2,(v.synthRate-50)/50*3)/4:0;
      const go=moved*rate*(1+1.5*v.synthPush/100*bass);
      // Wrapped where each repeats (the oscillator at whole cycles, the noise at its 256 cells, the shape at whole turns),
      // so precision holds over a set and the picture does not jump.
      phase=(phase+go)%64;dx=(dx+.5*go)%256;dy=(dy+.185*go)%256;turn=(turn+go*TAU/16)%TAU;
      return {phase,drift:[dx,dy],turn,zoom:1+.35*v.synthBass/100*bass,
        osc:[.5*Math.pow(2,v.synthFreq/100*7.5),v.synthAngle/100*Math.PI/2,v.synthWave/100,v.synthSpread/100],
        crossed:v.synthCross/100,
        field:[Math.pow(2,v.synthScale/100*5),.6*v.synthWarp/100+.4*v.synthMids/100*mids,Math.min(1,v.synthNoise/100+.6*v.synthHats/100*hats)],
        shape:[Math.round(v.synthSides),.75*v.synthSize/100,v.synthKey/100,12*v.synthFm/100]};
    },
  };
}
if(typeof module==='object')module.exports={synthPatches,synthMotion};
