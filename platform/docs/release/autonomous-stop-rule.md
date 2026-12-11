# Engineering action on show night without the Director's word — v3 (Sophia: cleared with conditions; awaiting Director sign-off)

Status: **NOT IN FORCE** until the Director signs below. Until then engineering alerts only and acts only on Eron's
word, including at the 11 December rehearsal (audit §22, §23).

Show: 18 December 2026, 19:00 PST, about 8 h, 15 s safety delay. One operator (Eron), engineering backup (Adrian).

**Director's intent (11 December).** The emergency rule is for an on-camera content emergency, for example an artist
exposing themselves. For technical trouble, engineering's job is to keep the show running, not to stop it.

## A. Content emergency: act at once, no waiting

**Triggers.** A live artist's picture shows one of these:
- sexual exposure (genitals, or a sexual act);
- graphic violence or self-harm;
- other plainly illegal content.

These are never triggers: taste, language, quality, editorial judgement.

[DIRECTOR TO DECIDE: add a fourth trigger, a live artist's camera producing a severe flashing or strobe hazard of more
than 3 flashes per second? Stop is not used for technical trouble, so without it this case would be handled only as a
fault.]

**Action, at once, without waiting for an answer.** The 15 s delay means the content has not reached viewers yet.
1. **Kill** that artist's source. Their picture and sound go to the standby loop. The kill holds until the Director lifts it.
2. **Dump** the delay. The material still inside the 15 s window is replaced with the slate.
3. Alert Eron and log the event (see C).

Engineering does not restore that artist, take another artist, or touch the running order. What happens next is
entirely the Director's call. **Stop** is used only if Kill and Dump fail to contain it.

**Detection is best effort, not an automatic filter.** This section depends on engineering seeing the content in time:
- live observation of the pre-delay picture;
- show-watch, which checks only every 30 s against a 15 s delay.

Some content may not be seen before it airs.

**Evidence: none.** For a content emergency, engineering never saves, stores or sends a frame or screenshot: not in
show-watch, the chat, Drive, or the show report. show-watch saves what viewers see (after the delay) every 30 s. After any content emergency, engineering runs
`show-watch.sh purge` at once: every saved frame is deleted unopened, in case the content reached air before it was
caught. Engineering does not open, copy or forward any frame from that window. Only the text record in C is kept.

## B. Technical trouble: keep the programme running

**Scope.** This section applies only to unintended faults during an active programme. Engineering never presses
Reconnect, takes the standby loop or takes the safe sound in these situations:
- while the engine is in Stop state;
- against an intentional Director Kill, Stop or End screen.

The engine already handles most faults itself:
- a frozen or lost picture goes to the standby loop;
- lost sound goes to the safe sound;
- Twitch gets a bounded number of reconnects.

Engineering alerts Eron for every fault. If the fault is still there after the wait below, engineering may do only
these steps. The waits were set by the Director on 11 December: 2 minutes was too long, because viewers leave after
about 30 s of dead air.

| Fault | Recovery | Wait |
|---|---|---|
| Twitch reconnects exhausted (engine waiting for an operator; stream already down about 3 min) | **Reconnect** | none |
| Engine crashed and systemd did not restart it | **Start the service** (it comes back Stopped; nothing is resumed) | none |
| Picture dead or frozen, and the engine has not fallen back | **Standby loop** on air | 30 s |
| Sound dead or silent, and the engine has not fallen back | **Safe sound** on air | 30 s |

**One attempt only.** If a Reconnect or fallback take does not clear the fault, engineering alerts the Director and
stops there. No retrying in a loop.

Engineering reacts about 30–60 s after a fault starts: show-watch checks every 30 s, and each action takes a few
seconds. The engineering chat is the Director's fastest line to engineering.

Never without the Director's word:
- Resume after a Stop;
- take an artist;
- Auto;
- running-order or destination changes;
- Mixcloud on or off;
- going public;
- any edit to the programme.

**Stop is never used for technical trouble.**

## C. Alerts and record

**Alerts.**
1. The engineering chat (the Director's primary channel on show night).
2. Then the Master Control alert banner.

Engineering cannot place phone calls or texts. The Director keeps his phone with him. His number is held privately
and is never written in these documents.

**Record.** Every action taken without the Director's word goes to the engine audit (`c66 audit`), to the Director in
the chat at once, and into the show report.
- **Section A (content):** text only.
  - time (UTC and PST);
  - the artist or source slot;
  - the trigger category;
  - the actions taken (Kill, Dump, and whether Stop was needed);
  - confirmation that the dump cleared before air.
  - **No frames.**
- **Section B (technical):** may include a show-watch frame or measurement.
  - the fault;
  - the evidence;
  - the alert time;
  - the action and its time;
  - whether it cleared the fault.

## Sign-off

Reviewed: Sophia Weiss, 11 December 2026. CLEARED WITH CONDITIONS; the conditions are folded in above (v3).

Effective: on the Director's signature, for the 18 December show only.

Director: ______________________ (Eron Surdam)   Date: __________
