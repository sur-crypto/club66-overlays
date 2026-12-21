"""Original 8-bar, 126 BPM test loop. All voices synthesized from scratch."""
import io
import wave
import numpy as np

RATE = 22050
BEAT = 10500  # 60 * RATE / 126
COUNT = 32 * BEAT


def groove():
    rng = np.random.default_rng(66)
    mix = np.zeros(COUNT)
    tau = 2*np.pi
    def put(beat, voice):
        idx = (round(beat*BEAT) + np.arange(len(voice))) % COUNT
        mix[idx] += voice
    def time(sec):
        return np.arange(int(sec*RATE))/RATE
    def tone(note):
        return 440*2**((note-69)/12)
    for b in range(32):
        t = time(.42)
        kick = np.sin(tau*(49*t + 3.6*(1-np.exp(-t*52))))
        put(b, .89*kick*np.exp(-t*10) + .04*rng.normal(size=len(t))*np.exp(-t*600))
        for step,level in ((.27,.025),(.5,.095),(.77,.04)):
            t = time(.17)
            hiss = np.diff(rng.normal(size=len(t)+1))
            put(b+step,level*hiss*np.exp(-t*(31 if step==.5 else 125)))
        if b%2:
            t = time(.16)
            clap = np.diff(rng.normal(size=len(t)+1))
            put(b+.014,.092*clap*np.exp(-t*29)*(1+.6*np.cos(tau*75*t)))
    for bar,root in enumerate([29,29,32,32,27,27,25,27]):
        for pos,offset in ((.5,0),(1.25,12),(1.75,0),(2.5,7),(3.5,0)):
            t = time(.22)
            ph = tau*t*tone(root+offset)
            env = (1-np.exp(-t*280))*np.exp(-t*11)*np.minimum(1,(.22-t)*220)
            put(4*bar+pos,.44*env*(np.sin(ph)+.35*np.sin(2*ph)+.17*np.sin(3*ph)))
        for pos in ([.75,2.5] if bar%2==0 else [1.5,3.25]):
            t = time(1.32)
            notes = (24,27,31,34,38) if root in (27,29) else (24,28,31,35,38)
            chord = sum(np.sin(tau*t*tone(root+n)*detune) for n in notes for detune in (.998,1.002))
            chord *= .046*(1-np.exp(-t*100))*np.exp(-t*5)
            for echo,gain in enumerate([1,.36,.14]):
                put(bar*4+pos+echo*.75,chord*gain)
    data = (np.tanh(mix*1.15)*26000).astype('<i2')
    buf = io.BytesIO()
    with wave.open(buf,'wb') as f:
        f.setparams((1,2,RATE,0,'NONE','NONE'))
        f.writeframes(data.tobytes())
    return buf.getvalue()
