// The VJ green room's monitor, reduced to its transport: receive-only WebRTC (WHEP) with a bearer grant, in Chromium.
// node vj_monitor_browser.cjs <grant> <MediaMTX WebRTC base URL>   -> prints one JSON line
const { chromium } = require('playwright');
(async () => {
  const [grant, base] = process.argv.slice(2);
  const br = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const pg = await br.newPage();
  await pg.goto(base + '/');   // same origin as the WHEP endpoint
  const res = await pg.evaluate(async ([grant, url]) => {
    async function whep(token) {
      const pc = new RTCPeerConnection();
      pc.addTransceiver('audio', { direction: 'recvonly' });
      const offer = await pc.createOffer(); await pc.setLocalDescription(offer);
      const h = { 'Content-Type': 'application/sdp' }; if (token) h['Authorization'] = 'Bearer ' + token;
      const r = await fetch(url, { method: 'POST', headers: h, body: offer.sdp });
      if (r.status !== 201) { pc.close(); return { status: r.status }; }
      const a = new Audio(); pc.ontrack = (e) => { a.srcObject = e.streams[0]; a.play().catch(() => {}); };
      await pc.setRemoteDescription({ type: 'answer', sdp: await r.text() });
      await new Promise((ok) => setTimeout(ok, 6000));
      let inb = null; const codecs = [];
      (await pc.getStats()).forEach((s) => { if (s.type === 'inbound-rtp' && s.kind === 'audio') inb = s; if (s.type === 'codec') codecs.push(s.mimeType); });
      pc.close();
      return { status: 201, packets: inb ? inb.packetsReceived : 0, energy: inb ? inb.totalAudioEnergy : 0,
               jitterBufferMs: inb && inb.jitterBufferEmittedCount ? Math.round(1000 * inb.jitterBufferDelay / inb.jitterBufferEmittedCount) : null, codecs };
    }
    return { good: await whep(grant), none: await whep(null), wrong: await whep('wrong-grant') };
  }, [grant, base + '/vjmon/live/whep']);
  await br.close();
  console.log(JSON.stringify(res));
})().catch((e) => { console.error(e); process.exit(1); });
