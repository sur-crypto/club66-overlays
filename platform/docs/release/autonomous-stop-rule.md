# Autonomous engineering action on show night — DRAFT for Sophia's review and the Director's sign-off

Status: DRAFT. Not in force. Until it is signed, engineering only alerts, and acts only on Eron's word (audit §22).
Show: 18 December 2026, 19:00 PST, about 8 h, 15 s safety delay. One operator (Eron), engineering backup (Adrian).

## 1. What engineering may do without the Director's word

Only these actions, and only the smallest one that removes the hazard:

| Step | Action | Effect |
|---|---|---|
| A | **Dump** | Replaces the material still inside the 15 s delay with the slate. Programme continues. |
| B | **Safe** (Emergency page) | Picture and sound go to the station slate and safe sound. Output stays connected. |
| C | **Stop** | Output stops (latched). Only when A/B cannot contain the hazard. |

Never, under any circumstances: **Resume**, **Take**, Auto, Reconnect, source or running-order changes, destination
changes, going public, or any edit to the programme. Engineering never restores output; only the Director resumes.

## 2. Triggers (exhaustive and objective — nothing else qualifies)

T1. **Flash hazard.** The programme shows flashing that fails the photosafe rule (≥ 3 flashes/s in any grid cell),
    measured or plainly visible on the pre-delay monitor, and about to clear the 15 s delay.
T2. **Prohibited material confirmed.** Material the Director or staff have already marked as prohibited (a killed
    source, a withdrawn clip, a revoked artist) is on the pre-delay programme despite the kill. Not a judgement about
    taste, quality or editorial suitability: engineering never acts on content judgement.
T3. **Unrecoverable broadcast hazard.** A technical fault that sends harmful output to viewers and cannot be fixed
    by waiting: e.g. a sustained full-level noise burst or audio above -3 dBTP for more than 5 s, or a corrupted
    picture that strobes. Ordinary faults (black, silence, freeze, artist dropout, destination loss) are NOT
    triggers: the engine's own fallbacks handle them, and engineering alerts only.

## 3. Reaching the Director first

1. Alert Eron at once on the channels engineering actually has: the engineering chat (Eron's primary channel on
   show night) and the Master Control alert banner. Engineering cannot place phone calls or texts; Eron keeps his
   phone with him, and his number is held privately, never written in these documents.
2. Wait for his answer up to the grace window:
   - **T1 / T2 with the material less than 15 s from air:** no wait. Use step A (Dump), or B (Safe) if Dump cannot
     contain it, at once, then keep alerting.
   - **T3, and T1/T2 not yet near the delay boundary:** wait up to **2 minutes**. If he has not answered, take the
     smallest step that contains the hazard.
3. Step C (Stop) only if A and B have not contained the hazard and Eron still has not answered.

## 4. Audit trail

Every autonomous action is written to the engine audit (`c66 audit`) with:
- the trigger (T1/T2/T3);
- the evidence: a frame or measurement saved by show-watch;
- the alert times;
- the action taken and its time.

The same entry goes to Eron in the engineering chat at once, and into the show report.

## 5. Questions for the Director

- Include T2 at all? You said "never for content". T2 covers only material already killed or withdrawn, not judgement.
- Is the 2-minute window right?
- Alert channels: settled 11 Dec. Engineering chat first, then the Master Control alert banner.
