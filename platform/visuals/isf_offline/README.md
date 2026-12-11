# Offline ISF loops (VIDVOX ISF-Files through the existing JS ISF renderer)

Pinned `interactive-shader-format` 2.8.1 (ISC) runs the inspected VIDVOX shaders (MIT, commit 395072d, blob IDs
checked by `fetch.sh`) in a headless browser over the Director's footage, frame by frame. A virtual clock in the page
(Date.now advances exactly 1/30 s per frame) keeps time-based shaders correct offline; canvases are opaque.
Same harness as `../textmode_offline/render.cjs` (loopback only, every other request blocked).

    ./fetch.sh
    node render.cjs site out.mp4 'src=clip.webm&chain=[["Chromatic Aberration.fs",{"amount":0.03}]]&mod=[[0,"amount",0.01,0.06,7]]' 15

`chain` is a JSON list of [shader file, {input: value}]; `mod` gives slow cosine modulation [step, input, min, max,
period s] (no audio coupling). Output is an ordinary clip for `load-loops.sh` (photosafe). Bad TV and Broken LCD stay
held (attribution/flicker review). Engine unchanged.

Attribution (kept here per the MIT notices; no on-screen credit, Sophia ruling, audit §22): Chromatic Aberration and
Circular Feedback Mask by VIDVOX; Channel Slide by zoidberg; ISF-Files © VIDVOX, MIT. Renderer: interactive-shader-format
(msfeldstein), ISC.
