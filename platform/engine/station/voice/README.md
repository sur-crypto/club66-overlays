# Station voice (Director, 11 Dec): synthetic ident lines for the station screens

Voice: Piper `en_GB-cori-high` (dataset licence: public domain; Piper is MIT). It is a generic synthetic voice and
imitates no real person. Settings: `--length-scale 1.08 --sentence-silence 0.45`. "Club sixty-six" is written out
so it is read correctly. The Director chose the wording after auditions: "This is Club sixty-six, celebrating two
years" on every screen, because "two" said on its own sounded wrong.

| Screen | Line |
|---|---|
| Starting soon | This is Club sixty-six, celebrating two years. We begin shortly. |
| Intermission loop | This is Club sixty-six, celebrating two years. Back shortly. |
| End | This is Club sixty-six, celebrating two years. Thank you for listening. |

Plan, for Wednesday's challenger build; Sophia reviews it before air:

- Each 14 s station loop becomes 12 loops long (168 s; the picture is stream-copied, so it is unchanged and still
  seamless).
- A new soundtrack: an original quiet bed that loops seamlessly, plus the screen's line once per cycle. The bed is
  levelled to the programme target (−14 LUFS integrated, −1 dBTP), and the voice sits clearly above it.
- Suggested line in the show description: "station voice is synthetic".
- Dead-air alerts stay off on station screens (86278f1), with or without the voice.

Render: `echo "<line>" | piper -m en_GB-cori-high.onnx --length-scale 1.08 --sentence-silence 0.45 -f ident-<screen>.wav`
