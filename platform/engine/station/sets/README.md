# CLUB66 broadcast graphics, 2027 direction (design exploration)

The Director's reference is the #024 piece (22.01.2027; 4:5 and 9:16). It is in the "type spectrum" language of the
posters in the Director's 29 Dec screenshot. In the Director's words: "it's not finalized, maybe research his
aesthetic and make better sets", "type spectrum aesthetic both flat and motion", and "there's a layer of distortion
that's perhaps missing in the frame translation, as film too, as per the aesthetic".

**Status:** proposed, for the Director's choice. Nothing here is used on air. The engine's cards (`cards.py`) and
station screens are unchanged.

## The language (research, 29 Dec)

- **Posters in the screenshot:**
  - the MOMAT Crafts Gallery's "Where design is found" (Tokyo, 2019);
  - Intercouleur's poster for "Most people are wrong about things" (La Salle de Bains, Lyon, 2018);
  - a Der Sommer in Stuttgart festival poster (Festival für neue Musik). The festival's 2025 poster by H A N D was
    named one of the 100 best posters of 2025.
- **Lineage:** the Swiss/International Typographic Style, rational grids and sans-serif type.
- **Motion precedents:** the strongest work in this vein moves the grid itself, with tiles sliding to reveal or mask
  the type. Examples are Studio Dumbar's North Sea Jazz and Design in Motion identities, and Baxter & Bailey's London
  Soundtrack Festival.
- **What carries it:**
  - **Field:** one flat, saturated colour field, or the #024's soft fog.
  - **Blocks:** white or grey blocks on an asymmetric grid, cropped by the frame's edge.
  - **Type:** grotesk, hung on the blocks' edges and corners. One huge element against tiny information.
  - **Masking:** blocks that move as their own layer and mask the type, so type can spill off a block onto the
    field.
- **For broadcast:** opaque blocks keep type readable over any picture, with no scrim.

## The sets

| Set | Lineage | Field | Blocks and type | Motion |
|---|---|---|---|---|
| A · Fog | the #024 draft, refined | paper white with the blue fog band (#E5EDFD → #7596FD → #1A2BE0 core) | white tabs; Inter Display Bold; the number's tab moves as its own layer and cuts through the type | the rows step sideways on every bar (120 BPM), each row a little after the last, which leaves the reference's stepped fragments; the fog breathes |
| B · Field | Der Sommer in Stuttgart | flat ultramarine #1424F0 | white bands; large Inter Display Regular; field-coloured masks clip the type | the masks slide on every bar; they clip only the top of a line or a line with no descenders, so no letter changes |
| C · Signal | MOMAT, La Salle de Bains | signal green #12D21F (vermilion #FF3B14 and blue #1424F0 by edition: `col=`) | a light-grey stepped mass; small Inter Display Bold hung in its notches; a vertical line | the mass's edges step on every bar and the type rides them |

Each set has:
- **Station screens:** Starting soon, Intermission, End screen.
- **An ident** of #024.
- **On-air cards** over the picture: Now playing, Up next, and the CLUB66 logo (the engine's logo.png, recoloured).

On the cards:
- **Title-safe:** all type sits inside it (96 px); only blocks bleed off the frame.
- **Up next** takes the logo's corner, as on air.

## Film

`film.py` adds the distortion layer, on stills as on motion:
- **Motion blur:** each frame averages three sub-frames across a 180° shutter.
- **Frame slip:** on each move the frame jumps, as film slipping in the gate, with the dark frame line showing at the
  seam.
- **Gate weave:** a slight constant wander, drawn in the page.
- **Halation:** warm, where white meets colour.
- **Grain:** fine, strongest in the midtones.
- **Falloff:** slight.

## Make them

    node shoot.cjs 'set=A&screen=starting' 8 30 3 | python3 film.py --sub 3 --out A-starting.mp4
    node shoot.cjs 'set=B&screen=now&bg=file:///path/clip.webm' 0.0334 30 1 2.0 | python3 film.py --png B-now.png

- **Screens:** starting, intermission, end, ident, now, upnext.
- **`bg`:** a VP9 clip under the cards.
- **Rendering:** the page draws any moment exactly (`window.frameAt(t)`), so renders are frame-accurate and the
  loops are seamless (8 s, four bars).
- **Fonts:** Inter Display (SIL Open Font License), installed with the engine.
