// VJ music monitor capacity (VJA-04, VJA-07 budgets): N listeners at once, as N green rooms would open them
// (receive-only WebRTC over WHEP, one peer connection each, in one browser).
//
//   node vj_monitor_capacity.cjs <WHEP base> <grant> <listeners> <seconds>
//
// Prints one JSON line: per listener, packets received and lost, bytes, jitter, jitter-buffer delay and concealed
// samples, so the budget per listener and the health of each are read, not assumed.
const { chromium } = require('playwright');
(async () => {
  const [base, grant, n, secs] = process.argv.slice(2);
  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const pg = await (await browser.newContext()).newPage();
  await pg.goto(base + '/');
  const out = await pg.evaluate(async ([base, grant, n, secs]) => {
    const pcs = [];
    for (let i = 0; i < n; i++) {
      const pc = new RTCPeerConnection(); pc.addTransceiver('audio', { direction: 'recvonly' });
      pc.ontrack = (e) => { const a = new Audio(); a.muted = true; a.srcObject = e.streams[0]; a.play().catch(() => {}); };
      const offer = await pc.createOffer(); await pc.setLocalDescription(offer);
      const r = await fetch(base + '/vjmon/live/whep?vj=capacity-' + i, { method: 'POST', headers: { 'Content-Type': 'application/sdp', Authorization: 'Bearer ' + grant }, body: offer.sdp });
      if (r.status !== 201) { pcs.push({ status: r.status }); continue; }
      await pc.setRemoteDescription({ type: 'answer', sdp: await r.text() });
      pcs.push({ pc, status: 201 });
    }
    await new Promise((ok) => setTimeout(ok, Number(secs) * 1000));
    const res = [];
    for (const x of pcs) {
      if (!x.pc) { res.push({ status: x.status }); continue; }
      let s = {};
      (await x.pc.getStats()).forEach((v) => { if (v.type === 'inbound-rtp' && v.kind === 'audio') s = v; });
      res.push({ status: 201, packets: s.packetsReceived, lost: s.packetsLost, bytes: s.bytesReceived, jitter_ms: s.jitter != null ? Math.round(s.jitter * 1000) : null,
        jitter_buffer_ms: s.jitterBufferEmittedCount ? Math.round(1000 * s.jitterBufferDelay / s.jitterBufferEmittedCount) : null, concealed: s.concealedSamples });
      x.pc.close();
    }
    return res;
  }, [base, grant, Number(n), secs]);
  await browser.close();
  console.log(JSON.stringify(out));
})().catch((e) => { console.log(JSON.stringify({ error: String(e).slice(0, 300) })); process.exit(0); });
