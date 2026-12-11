# Offline textmode loops (upstream libraries, no new renderer)

Renders library-ready loops from the Director's own footage with the pinned upstream textmode.js 0.19.0 and
textmode.filters.js 1.3.1 (both MIT; the same digests as feature/upstream-visual-evaluation). Runs off-host on a
workstation in a headless browser, frame by frame. The result is an ordinary video clip that goes through
`platform/infra/gcp/load-loops.sh` (photosafe flash analysis, provenance), so the show engine is unchanged.

    ./fetch.sh                                   # pinned packages, digests verified; no npm scripts
    npm install --ignore-scripts playwright-core # drives the installed Chrome
    ffmpeg -i clip.mp4 -t 15 -an -vf "crop=iw:iw*9/16,scale=1280:720,fps=30,format=yuv420p" site/src.mp4
    node render.cjs site out/loop.mp4 "src=src.mp4&look=sampled&size=8&ramp=block" 15

Looks: `look=mono|sampled`, `size` (glyph px), `ramp=fine|block`, `fx=split,scan,vig,bloom,crt` with `amount`.
The page is served on loopback only and every other request is blocked. Only footage the Director owns or has
cleared goes in; vendor bundles and media are never committed.
