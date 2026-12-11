# Engineering action on show night without the Director's word — DRAFT v2 for Sophia's review and the Director's sign-off

Status: DRAFT, not in force. Until it is signed, engineering only alerts, and acts only on Eron's word (audit §22).
Show: 18 December 2026, 19:00 PST, about 8 h, 15 s safety delay. One operator (Eron), engineering backup (Adrian).

**Director's intent (11 December, in chat).** The emergency rule is for an on-camera content emergency, for example an
artist exposing themselves. For technical trouble, engineering's job is to keep the show running, not to stop it.
This replaces v1, which made Stop a technical last resort and excluded content.

## A. Content emergency: act at once, no waiting

**Trigger.** A live artist's picture shows one of the following:
- sexual exposure (genitals, or a sexual act);
- graphic violence or self-harm;
- other plainly illegal content.

It is not about taste, language, quality or editorial judgement. Those are never triggers.

**Action, at once, without waiting for an answer.** The 15 s delay means it has not reached viewers yet.
1. **Kill** that artist's source. Their picture and sound go to the standby loop. The kill holds until the Director lifts it.
2. **Dump** the delay. The material still inside the 15 s window is replaced with the slate, so the exposure never airs.
3. Alert Eron in the engineering chat and on the Master Control banner, and log it (see C).

Engineering does not restore that artist, take another artist, or touch the running order. What happens next is
entirely the Director's call. **Stop** is used only if Kill and Dump fail to contain it.

## B. Technical trouble: keep the programme running

The engine already handles most faults on its own: a frozen or lost picture goes to the standby loop, lost sound
goes to the safe sound, and Twitch gets bounded reconnects. Engineering alerts Eron for every fault, then, if the fault
is still there, may do only these routine recovery steps. The wait depends on the fault (Director, 11 December: two
minutes is too long; viewers leave after about 30 s of dead air):

| Fault | Recovery engineering may do | Wait for an answer |
|---|---|---|
| Twitch reconnects exhausted (engine waiting for an operator; the stream has already been down about 3 min) | **Reconnect** | none |
| Engine crashed and systemd did not restart it | **Start the service** (it comes back Stopped; nothing is resumed) | none |
| Picture dead or frozen and the engine has not fallen back | **Standby loop** on air | 30 s |
| Sound dead or silent and the engine has not fallen back | **Safe sound** on air | 30 s |

Engineering's own reaction time is about 30–60 s after the fault starts: show-watch checks every 30 s, and each
action takes a few seconds. The engineering chat is the Director's fastest line to engineering.

Never, without the Director's word:
- Resume after a Stop;
- take an artist;
- Auto, running-order or destination changes;
- Mixcloud on or off;
- going public;
- any edit to the programme.

**Stop is never used for technical trouble.**

**Note for review.** Sophia's ruling (audit §22) said "no autonomous Resume or Take". B allows two narrow takes, the
standby loop and safe sound, and a Reconnect. It never allows Resume, and never allows an artist to be taken.
This follows the Director's intent and needs her review.

## C. Alerts and audit trail

**Alerts.** The engineering chat first (the Director's primary channel on show night), then the Master Control alert
banner. Engineering cannot place phone calls or texts. The Director keeps his phone with him; his number is held
privately and never written in these documents.

**Audit.** Every action without the Director's word is written to the engine audit (`c66 audit`) with:
- the trigger;
- the evidence, either a frame or measurement saved by show-watch;
- the time of the alert;
- the action taken and its time.

The same goes to the Director in the chat at once, and into the show report.

## D. Settled

Waits in B: none for Reconnect and service start; 30 s for the standby loop and safe sound (Director, 11 Dec).
