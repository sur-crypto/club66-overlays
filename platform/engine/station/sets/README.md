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

The odd things were tags of different sizes at loose positions, edges set by eye, too many weights, too many moves
and too much texture. Rounds 3 and 4 hold everything to one system (round 4 after an independent review, each finding
checked in code and in pixels):
- **Grid:** 12 columns of 122 px with 24 px gutters and 96 px margins (title-safe), on an 8 px baseline. Moving edges
  rest on column lines. A tab that holds type hugs it by the padding rule.
- **Padding rule, one for everything:** type hugs its tab, 16 px above and below (heights rounded up to the baseline),
  24 px at the side. Blocks inset their type 24 px.
- **Ink alignment:** type is placed by its ink, measured from the drawn letter, not by its box. The box includes side
  bearings and the last letter's tracking, which pushed #024 8 px past the margin. Measured on unfilmed frames:
  - every title-safe line at 96–97 px;
  - Window's number at 120–1799 inside windows at 96–1824;
  - Spectrum's CLUB66 and #024 on one line at 851;
  - Fog's number tab 24 px past the 4.
- **Type:** the black-and-white TWO YEARS rules, and only those (Director: "too many weights, keep the simple weights
  and typefaces from the black-and-white Two Years").
  - Inter ExtraBold for display (#024 at 400 px, -0.045 em) and the brand (64 px, -0.035 em, as the TWO YEARS
    screens set CLUB66).
  - Inter Display ExtraBold for names: 88 px, -0.035 em, as `cards.py` sets them.
  - Inter Bold for every small line: one size on the station screens, the TWO YEARS line (52 px, -0.02 em), so a
    label is 0.13 of the number's cap height, as in the #024 draft. On the cards: meta 30 px, labels 24 px.
  - All capitals. Proportional figures, as TWO YEARS. Word spaces are kept full width under the tight tracking, as
    the engine sets them.
  - Nothing under 24 px.
- **Colour:** paper #F7F7F4, ink #0B0B0C and the #024 blue #1C2BE6. Spectrum opens on the #024's own blue; later
  editions move along ultramarine, violet, magenta, CLUB66 red #FF1717 and orange. Green was dropped: green with a
  light stepped mass is MOMAT's recipe.
- **Motion:**
  - one move every two bars (4 s at 120 BPM), 1.0 s (two beats) on cubic-bezier(0.65, 0, 0.15, 1): slow away, a long
    settle; then a hold;
  - layers a 16th apart (125 ms);
  - tabs extend in one beat from the frame edge and retract the same way, and type wipes on with its tab;
  - idents hold, make one move at 2.0 s, and hold.
- **Film:** station screens only.
  - The slip happens once, in idents, mid-move. The holding loops have none: a dark line across a light page every
    8 s was about 75 flashes over a 10-minute hold.
  - Gate weave is re-rolled every half second; at 10 Hz it read as jitter.
  - Halation spreads only into dark areas wider than 13 px, never into type strokes, so ink stays black (it was
    browning small type to RGB 47,29,23). It is halved on paper pages.
- **Cards:** one stepped stack in every set: label tab, name tab, a rule in A, meta tab, bleeding from the frame edge.
  - Up next mirrors it at the right edge and sits on the logo's tab. The logo stays in the engine's corner and its
    tab bleeds off the edge like the others.
  - The cards carry no film: the engine composites them live over the programme, and a film pass there would need
    alpha video and would move the programme picture.
  - Up next shows the house time format, 21:40 PT.

## Helvetica, and the Director's four (30 Dec)

**The typeface.** The Director: "this isn't the Helvetica from our TWO YEARS mother, same weights".
- The TWO YEARS artwork and its station screens are set in Helvetica Neue Bold, one weight. `station-event.html` asks
  for it first for both its weights.
- Everything here had fallen back to Inter, because Helvetica Neue is not installed on the render or broadcast
  machines. A Monotype licence for those machines is the Director's open decision (`docs/ux/scorecard-2.md`). The
  copies on Drive are Apple's system files, licensed for Apple computers only.
- So the system asks for Helvetica Neue Bold first, wherever CLUB66 installs a licensed copy:
  - `local()` in `sets.html`;
  - `CLUB66_HELVETICA_BOLD=<path>[:index]` for the cards.
- Otherwise it uses TeX Gyre Heros Bold: URW's digitisation of Helvetica (the Nimbus Sans design), under the GUST Font
  License, from Ubuntu's `fonts-texgyre`, now in the engine server's install.
- One weight for every line, as the original. The display figures open to −0.03 em, where Helvetica's 0, 2 and 4 stop
  touching.

**The edition's colour.** Fog's core takes the edition's colour (`col=`: ultramarine for #024, then violet, magenta,
orange). The fog's tints are mixed from it, and Spectrum's field uses the same colour. Never red: CLUB66 red is "red
for the last sets".

