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

## Round 3 (29 Dec): the system

The Director: "more elegant; it's a little odd; our north star is Pentagram, that level of execution for the
aesthetic". What that standard asks for:
- **Fixed proportions in a flexible system:** Paula Scher on The Public, recognisable "in any sans serif organized in
  the same way with the same proportions".
- **One tightly tracked grotesk for everything:** Experimental Jetset's Whitney identity.
- **Type and blocks as the grid itself:** frames, borders, columns.
- **Motion that follows the layout's own lines, with restraint.**

The odd things were tags of different sizes at loose positions, edges set by eye, heavy type at every size, too many
moves and too much texture. Round 3 holds everything to one system:
- **Grid:** 12 columns of 122 px with 24 px gutters and 96 px margins (title-safe), on an 8 px baseline. Every edge,
  tab and line of type lands on it.
- **Type:** the black-and-white TWO YEARS rules, and only those (Director: "too many weights, keep the simple weights
  and typefaces from the black-and-white Two Years").
  - Inter ExtraBold for display: #024 at 400 px, -0.045 em.
  - Inter Display ExtraBold for names: 88 px, -0.035 em, as `cards.py` sets them.
  - Inter Bold for every small line: status 52 px, meta 30 px, labels 24 px, at -0.02/-0.01 em.
  - All capitals. No label under 24 px, so all are legible on a phone at stream quality.
- **Tabs:** heights on the baseline (label 48, meta 56, name 128). Type is centred on its tab and hangs on the
  title-safe line.
- **Colour:** paper #F7F7F4, ink #0B0B0C and the #024 blue #1C2BE6. Spectrum opens on the #024's own blue; later
  editions move along the spectrum.
- **Motion:**
  - one move every two bars (4 s at 120 BPM), 0.9 s with a quintic ease-in-out, then a hold;
  - layers cascade by 70 ms;
  - tabs extend and retract along the grid's lines from the frame edge.
- **Film:** quieter. One 22 px slip a loop, grain 2.6, halation 0.22.
- **Cards:** one stepped stack in every set (label tab, name tab, a rule in A, meta tab), bleeding from the frame
  edge. Up next mirrors it at the right edge and stacks above the logo, which stays in the engine's corner.

## The sets

| Set | Lineage | Field | Blocks and type | Motion |
|---|---|---|---|---|
| A · Fog | the #024 draft, refined | paper white with the blue fog band (#E6EDFD → #7E9DFD → #1A2BE0 core) | white tabs on shared verticals (a 120 px grid at rest); CLUB66 forms an L with the number's tab from the frame edge; the status hangs in the tall block; Inter Display Bold | the number's tab and the rows step on every bar (120 BPM): 1.1 s eased moves, then holds, each row 0.15 s after the last; the fog breathes |
| B · Window | the reference's masking, our own composition | flat #1A2BE0, the #024's core | a giant #024 (Inter Display Black) printed under the field, seen only through three white windows | the windows slide on the bar; once a loop they line up and the whole number reads |
| C · Spectrum | the "type spectrum": one colour per edition | the edition's colour on a CLUB66 spectrum (ultramarine, violet, magenta, red, orange: `col=`) | a white staircase rising to the right, a 400 px #024 in its top step, the type riding the steps' edges | the risers step on the bar, cascaded |

Each set has:
- **Station screens:** Starting soon, Intermission, End screen.
- **An ident** of #024.
- **On-air cards** over the picture: Now playing and Up next.

On the cards:
- **Names** follow the engine's rule (`cards.name_lines`): one line if it fits, else two lines broken at a joiner
  (B2B, VS, &) or the middle space, else scaled to fit. Names are escaped.
- **Entrances:** tabs arrive as a sliver from the frame edge, then open, cascaded; tags wipe on.
- **The logo** stays in the engine's bottom-right corner; Up next stacks above it.
- **A's cards** carry the fog's #1A2BE0 core as a strip under the name.

## Film

`film.py` adds the distortion layer, on stills as on motion:
- **Motion blur:** a frame where anything moves is exposed eight times across a 180° shutter (`shoot.cjs`); a still
  frame once.
- **Frame slip:** once a loop, at the fastest moment of a move, the frame slips in the gate. The previous frame
  shows above a dark frame line.
- **Gate weave:** whole-frame and integer, held a few frames, so tabs never show sub-pixel seams.
- **Halation:** red-orange, from edges only, on the dark side of a bright edge.
- **Grain:** coarse, held two frames, lighter on light pages, so it holds up at stream bitrates.
- **Falloff:** 3% at the corners.

## Independent review (29 Dec)

Briefed with the #024 videos, the Type Spectrum screenshot and the Director's words. Each finding was checked in the
code before it was fixed.

- **Copying:**
  - The first B was too close to the Stuttgart poster: the ultramarine, two offset bands, the stacked date column.
  - The first C carried MOMAT's recipe: green, a grey stepped mass, vertical text, the arrow, the credit.
  - Both are replaced by our own compositions (Window, Spectrum).
- **Motion blur read as echo:** three exposures on fast snaps. Now eight exposures on moving frames, with slower
  eased moves.
- **Frame slips missed the moves:** they were scheduled by hand. Now one per loop, at a move's fastest moment.
- **The film pass dulled the fog:**
  - a 14% vignette (now 3%);
  - halation over all light areas (now edges only);
  - fine grain that broke up at stream bitrates (now coarse, held two frames).
- **The sub-pixel weave showed seams between tabs.** Now whole-pixel.
- **The cards were not production-ready:** names were hard-coded in B and C; long names ran over the logo; the logo
  was not awaited; Up next hid the logo; tags popped on. All fixed.
- **A's grid never closed at rest.** It now shares verticals, CLUB66 forms an L with the number's tab, and the
  status sits in the tall block.
- **The stripe proxy over-counted graphics.** It counted type and unrelated bands. `../../../visuals/studies/stripes.py`
  now also reports regular patterns: five or more pairs at a near-constant period. A's Starting screen has a regular
  pattern in 1% of columns; the raw count was 26%.
- **Open: "distortion in the frame translation".** It may also mean type distortion (squeeze, stretch, smear). For
  the Director.

## Make them

    node shoot.cjs 'set=A&screen=starting' 8 30 8 | python3 film.py --out A-starting.mp4
    node shoot.cjs 'set=B&screen=now&artist=DJ%20NAME&bg=file:///path/clip.webm' 0.0334 30 1 2.0 | python3 film.py --png B-now.png

- **Screens:** starting, intermission, end, ident, now, upnext.
- **`bg`:** a VP9 clip under the cards.
- **Rendering:** the page draws any moment exactly (`window.frameAt(t)`), so renders are frame-accurate and the
  loops are seamless (8 s, four bars).
- **Fonts:** Inter Display (SIL Open Font License), installed with the engine.
