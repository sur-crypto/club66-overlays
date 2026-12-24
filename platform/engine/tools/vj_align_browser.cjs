// VJA-03, leg A: the music monitor to a browser, as the green room receives it (receive-only WebRTC, WHEP), with each
// click of the fixture stamped in wall-clock time as the audio graph outputs it.
//
//   node vj_align_browser.cjs <WHEP base> <grant> <seconds>
//
// Prints one JSON line: {"clicks": [wall seconds...], "webrtc": {...}}. The stamp is AudioContext.getOutputTimestamp's
// mapping of the click's frame to performance time, plus performance.timeOrigin: what the page hands to the output, not
// the sound card's own latency. Clicks are found in an AudioWorklet, sample-accurately, after the jitter buffer.
const { chromium } = require('playwright');
(async () => {
  const [base, grant, secs] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const pg = await (await browser.newContext()).newPage();
  await pg.goto(base + '/');                 // any page on 127.0.0.1: a secure context, which AudioWorklet needs
  const out = await pg.evaluate(async ([base, grant, secs]) => {
    const worklet = `class C extends AudioWorkletProcessor {
      constructor() { super(); this.last = -1e9; }
      process(inputs) {
        const ch = inputs[0] && inputs[0][0]; if (!ch) return true;
        for (let i = 0; i < ch.length; i++) {
          if (Math.abs(ch[i]) > 0.25) {
            const t = (currentFrame + i) / sampleRate;
            if (t - this.last > 0.3) this.port.postMessage(t);
            this.last = t;
          }
        }
        return true;
      }
    }
    registerProcessor('clicks', C);`;
    const ctx = new AudioContext({ latencyHint: 'interactive' });
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([worklet], { type: 'application/javascript' })));
    const pc = new RTCPeerConnection(); pc.addTransceiver('audio', { direction: 'recvonly' });
    const clicks = [];
    const got = new Promise((ok) => {
      pc.ontrack = (e) => {
        // Chrome only pulls a remote WebRTC track through Web Audio while it also plays in a media element.
        const el = new Audio(); el.muted = true; el.srcObject = e.streams[0]; el.play().catch(() => {});
        const node = new AudioWorkletNode(ctx, 'clicks');
        node.port.onmessage = (m) => {
          const ts = ctx.getOutputTimestamp();
          clicks.push((performance.timeOrigin + ts.performanceTime + (m.data - ts.contextTime) * 1000) / 1000);
        };
        ctx.createMediaStreamSource(e.streams[0]).connect(node);
        node.connect(ctx.destination);
        ok();
      };
    });
    const offer = await pc.createOffer(); await pc.setLocalDescription(offer);
    const r = await fetch(base + '/vjmon/live/whep', { method: 'POST', headers: { 'Content-Type': 'application/sdp', Authorization: 'Bearer ' + grant }, body: offer.sdp });
    if (r.status !== 201) return { error: 'WHEP ' + r.status };
    await pc.setRemoteDescription({ type: 'answer', sdp: await r.text() });
    await got; await ctx.resume();
    await new Promise((ok) => setTimeout(ok, Number(secs) * 1000));
    let s = {};
    (await pc.getStats()).forEach((x) => { if (x.type === 'inbound-rtp' && x.kind === 'audio') s = x; });
    pc.close();
    return { clicks, webrtc: { packets: s.packetsReceived, lost: s.packetsLost, jitter_ms: s.jitter != null ? Math.round(s.jitter * 1000) : null,
      jitter_buffer_ms: s.jitterBufferEmittedCount ? Math.round(1000 * s.jitterBufferDelay / s.jitterBufferEmittedCount) : null,
      concealed: s.concealedSamples, base_latency_ms: Math.round(ctx.baseLatency * 1000), output_latency_ms: Math.round((ctx.outputLatency || 0) * 1000) } };
  }, [base, grant, secs]);
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ error: String(e).slice(0, 300) })); process.exit(0); });