**Night.** From midnight to 06:00 PT, Fog plays on an ink ground: look `fog-night`, switched by the engine
(`Worker._station_look`), only once each screen is off air.
- The fog glows in the edition's colour on black, and the tabs stay paper, so a dark set never cuts to a near-white
  frame: mean brightness about 0.2 instead of 0.7.
- CLUB66 and the number sit both on their tabs and on the ground. They turn from ink to paper exactly at the tab's
  edge: two copies, each clipped to its side.

**The bar (31 Dec).** In the 2027 looks, a 32 px paper band along the bottom of a set's picture
(`club66_engine/bar27.py`; Graphics > Bar · Crawl in Master Control):
- **The type:** micro meta, crawling right to left at 80 px a second.
- **The logo:** the CLUB66 logo, black, turning a full 360 degrees once a bar (2 s at 120 BPM) between the pieces of
  type.
- **Each pass:** first what the picture needs said (`visuals.bar_lead`), then one slot in turn: the edition (the
  event's line), or now playing with the next set.
  - **A camera picture:** its credit (place, credit, when). The top-left credit layer gives way to the bar only while
    the bar is on screen carrying that same credit; otherwise it shows as before.
  - **A stock clip whose licence needs a credit:** VISUALS · the credit. Without the bar such a clip does not air.
  - **Our own past footage** (an asset's `archive`: edition and date): FROM THE ARCHIVE · CLUB66 #019 · 14.06.2026,
    never passed off as live.
  - **CLUB66's own loops:** nothing extra.
- **At a cut:** the lead changes the moment the picture changes; the band starts again with the new lead whole at its
  left edge.
- **Where it never shows:** over the station screens, in an emergency, with Clean picture, or in the older looks.
- **The engine:** frames come from a small clock-paced pipeline, cut from pieces drawn once: 0.6 ms a frame, under
  2 % of one core at 30 fps.

**The station screens in the ident's language (31 Dec).** The Director, on the new ident: "beautiful". The same
vocabulary now runs through Starting soon, Intermission and End in every look, in `sets.html` with GSAP's SplitText:
- **Tabs open from slivers.** A tab runs out from its edge as an 8 px sliver, then a clip opens it from its middle onto
  its type, so the type never moves. It closes and runs back the same way.
- **Letters and figures.** The letters rise in their own masks as their tab opens. On Starting soon the edition number
  rolls up like an odometer inside its tab, and rolls away before the tab closes.
- **Fog's Starting soon builds from nothing**, as the ident does, breathes and slides, then closes. A beat of fog
  follows before it builds again. At night its 4 never spills: ink on the dark ground would vanish.
- **Window's** windows run out as clean paper slivers and open onto the number.
- **Spectrum's** type rises onto the steps.
- **The film layer** on the screens is now only the falloff, the dither and one deliberate frame slip per phrase. The
  row slices and the weave are gone (`film.py --lag 0 --weave 0`).

**The ident (31 Dec, redone).** The Director: "the idents won't have sound during broadcast when music is playing,
will they? I'm not a fan of the video; maybe use HTML to generate it so it's better." As first built, the ident was a
station screen with a sting; taken during a set, it would have replaced the music. Now:
- **No sound, ever.** The ident is a transparent overlay over a set's picture, a graphics layer like the cards. The
  visuals carry on underneath, and the sound bus is never touched (tested). There is no sting.
- **Only over a set's picture.** Between sets the station screens carry the brand; over them the ident doubled the
  number.
- **Made in HTML, with GSAP** (`ident.html`; GSAP 3.15.1 with SplitText and CustomEase, vendored and pinned in
  `vendor/`, free under GreenSock's standard licence). One master timeline is seeked frame by frame, so every render
  is exact. The choreography, on the bar at 120 BPM:
  - three paper slivers shoot out from the left edge, a 16th apart;
  - each opens from its middle onto its type: a tab never moves, a clip opens it, so the type stays put;
  - CLUB66 and the date rise letter by letter;
  - the edition number rolls up like an odometer from a blank to #024, landing on bar 2;
  - on bar 3 the group slides two columns and back, with one deliberate frame slip (the film's frame translation);
  - on bar 4 the letters drop and the figures roll away, each tab closes onto paper, and the slivers run back to the
    edge. Nothing is left over the picture.
  - No row slices, no weave, nothing on still type.
- **Files and playback.** `shoot_overlay.cjs` captures with transparency. `overlay.py` averages the exposures in
  premultiplied alpha, so motion blur leaves no dark fringe, and writes VP9 with alpha: `ident-<look>.webm`, about
  0.9 MB each.
- **In Master Control:** Graphics › Ident · Play once. The engine decodes the file into a full-frame layer in step
  with the clock (`Worker._ident_play`) and takes the layer off when it ends. Looks without their own ident refuse it.

**Posters.** `screen=poster&w=1080&h=1350|1920`, rendered by `poster.cjs` and `tools/build_posters27.sh` into
`docs/design/posters/`. Each look composes its own flat poster for 4:5 and 9:16 in the same system:
- Fog: its stack of tabs on the fog;
- Window: the whole number in one window;
- Spectrum: the staircase.

## The bumpers: design pass with two peers (30 Dec)

The Director: "design pass those videos with the peers, and the direction of your bumpers". Two independent peers
reviewed on-air reels of all three looks, briefed with the #024 draft, the Type Spectrum screenshot, the TWO YEARS type
rules and the Director's words:
- a Pentagram-level identity and motion designer, on direction;
- a broadcast designer and on-air QA lead, on craft as delivered (4,500 kbps, phones, layering).

Every finding below was checked in frames, measurements or code before it was fixed.

**Would have aired wrong:**
- **Wrong voice.** The #024 screens carried the TWO YEARS voice ("celebrating two years… eight artists over eight
  hours"). They now carry the approved station bed alone. Mastered to −41 LUFS, it plays at about −32 LUFS on air after
  the leveller's +9 dB maximum, the level it has under the voice. A voice for another edition needs its own approved
  lines.
- **Next set on the wrong screen.** The engine shows Next set over Intermission only: Starting soon stays clean
  (Director, 11 Dec). So Starting soon and the End screen have the whole frame again, and only Intermission is
  compact.
  - The compact layouts end by y 560, one 72 px row above Next set's stack (from y 637 with a name on two lines).
  - As TWO YEARS made its Intermission title one line for the same reason.
- **Idents ending on an empty field.** Window's and Spectrum's ended on the colour alone. All three now start at once
  and end on the mark: 8 s, four bars.
- **Ghost CLUB66.** Fog's ident showed CLUB66 twice as it faded. Now CLUB66 stays where it is and its tab runs in and
  out under it.
- **Slivers in Window.** Window left slivers of the #, because a cut was tested against whole letters. Each window now
  tests its cuts against the ink in its own rows (64 px either side).
- **Red in the spectrum.** It is gone: CLUB66 red is the "red for the last sets" signal.
- **Edge lines from the weave.** It wrapped the opposite edge round, drawing 1 px lines along the frame. It now shifts
  with the edge pixels repeated.

**Direction:**
- **A phrase, not a toggle.** Each loop is one phrase of 12 bars (24 s at 120 BPM), seven to a 168 s file. It carries
  the #024 draft's motion, which the toggling loops had lost:
  - the group's slide, type and all, two columns and back;
  - the type-led page: tabs pull back, and the number grows to the page and shrinks back into its tab.
- **Each screen has a role:**
  - Starting soon builds row by row, a beat apart.
  - Intermission breathes, slides, turns to the page and back.
  - The End rests on the page: CLUB66, the big number and one data line, as TWO YEARS.
  - Outside the slide only tab ends move; type travels only with the group.
- **Window** reads whole with no seams: the three windows close into one. They open into fragments on a 24 s sequence
  (three different cuts).
- **Spectrum** steps through six configurations; the End moves every 8 s rather than every 4.
- **Distortion in the frame translation, only while something moves.** Bands of rows (24–48 px) show the frame one or
  two frames back, so a moving edge breaks into offset slices, as the draft's transitions do. At rest the frame is
  clean: no weave, nothing on still type.
- **Halation stays off the ink.** It had browned black type.
- **Dither:** a fixed half-code dither keeps the fog's gradients from banding.

**Cards** (engine, `cards27.py`, `playout.card_motion_points`):
- **Motion.** The cards slide in from their edge at full opacity, the full width, over 500 ms on the design's ease
  (cubic-bezier(0.65, 0, 0.15, 1)), and back out over 400 ms. The 450 ms fade had made the opaque tabs see-through.
  Every other look keeps its fade.
- **Type sizes.** Names at the TWO YEARS cards' sizes: 96 px on Now playing and Next set, 52 px on Up next.
- **Next set** has a 30 px label and its time at 52 px, so the countdown reads on a phone (it was about 6 px tall at
  390 px wide).
- **Up next** sits on the artist card's baseline (984): the engine hides the corner bug while it is on.
- **Size ladder.** CLUB66 is 64 px in every look. The URL is 30 px. The status line and date are the TWO YEARS 52 px
  line.

**Raised for the Director (not done):**
- **Wiring the ident into the engine,** with a short sound sting landing on the kick.
- **A dark ground for late in the night.** Fog's paper is near a white frame after a dark set: mean brightness 0.68
  against 0.16 for the programme.
- **4:5 and 9:16 posters** of each screen, for "flat".
- **The edition's colour as Fog's core.**

## In the engine (29 Dec)

The Director, on the round-4 reels: "add all 3". All three are on-air looks in Master Control (2027: Fog, Window,
Spectrum), beside the Poster looks. Each covers the cards and its own station screens.

- **Cards** (`club66_engine/cards27.py`): the artist card, "Next set", Up next, the partner credit and the camera
  credit, drawn as this system sets them.
  - Same grid, padding rule and ink alignment (measured from the rendered glyph), and the TWO YEARS faces letter by
    letter, as the engine's TWO YEARS cards are drawn.
  - The type sits in its own tab over any picture: ink on paper 18.3:1, white on the #024 blue 8.3:1. No scrim and no
    halo.
  - Each graphic stands in its corner: the card and Next set bottom left, Up next bottom right on the card's baseline (the engine hides the corner bug
    while it is on),
    the partner credit top right, the camera credit top left.
  - A name on two lines is spaced by its ink: the design's 0.86 em, or more where an accent or a descender needs it
    (AÏSHA under CHANDLER).
  - The cards are still images. The engine brings them on with its own fade and a 40 px slide in from their edge, so a
    tab's end never shows; the tabs' own extend-and-retract motion stays in the design file.
  - The partner layer reaches the frame's right edge now, so the credit's tabs can bleed off it. The older looks'
    credits are drawn 80 px further in, on the same frame pixels as before (checked for all of them).
- **Station screens** (`tools/build_station_sets27.sh '#024' '22.01.2027'`): Starting soon, Intermission and End
  screen in each look, from this file.
  - Each is one 24 s phrase with the film layer, repeated to 168 s by stream copy, with the approved station bed alone
    (see the design pass above). BT.709, tagged.
  - No grain in these files: it made each 168 s file 130 MB or more, and the programme's encoder would spend its
    bitrate on it.
  - Every file is checked for flashing before the manifest names it.
  - Intermission leaves the lower left to "Next set" (nothing below y 560). Fog sits from the top margin there.
    Window puts CLUB66 and the status on one header line. Spectrum's staircase is mirrored, descending from the top
    left, so the lower left is the edition's colour.
  - The words are the event's edition and date, passed in, never invented.
- **What follows the look:** the station screens change to the look's own once each is off air (as the red look's).
  "Red for the last sets" still turns any look red.
- **Not changed:** the corner bug, which is the station's fixed watermark. A redrawable bug in a tab per look would
  need a change to the compositor.

## The sets

| Set | Lineage | Field | Blocks and type | Motion |
|---|---|---|---|---|
| A · Fog | the #024 draft, refined | paper white with the blue fog band, its core under the number's tab | white tabs hugging their type: CLUB66 forms an L with the number's tab from the frame edge; the date tab, the tall block and the strip share one vertical on the columns; the status hangs on it, on the date's line | the number's tab steps from hugging the 4 to a column line (the 4 spills onto the fog), the shared vertical a 16th behind; the fog breathes; the ident ends on TWO YEARS' own page (brand, the big number, one line) |
| B · Window | the reference's masking, our own composition | flat #1C2BE6, the #024's blue | a #024 sized by its ink to the windows' measure, seen through three white windows on the column lines; no cut leaves a sliver of a letter under 64 px; CLUB66 top-left, one line bottom-left | whole for two bars, then windows for two bars, each a 16th apart; the ident opens on the windows and closes on the whole number |
| C · Spectrum | the "type spectrum": one colour per edition | the edition's colour (`col=`) | a white staircase rising to the right; CLUB66 and a 400 px #024 on one hang line in the top step; the date in the middle step, the status and CLUB66.TV in the bottom one; the type stays still while the steps move around it | the risers step on the bar, a 16th apart |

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
