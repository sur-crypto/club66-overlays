# Development batch, 20 December 2026: portal UX, photosensitivity, privacy

Engineering: Adrian Laurent. Branch `claude/club66-broadcast-platform-npwhhj`; club66.tv changes as patches in
`docs/club66tv-dev/` (not pushed to the club66tv repository, so nothing can deploy). **Development only: nothing here
is deployed or published.** The Director's instruction (20 Dec): "Keep all changes in development. No publication to
club66.tv."

## What is in it

| Area | Change | Commits |
|---|---|---|
| club66.tv | Terms 03A, the reviewed final text; a warning before the live picture (CONTINUE / AUDIO ONLY / MORE INFO), no Twitch script or picture until a choice; audio-only mode (picture covered, Twitch audio rendition, animations and transitions off, chat and archive video hidden, one tap to sound); reduced motion respected; the loader no longer flickers 10 times a second | patches 0002, 0004 |
| club66.tv | Privacy notice draft matching the portal (01, 02, new 02B, 04, 05) | patch 0003 |
| Portal: staff | Show night (both lanes, now and next with countdowns, live status every 3 s, cues only in the artist's window, refused on the server outside it); Event Studio section bar and unsaved-changes guard; programme end time; checked milestones say how they got their status; one filter component; dates echoed in one format; engine names in words; page names match the menu; phone strips keep the chosen item in view and fade only real edges | cac0c88, a17f780, final fixes |
| Portal: artists | Own time first with the whole range; green room leads with when it opens, status panel when open, meter only with signal; one filled main button per page; signup optional fields grouped; approved file shows one verdict; readiness checklist; VJ sees the music in their slot | f00771e, 0df7547, c0cb0bd |
| Privacy in code | Deletion on request (`python3 -m club66_sync.forget --email … [--apply]`); housekeeping (old sign-in links and sessions, idle rate-limit keys); access log without secrets; 30-day journal (server setup); whole-broadcast recording rule (off unless set); the green-room sentence follows the setting | 5612ba9, 5e7ba8c |

Tests: portal 115 pass; engine and tools 250 pass. club66.tv: browser checks with the station and Twitch stubbed
(`docs/club66tv-dev/shots/`), all passing.

## Final audit (66 captures, `docs/design-audit/report.md`)

| Check | Before the UX work | Final |
|---|---|---|
| Axe rules failed (WCAG 2.2 A/AA) | 0 | 0 |
| Text under 12 px | 2115 elements | 6, all in Event Studio's miniature on-air preview (names shrink to fit, as on air) |
| Targets under 24 px | 6 | 0 |
| Focus not shown | 11 | 0 |
| Console errors | 8 | 0 |
| Sideways scroll / 200% zoom reflow failures | 1 / 1 | 0 / 0 |
| Worst layout shift | 0.128 | 0.023 (Master Control on a phone) |
| Worst largest paint, throttled phone | — | 1.37 s (Master Control on a phone); portal pages 0.40–0.57 s |

The last 13 captures (Show night, artist homes, green rooms, signup detail) were re-taken after the final time-format
fix; all clean.

## Independent scores (new reviewer each time; screenshots and code only)

| Review | Artist portal | Staff pages |
|---|---|---|
| Before the UX work | 57 | 47 |
| Re-score 2 | 76 | 58 |
| Re-score 3 | 72.5 | 58.5 |
| Re-score 4 | 70 | 60 |
| Final (this batch) | 73 | 63 |
| Round 2 review | 73.5 | 59 |
| Re-score after the round-2 fixes | 70.5 | 57.5 |
| Round 3 review | 74.5 | 64 |
| Round 5 review (live states captured) | 73.5 | 65.5 |
| Round 6 review | 71.5 | 67 |
| Round 7 review | 74.5 | 65 |
| Round 8 review (after the five design decisions) | 79.5 | 70.5 |
| Round 9 review | 79.5 | 68.5 |
| Round 10 review | 79.5 | 70 |
| Round 11 review (after amendment 01: Studio in tabs, live first on phones) | 74.5 | 65.5 |
| Round 11 re-score (after the review's fixes) | 76 | 66 |
| Round 11 third review (after the re-score's fixes) | 75.5 | 64 |
| Round 11 fourth review (after the third review's fixes) | 81 | 73.5 |
| Round 12 review | 79 | 72 |
| Round 13 review (after the round-12 structural items) | 79 | 70 |
| Round 14 review (after the round-13 fixes) | 74.5 | 71 |
| Round 15 review (after the round-14 fixes) | 79.5 | 71.5 |
| Round 16 review (after the round-15 fixes) | 75.5 | 70.5 |
| Round 17 review (after the 22 Dec larger items) | 80.5 | 73 |
| Round 18 review (after the final-schedule email rule) | 76 | 73 |
| Round 19 review (after the round-18 fixes) | 78 | 75 |
| Round 20 review (after the round-19 fixes) | 76 | 72 |
| Round 21 review (after the round-20 fixes) | 74 | 69.5 |
| Round 22 review (after the round-21 fixes) | 78 | 75 |

Accessibility and Performance are capped at 3 of 5 until there is human, screen-reader, WebKit and Firefox testing,
so the most either surface can score is 92. The final review's quick findings were fixed after it scored (below); they
are not re-scored.

## Fixed after the final review

Audit record contradicted the Show night fix (report numbers now from the re-run; stale screenshots removed); Show
night rows aligned, a large clock and each lane's next change with a countdown; one set of verbs for tests and
soundchecks; the next-step button says where it goes; Event Studio's preview shrinks long names to fit as the engine
does; phone strips fade only an edge with more beyond it; the signup deadline says "end of day Pacific"; own-time
ranges share AM/PM and never break inside a time; the VJ music line names its zone; the green room puts own time first; Pacific time ranges stay on one line; Show night counts down in days when the show is days away.
club66.tv: one tap to sound, early presses not lost, focus to the warning on SHOW VIDEO, 12 px and 44 px buttons,
new-tab mark, honest audio-only wording, no autoplay under reduced motion.

## Outstanding (not done)

1. No human usability sessions, screen reader, WebKit or Firefox runs.
2. Programme has no live states: no now-line, conflict, absent or extended marks; editing is in the list below the
   timeline (design audit finding 3). Master Control has no programme clock (finding 1).
3. Owner and status fields on Tracker and Signups save by reloading the page (focus is lost; WCAG 3.2.2 risk).
4. Event Studio is still one long page with separate saves (now with a section bar and an unsaved-changes guard).
5. Two places edit the running order (Signups and Programme) and two make the next show (Event Studio and Programme).
6. ~~Tracker and Event Studio are very long on phones.~~ Done in round 2 (Tracker 3,740 → 1,611 px, Event Studio
   6,288 → 984 px at 390 px wide).
7. Audit captures are resting states: no form errors, saved notices, upload in progress, connected or on-air green
   room, More menu or Find palette.
8. Brand tokens: the warm off-white ink in `base.html` is overridden by pure white; one should go (Director's call).
9. club66.tv countdown assumes "last Saturday, 4 PM Pacific"; the portal's cadence is "second-to-last Friday, 7 PM";
   the station API's next event overrides it when published.
10. club66.tv logo renders clipped in the test browser on `main` too: check on the live site.
11. Audio-only relies on Twitch offering an audio-only rendition; checked with a stub, not against Twitch itself.
12. Retention for signups and files of past shows is not set (kept until deletion is asked for).
13. Deletion on request is a command-line tool, not a staff page.

## Before release: legal review

1. **Terms 03A / PHOTOSENSITIVITY**: the reviewed final text (patch 0002).
2. **The pre-playback warning wording** ("This transmission may contain flashing lights, strobe effects and rapidly
   changing visual patterns.") and the audio-only panel ("The picture is hidden and animations are off.").
3. **Privacy notice draft** (patch 0003): 01 what the artist portal collects; 02 storage in the United States
   (Oregon) — a transfer question for European artists; 30-day server log; 02B the whole-broadcast recording kept up
   to 30 days; 04 the service providers named; 05 a reply within one month, Mixcloud removal included.
4. **The signup line** "By signing up you accept the CLUB66 terms. Privacy says what we keep and why." (sign-in-wrap
   wording; there is no tick box).
5. **A VJ's name and email entered by someone else** (the musician), and the invitation email to them.
6. **The audience list imported from club66.tv forms** as confirmed, without a new confirmation email.
7. **Staff alert emails** carry an artist's email, city and VJ details through the email provider (Resend):
   keep, or send a link only.
8. **Twitch and Mixcloud Live may keep their own recording** of the stream ("store past broadcasts"): outside the
   30-day rule; check the settings and say so in 02B if they stay on.

## Before release: the Director's approval

1. **Merge and deploy club66.tv** patches 0002–0004 (after legal sign-off). Patch 0001 is superseded by 0002's text.
2. **Switch on the recording rule** (`ARCHIVE_PROGRAMME_DAYS=30` when running `infra/gcp/bootstrap.sh`, and
   `SYNC_ARCHIVE_PROGRAMME_DAYS=30` for the portal). It deletes whole-broadcast recordings and their segment logs 30
   days after upload, including TWO YEARS' if the archive was on (about 18 January). Without it, privacy 02B is untrue
   and the green room says the recording is kept.
3. **Deploy the portal** at a pinned commit, with the usual checks. It includes the access-log redaction,
   housekeeping (it deletes sign-in links and sessions older than 30 days on its first run), Show night and every page
   change above.
4. **Apply the 30-day journal limit** on the portal server (in `infra/gcp/sync/bootstrap-sync.sh`; on the existing
   server it needs to be run there once). It deletes journal entries older than 30 days.
5. **Who may run deletion on request** (`club66_sync.forget`), and how a request reaches them.
6. **Design choices made under "do everything"** that change the look or the habit: the artist's own time first
   with Pacific second; one filled button for a page's main action (club66.tv's buttons are all outlined); signup's
   optional fields behind "More about you"; Show night in the staff menu (for directors, Publishing moves to More).
7. **Retention for past shows' signups and files** (none is set).

## Round 2 (Director: "conditional tabs", "the audio check freedom", "can't a lot of this be system automated", "yes round table")

| Area | Change |
|---|---|
| Signup | Tiles instead of stacked radio boxes; "Live" or "Recorded" first, then only the 2–3 formats that fit; set length as one row of tiles (2,040 → 1,729 px on a phone) |
| Audio check | Artists start their own two-hour connection test from the green room when their input is free (three a day); the soundcheck passes by itself after 60 s of steady picture and sound peaking between −40 and −1 dB; staff can still set or undo it |
| Cues | Sent by the running order: Please connect, Standby (10 min), 60 s, You're on air (when the engine has them on air), 5 min left, Wrap, Complete; forward only; a person's cue stands two minutes; per show on Show night, on by default |
| Inputs | Confirming a live artist gives them an input by itself, never one another artist needs at the same time |
| Tabs | Signup detail: Overview, Files, Live, Activity, only when they apply; artist pages for a show: only the tabs that apply |
| Phones (390 px) | Tracker 3,740 → 1,611; Event Studio 6,288 → 984; Today 2,012 → 1,606; Show night 1,851 → 1,661; green room 1,743 → 1,364; signup detail 1,660 → 1,324; Files 1,375 → 1,236; artist home 1,017 → 995 |

Database: `db/025_auto_cues.sql` (event.auto_cues, event_registration.cue_by), with its rollback; `migrate.sh` lists it.

### Round 2: review and audit

The round-2 independent review (a new reviewer; screenshots and code only) scored the **artist portal 73.5** and
**staff pages 59**. Its findings, all fixed in 425c08b and after:

| Finding | Fix |
|---|---|
| Show night went stale: automatic cues, On now / Next and cue buttons only changed on reload | Its live part (clock strip, cue switch, both rundowns) refetches from the server every 5 s, not while someone is using it; "Updated N s ago", with a warning after 20 s without an update |
| Staff pages still asked people to do what the system now does | Signup detail waits for the artist's own test, with "Remind them" (emails the artist once a day at most, logged; a repeat or a failed send says so); test and soundcheck overrides are quiet links; the Tracker milestone says artists test themselves; Today lists missing soundchecks only from two days out |
| The Files page's chooser could not be reached by keyboard (WCAG 2.1.1) | A real button opens the chooser; why it is not ready yet is shown as text, not a tooltip |
| VJs were asked for a "soundcheck" | "Picture check" for VJs everywhere |
| Small wording and layout faults | Show night's override links no longer leave a dangling "·"; the green room says the settings are "above"; /join's big date says Pacific; Signups' queue strip wraps on a phone so every queue shows; Emergency names sources in words; Partners explains approvals without contradicting Today |
| The audit report's table was older than its screenshots | One whole run published (report, data and screenshots together) |

Full audit after the fixes (66 captures, one run): axe 0 · text under 12 px 3 (Event Studio's miniature on-air
preview) · targets under 24 px 0 · focus not shown 0 · console errors 0 · no sideways scroll or 200% reflow failure ·
worst layout shift 0.023 (Master Control on a phone; Event Studio 0.011, was 0.358). Portal tests: 122 pass.

### Round 2: the Director's approval before release

1. **Automatic cues on by default** for every show (switchable per show on Show night).
2. **Artists opening their own connection tests** (three a day, only on a free input), and **soundchecks passing by
   themselves** at 60 s of steady signal, peaks −40 to −1 dB: the thresholds are an engineering proposal.
3. **Inputs given automatically** on confirmation (staff can change them).
4. **The signup's new look** (tiles, live or recorded first).
5. **The database change** (`025_auto_cues.sql`) runs with the portal deployment.
6. **The "Remind them" email** to an artist who has not run their test ("Run your CLUB66 connection test"); staff send it,
   at most once a day per artist.

## Round 3: what the re-score after round 2 found

A new reviewer read the code behind the screens as well as the screenshots, and scored lower (**artist 70.5, staff
57.5**). It found real faults, some of them on the night itself. Fixed in 1a8c462, b398e75 and 8d4599d:

| Found | Fixed |
|---|---|
| Automatic cues sent "5 min" and "Wrap" two minutes after a manual Extend, against the old end time | Extend pauses automatic cues for that artist until a person sends another; the row says so |
| Artists who were not connected were cued "Standby" and "60 seconds to air" | Nothing past Connect until we receive them; near their set Show night says "Not connected" in amber; nobody on air is told their set is complete; nobody who never connected is thanked |
| Show night said "Engine reporting" while the output was the safe slate | An output line from the engine, in the Emergency page's words, naming whose input is on air |
| Show night replaced its whole live part every 5 s: a press could be lost, a screen reader reset | Only blocks whose server copy changed are replaced, never the row under the pointer or keyboard focus; cue buttons send in place, are confirmed on their row and read aloud, and keep focus; who is next is read aloud when it changes |
| Green room: ticking "publish" without "keep" was saved as "don't keep", silently | One choice of three tiles: Don't keep, Keep private, Keep and publish |
| Two rules for changing that answer ("any time" and "until the show") | Any time: a set not yet out is held back at upload; a published one is flagged in Publishing to take down and staff are emailed |
| The level meter said "too hot" from −3 dB; the soundcheck passed to −1 dB | One pair of limits (−40 to −1 dB) for both, stated under the meter |
| Publishing's "Approved recordings" listed a rejected file of a waitlisted artist | "Ready to publish" and "Not ready yet" (with what is missing); rejected files and unconfirmed artists not listed; the live-set picker starts empty and cannot pick a set without permission |
| Two milestones late by design (line-up at T−14, files at T−7; signups close at T−9, files due at T−4) | They follow the show's own deadlines and keep a date set by hand (`db/026`) |
| Loops shown as "Recorded set" on Show night; a 125-min slot for a 90-min request unflagged | Named as loops; a slot 10+ min off the request is flagged |
| Event Studio's preview cut long names ("KLANGFORSCHUN"); folded on a phone it would shrink them to nothing | Fits the name's own box, again whenever the preview is shown or resized |
| Upload: the red dot stayed after a good replacement; errors and progress not announced; replacing an approved file sent it back for review without warning | All three fixed |
| One page with four names; "Fri, Dec 25" above "Thursday 24 December" | "Files" everywhere; own time day first |
| Today counted a VJ's picture check as a soundcheck; "Show / Show" | Fixed |

New evidence: `tools/design_audit_interact.cjs` (run by the audit with `AUDIT_INTERACT=1`) drives Show night in a real
browser: no reload, unchanged rows kept, a keyboard press confirmed on its row and read aloud with focus kept, undo,
the cue switch, no console errors. Its first run caught a fault before it shipped: cue buttons posted to the wrong
address, because the button's name, "action", hid the form's own. The audit also no longer leaves its throwaway
database behind (85 were, 3.5 GB).

### Still open from that review (structural, not started)

1. Today has four views of readiness (needs attention, the timeline, planning checks, transmission readiness): keep
   the timeline with its automatic checks and fold the rest in.
2. Event Studio has no menu entry (it lights "Signups") and seven separate saves.
3. Two running-order editors with different models (Signups and Programme).
4. The Tracker on a desktop is a grid of open controls; the phone's read-only rows should be used there too.
5. No captures yet of Show night with cues open, connected or on air, the green room connected or cued, form errors,
   upload progress, or populated Visuals, Partners and deliveries; Team, Publishing, Partners and Audience have no
   phone captures.
6. Polish listed by the review: date formats on staff pages, one disclosure marker and one tab style, developer-note
   intros on Team, Visuals, Partners, Crew and Archive, two token layers in `base.html`, the expired-link page.
7. Publishing still asks for an archive set by its storage path rather than a list of cut sets.

### Round 3: the Director's approval before release

1. **The database change** `026_milestone_dates.sql` (with the portal deployment).
2. **Automatic cues hold at Connect** for an artist who is not connected, and **pause after Extend**.

### Round 3: legal review

1. **The green room's promise**: "you can change it any time: if your set is already published and you change your
   mind, we take it down." Staff are emailed and Publishing marks the set; removal itself is by hand.

## Round 4: what the round-3 review found

A new reviewer scored **artist 74.5, staff 64** (the highest staff score so far) and found these, all fixed in
773311b:

| Found | Fixed |
|---|---|
| Opening a sign-in link used it up, so mail scanners made the artist's first click say "Link expired"; an expired staff link led to the artists' sign-in | The link shows Continue and is used only when it is pressed; an expired staff link leads to staff sign-in |
| An expired confirmation link said "sign up again" | It offers a new link in place (at most one an hour) |
| A confirmed artist could change format and set length until showtime, unreviewed | The confirmed set stands; the change is a request, emailed to staff and logged |
| A withdrawn or declined artist's slot stayed on the running order as a normal row | Flagged on Show night, on Programme and under Today's Needs attention |
| Round 3's milestone dates could fall on show day, after go / no-go (a regression) | Never after go / no-go |
| Show night's countdown could say "in 2 h 60 min" | Rounded once |
| Green room cues were silent | Read aloud and shown in the tab title (no sound: it could reach the stream through OBS) |
| The green room's opening time led with Pacific | Own time first |
| Owner, status and due fields reloaded the page on change; show pickers changed page on selection (WCAG 3.2.2) | Fields save in place with a note beside them, keeping focus; pickers have a button |
| Today said "Engine reporting" in green while the output was the safe slate | Today names the output |
| Publishing's labels were not tied to their fields | Tied |

### Round 4: the Director's approval before release

1. **Sign-in by Continue button**: one more press for everyone signing in by email link.
2. **A confirmed artist's change of format or length becomes a request** to staff instead of a change.

### Still open after round 4

Today's four readiness views; Event Studio's menu entry and seven saves; the two running-order editors; the
Tracker's desktop grid; captures of live states (cues open, connected, on air, form errors, upload progress) and phone
captures of Team, Publishing, Partners and Audience; Publishing's archive path; the polish list in round 3; the
off-white ink token (the Director's call).

## Round 5 (Director, 21 Dec: "yes continue"; "there should be a google sign in option too")

| Area | Change |
|---|---|
| Today | The milestone timeline is the one readiness view: each milestone says what its automatic check found or what is missing; continuity, standby and the programme are one "Before go / no-go" line. The "planning checks" summary and the "Transmission readiness" fold are gone. |
| Running order | One editor (drag, Up/Down, start, gap, intermission, preview) on Programme's music lane; Signups shows the order and a link. The visual lane keeps its slot-by-slot form. |
| Event Studio | Its own menu entry (opens the next show's studio). One save bar for details, graphics and signup: it names what is unsaved, saves each in turn (Ctrl/Cmd+S too), and keeps the input if one fails. Actions stay in place. Archive lights Publishing, not Signups. |
| Tracker | Rows read as text on every screen (owner, date, status with "late" once); Edit opens the controls; saves happen in place. |
| Sign in with Google | For artists (the signups made with that verified address) and staff (only addresses on the staff list). OpenID Connect with PKCE, state and nonce; PyJWT verifies Google's signature, issuer, audience and expiry. Off until configured. |
| Audit | Live states captured for real: a test signal streams into the audit's engine over SRT with Kerri's own code; her soundcheck passes by itself; Master Control's command takes her to air; Show night, the green room and Today are captured with her on air. After the captures: a signup sent empty and an upload in progress on a slow connection. Phone captures of Team, Publishing, Partners and Audience. |

### Round 5: the Director's approval before release

1. **Create the Google sign-in client** in the station's Google Cloud project: an OAuth client ("Web application")
   with the redirect URI `https://sync.club66.tv/auth/google/callback`, and its consent screen (app name CLUB66,
   scopes `openid` and `email`, the club66.tv domain). Store its ID and secret in Secret Manager as
   `google-signin-client-id` and `google-signin-client-secret`; the portal turns the button on when both are there.
2. **Install two Ubuntu packages** on the portal server with the deployment: `python3-jwt`, `python3-cryptography`.
3. **The interface changes above** (one readiness view, one running-order editor, Event Studio's save bar and menu
   entry, Tracker rows as text).

### Round 5: legal review

1. **Privacy 04, sign in with Google** (club66.tv patch 0005): "If you choose to sign in with Google, Google tells us
   your email address and that it is verified; we keep nothing else from your Google account."

### Round 5: what the live captures found, fixed before the review

The first run with an artist really connected and on air found faults the resting captures could not show:
Signups' new running-order line pushed the page sideways on a phone with a long name, and its link was under 24 px;
Partners' table pushed the page sideways on a phone (its first phone capture); the live green room drew its cue box
and level meter after the first paint (layout shift 0.077), and its "test open" note broke a sentence around the
artist's own time. All fixed. Master Control on a phone shifts 0.095 when a live input is on air (under the 0.1
limit): it is the engine's console, outside this review, and an engine change needs Sophia's review, so it is open.

## Round 5 review and what it found

A new reviewer, with an artist really on air in the captures, scored **artist 73.5, staff 65.5** (the highest staff
score so far; no regressions; every measurement clean). Fixed in 610aa9d:

| Found | Fixed |
|---|---|
| A set could be released days before the show; the artist agreed to "after the show" | Not before the artist's slot has ended, unless scheduled for after it; early drafts are scheduled for just after the slot; Publishing says when each set becomes publishable |
| Google sign-in left a waiting signup unconfirmed, ended on a dead end for a new address, and the signup form had no Google option | Google confirms waiting signups with the same steps as the email link; a new address is signed in and sent to the sessions, or back to the signup form, where its address is filled in and needs no link; "Continue with Google" on the signup form |
| The green room showed being on air only in row 6, unless a cue was sent; the artist's home said "connect when it opens" while on air | A full-width ON AIR banner whenever on air, in the tab title and read aloud; "Get set up" folds once connected; the home page follows the engine (on air, connected, window open) |
| Show night called an artist on air "Next" | Red edge and "On air" (with "not their slot" when so) |
| A single-key "/" shortcut that could not be turned off (WCAG 2.1.4, level A); no main landmark or skip link | "/" removed (Ctrl/Cmd+K stays); j/k only while focus is in the signup list; `<main>` and "Skip to content" on every page |
| Signups had no filled main action | Confirm is filled |

### Still open after round 5 (design decisions, not started)

1. One shared "On air now" element on Today, Programme and Emergency (Show night has it), and Programme's engine line
   naming who is on air off schedule.
2. The visual lane's running order still uses the slot-by-slot form; the music lane has the drag editor.
3. One show switcher across staff pages (four patterns today); one disclosure marker (▶ and + both used).
4. Show night's cue buttons: the cue the running order calls for next filled, past cues dimmed.
5. Decline or Waitlist on a confirmed artist removes their slot without a confirmation or an email; Undo does not
   restore the slot.
6. Polish listed in the round-5 review (artist upload cancel, Today's wording, engineering text, base.html tokens).
7. Master Control on a phone: layout shift 0.097 with a live input on air (engine; needs Sophia's review).

### Round 5 fixes: the Director's approval before release

1. **Publishing waits for the set to air** (a release before then must be scheduled for after it).
2. **Google sign-in starts a session for any proven address** and confirms that address's waiting signups.

## Round 6 review and what it found

A new reviewer scored **artist 71.5, staff 67** (staff the highest so far). The artist score fell because two of
round 5's Google changes were incomplete; both are fixed in cda8205:

| Found | Fixed |
|---|---|
| A signup made after signing in with Google was only marked registered: no artist record, no receipt, staff not told, and the page said "Your details are saved" (returning signed-in artists too) | The same confirmation as the email link; "You're signed up" |
| A VJ using Google on a musician's nomination link lost the nomination | The return keeps the nomination; only that form is accepted |
| The signup form promised a link after Google | It says the address is already confirmed |
| Today said "on air" in green with no name, while Show night said "not their slot" | Today names who and their input, flagged outside the running order |
| Show night's tally was one small line; an artist on air was still "next" | A full-width tally bar; on air is not "next" |
| Two bare "Your time" lines in the VJ green room | Each own-time line says what it is |

Still open (design decisions): one "On air now" element on Programme and Emergency and the signup detail's next step
while on air; Publishing's archived sets from a list of cut sets instead of a typed path; one running-order editor for
both lanes; Show night's cue row as one segmented control with the next cue filled; recorded rows' state on Show night;
one show switcher; one disclosure style; Withdraw while on air; the polish list in the review.

## Round 7 review and what it found

A new reviewer scored **artist 74.5, staff 65** (scores now move about two points either way between reviewers; every
measurement held). Fixed in 5fc897e:

| Found | Fixed |
|---|---|
| Replacing a recording silently withdrew the artist's archive and publish permission (the boxes came up empty) | They carry over from the current file and say so; the rights declaration about the new file is still asked |
| Decline or Waitlist on a confirmed artist pulled their slot in one press, even on air | One confirmation naming the slot; refused while the artist is on air |
| A decision dropped staff out of their queue | Back to the same queue on its next signup, or "This queue is clear" |
| Artists could not cancel an upload of up to 4 GB | They can |
| Withdraw beside "You're on air now"; the badge said Confirmed | During the set: how to stop instead of Withdraw; the badge says On air |
| Show night: Undo soundcheck on an artist on air; state ran into the details on a phone | Not offered on air; state on its own line |
| Team let a Director be ticked who then could not approve partner campaigns | Team says those need a director named in the server's settings |

### Round 7: the Director's approval before release

1. **Decline, Waitlist and Back to review on a confirmed artist need one confirmation**, and are refused while the
   artist is on air.

## Round 8 (Director, 21 Dec: "approved continue"): the five design decisions

| Decision | Done |
|---|---|
| One "On air now" element | `on_air_now()` and `_on_air.html`: the same words (who, input, inside or outside the running order, picture and sound) on Show night, Today and Programme; Emergency's live update names the artists; the signup detail says "On air now" |
| Show night's cue row | Three joined groups (before air, on air, ending); the sent cue filled, the cue the running order calls for outlined and named, earlier cues dimmed |
| One show switcher, one disclosure marker | `_show_picker.html` on Signups, Tracker, Show night, Programme and Archive, remembered across them for the browser session (a link naming a show wins); + / – everywhere |
| One running-order editor | The visual lane uses the same drag editor (lengths and gaps kept, same checks, preview then apply) |
| Archived live sets from a list | With `SYNC_ARCHIVE_BUCKET` and list access, Publishing lists the cut set files matched to their artists; the typed path only under "Other file" |

### Round 8: the Director's approval before release

1. **The portal may list the archive bucket's `sets/`** (read-only list access for the portal server's account on the
   archive bucket, and `SYNC_ARCHIVE_BUCKET` in its settings). Without it Publishing keeps the typed path.
2. **The show chosen on one staff page is remembered** on the others for the browser session (a cookie, `c66_show`).

## Round 8 review and what it found

A new reviewer scored **artist 79.5, staff 70.5**, the highest on both. It found one regression from round 8 that
matters on air, fixed in 8bac118 with the rest:

| Found | Fixed |
|---|---|
| On air now looked artists up by input alone; inputs are reused between shows, so from the second show it would name last month's artist too (round-8 regression) | Named from the stream code the engine reports as connected on that input (as the green room checks); without one, the one signup whose window is open; otherwise no name. Tested with two signups on one input |
| Show night: "next: You're on air" beside "outside the running order" | "The running order calls for no cue" |
| Tracker on a phone printed each role twice (round-5 regression) | Fixed |
| On air not shown on most staff pages; on Today it sat below routine counts | A light in the staff bar on every staff page; On air now first on Today |
| No "you are here" for the pages under More on a desktop | "More · Publishing" |
| Two different cue controls | One (`_cue_row.html`) on Show night and the signup's Live tab |
| Recorded sets showed no readiness on Show night | File approved · v1, being checked, needs a new version, or no file yet |
| Publishing's fallback called the only way "Other file" and promised a list that was not there | The path form plainly, worded for what it is; tables stack on a phone |

Still open: Signups on a phone has a lot of controls before the first signup; Event Studio's long page and half-width
signup section; page names that differ between menu and heading; the polish list in the review.

## Round 9 review and what it found

A new reviewer scored **artist 79.5, staff 68.5**. The staff score fell because round 8's on-air light, placed in the
staff menu, hid menu items at 1280-1440 px, cut its own words and lost its bottom border in its normal state. Fixed in
1dc27a0 and 721cdaf:

| Found | Fixed |
|---|---|
| On-air light in the menu hid Tracker, Visuals and others; cut its words; lost a border when in-slot (round-8 regression) | In the header beside Staff / Sign out; its own border rule; the name ellipsed; new browser checks for menu visibility at 1280 and the light's borders |
| Two next-show actions with different date rules and copies | One (`make_next_show`): second-to-last Friday, 7 PM Pacific; details, graphics and programme layout copied; Event Studio's "Make the next show" uses it |
| Today called "Visuals cleared" late with nothing to do | Visuals and partners milestones check themselves |
| An unanswered recording question worded three ways | "Not answered, so not kept" everywhere |
| The artist's tab bar vanished on Your page; recorded artists never had it | Shown whenever more than one page applies, on Your page too |
| Green room: banner flush with the line above; ON AIR twice | Space above; the On air status row hides while the banner shows |
| Signups' show picker top-right, elsewhere under the title | Under the title everywhere |

### Round 9: the Director's approval before release

1. **One next-show action**: Event Studio's button now makes the show on Programme's date rule (the second-to-last
   Friday), not 35 days later.

## Round 10 review and what it found

A new reviewer scored **artist 79.5, staff 70**. Round 9's move of the on-air light into the header caused a
regression on phones: "ON AIR: KERRI C…" cropped, and "Sign out" broke onto two lines. Fixed in 81b18b2, with the rest:

| Found | Fixed |
|---|---|
| Phone header: the on-air light cropped the artist's name and pushed "Sign out" onto two lines (round-9 regression) | On a phone the light is a dot and "On air" (the name stays for screen readers); "Sign out" stays on one line. Two new browser checks measure the rendered line boxes, not the text |
| On air turned amber in the header when the artist was outside their slot, but stayed red on the rows; amber already means late or to review | On air is red everywhere; "Outside the running order" / "Not their slot" is a separate amber tag |
| "Staff" in the header marked current beside "Today"; Archive lit Publishing in the menu | Staff is not marked for staff pages; Archive is its own menu entry (programming, Director) |
| Today's eyebrow listed the viewer's roles, not the page | "Staff · today" |
| Crew links read differently from the pages they open | "Visuals" and "Audience" |
| Tracker: two controls called "Open"; the status filter and every Edit unnamed for screen readers | The show picker's button reads "Switch"; the filter is the "Status" group; each Edit names its task |
| An artist on air ahead of their slot was told "you're next" | Their page and the green room say they are on air ahead of their slot, and to stop streaming in OBS if they did not expect it |
| "After the show" on the artist's page did not say what was missing or where to go | "recording: not kept · choose", linked to that section of the green room, which opens on arrival |

Portal tests: 142 pass. Full audit after the fixes, published whole: 70 captures; axe 0; targets 0; focus not shown 0;
console errors 0; no sideways scroll; worst layout shift on portal pages 0.010; browser checks 28 of 28.

### Round 10: the Director's approval before release

1. **Archive in the staff menu** for programming and the Director (the page existed; it was reached through Publishing).
2. **The artist's off-slot message** ("If you didn't expect this, stop streaming in OBS and tell us").

### Still open after round 10

- Staff phones: live content starts low on Show night and Today.
- Event Studio is one long form (about 4,100 px on a desktop) with one save bar.
- The show picker switches on its button, not on change. This is deliberate (WCAG 3.2.2).
- Master Control on a phone shifts layout (0.097). This is the engine console, so it needs Sophia's review.
- The reviewer's polish list (spacing and wording, none on air).

## Round 11: Event Studio in tabs, live content first on staff phones (planned, not built)

Plan: `round-11-plan.md`. The Director approved it on 21 Dec on condition the team agrees ("yeah as long as the team is
onboard is you ok it and file proper docs? amendments etc?"). It is filed as amendment CLUB66-ENG-AMD-2026-01
(`docs/amendments/`), which amends three earlier decisions from rounds 1, 2 and 5 and records decisions D-017 and
D-018. Engineering approved. **Building waits for the independent review (Sophia Weiss) and records (Marcus Adler)
sign-offs** in the amendment's table. No engine, database, public or legal change.

### Round 11: independent review of the amendment (Sophia Weiss, 20 Dec PT)

Conditional approval, conditions met in amendment V1.1: the seven sections map onto the six tabs with nothing dropped;
checks 8–10 added. Fixed from it: unsaved changes guarded on every Studio tab (Artwork and Continuity had no guard) and
the state buttons stopped while anything is unsaved; NEXT counts down on its own row; the Visuals "next" line stays on
a phone; finished sets fold two minutes after they end. Her sign-off is recorded as approved on her terms; records
(Marcus Adler) pending.

## Round 11 review and what it found

A new reviewer scored **artist 74.5, staff 65.5**, both down (79.5 and 70 in round 10). Scores move between reviewers,
but this one found real faults, most of them older than this round and missed by earlier reviewers, and three that this
round made. Every finding was checked in the code before it was fixed (26247db):

| Found | Fixed |
|---|---|
| Signup settings saved the valid fields and said "Not saved" | All or nothing: with an error, nothing is saved, and the page says why |
| History: "edited" for every save; three fields recorded; signup changes and graphics approvals missing | Each save records what changed, from and to; no line when nothing changed; signup settings and graphics revisions saved and approved are in the event's history |
| Green room: ON AIR broke onto two lines beside its note | Kept on one line |
| Show night's clock and countdowns ran on the device's clock | The server's clock, corrected from every refresh |
| The Graphics preview started from a different default than its form; long names cut at 390 | Starts as the form; says what the engine draws until a package is approved; shrinks names as far as the engine does |
| On a phone during the show the clock was hidden from screen readers (this round) | Read out |
| On a phone the live row's facts ran into "Live · Input A" (this round) | Their own line |
| Continuity kept its old type inside the Studio (this round) | The other tabs' section headings; sentence case; no engine ids in labels |
| Polish | Signups marks on air in red words; Team's checkboxes level with their labels; one Emergency link on Show night; one wording for an unanswered recording question; no "tell us" without a way to; no "(tomorrow)" for 24–48 h away |

The audit now captures the Graphics tab with a package (revisions and Approve) and labels the green room as it is.
Doing so showed one more fault, fixed (5c21234): a revision read "approved by" with no name (the query never selected it).
Full audit after the fixes, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no
sideways scroll; worst layout shift on portal pages 0.018; browser checks 41 of 41 and 3 of 3. Portal tests: 148 pass.

### Round 11: the Director's decision

1. **Edits to a published event go public without re-approval.** Only a change of time or public link sends it back to
   draft; a new title or description is public at once (the form says so). The brief asks to "separate draft from
   approved/published". Recommendation: hold edits to a published event's public fields as a pending version that goes
   public when approved, with the published version staying live meanwhile. It needs a database change (the pending
   fields), so it is not built.
2. **The artist's off-slot message** (round 10, approval 2) now ends "stop streaming in OBS: the show team sees it too"
   instead of "and tell us", which had no way to tell anyone.

Still open: confirmation pages (check email, signed up) have no captures and no resend or change-email action; Show
night is not captured during an in-slot set; the Tracker's Edit link and show picker default; the Artwork tab's button
widths; the poster's 24-hour time (modelled on the TWO YEARS poster).

### Round 11 re-score after the fixes (new reviewer)

**Artist 76, staff 66** (74.5 and 65.5 before the fixes; 79.5 and 70 in round 10). Findings, each checked in the code
by engineering after the review, all confirmed; not fixed yet:

1. Show night's countdown rounds days ("in 5 days") where Today counts calendar days ("in 4 days"); `days_between`
   already fixed this once. The NEXT row's new countdown repeats it.
2. Edits to a published event go public without approval (the Director's decision above).
3. Tracker on a phone drops "Late"; a status change in place clears "Late" until reload.
4. Files: "Received" (not reviewed yet) has the same green dot as "Approved for the show"; "New version needed" has
   the grey of withdrawn.
5. Show night shows planned times only; "On now" follows the schedule even when nothing started (actual start and end
   are recorded).
6. Contrast: finished rows at 55 % opacity and sent cue buttons at 45 % fall below 4.5:1; the signup detail's script tabs
   lack tabpanel, aria-controls and aria-labelledby.
7. An interrupted upload resumes only if the artist picks the same file again; nothing says so on return.
8. Live artists and VJs are given no date for their connection test (staff track one).

Recent work worse than the pattern: on a phone during the show the music NEXT row starts at 826 px while the Visuals
"next" line is on the first screen; Event Studio's red "Take off club66.tv" sits about 8 px under "Make the next show"
on a phone; the Graphics preview's sample name is cut short beside "Long names shrink to fit". Polish: engine names in
the On air element ("picture: Visuals: player"), "Cues from 6 PM" without a day, Continuity's top gap and wording,
upload errors in raw form, no resend on an expired confirmation, red used for ordinary destructive buttons, Signups'
link strip clipped on a phone, the poster's 24-hour time.

### Round 11: fixes to the re-score's findings (Director: "fix")

All confirmed findings fixed: Show night counts days as Today does (Pacific calendar days); edits to a published event
are held until "Publish changes" (D-020, db/027 with its rollback); Tracker keeps "Late" on a phone and after an
in-place change while still not done; Files marks a received file "Received: being checked" in amber and "New version
needed" with its own mark; Show night says "Due now" until the engine confirms a set started, then "On now" with the
actual start (and end); finished rows and earlier cues quieter without dropping below 4.5:1; the signup detail's tabs
carry the full tab pattern; an interrupted upload is said on return; live artists and VJs are told the date to test by.
From this round's own work: both lanes' "next" on a phone during the show; Take off club66.tv on its own line on a phone;
the Graphics preview uses the show's longest real name. Polish: "Visual loops" for the visuals bus; "Cues from" with a
day; Continuity's gap and wording; the Resources intro; the green room's "ahead of" or "after" your slot, sentence
case, one disclosure style; upload errors in words.

Full audit after these fixes, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no
sideways scroll; worst layout shift on portal pages 0.018; browser checks 41 of 41 and 3 of 3. Portal tests: 149 pass.
On a phone during the show both lanes' "next" lines now show, so the live artist's cue buttons end at 793 px (838 px
with an 80-character title, inside the 844 px screen).

#### Round 11 fixes: the Director's approval before release

1. **Edits to a published event, its flyer included, are held until published** (D-020, D-021) and the database
   change `027_event_pending.sql`, with its rollback, runs with the deployment.
2. **A soundcheck passed by hand records who passed it** (round-16 review): the database change
   `028_soundcheck_by.sql` (one nullable column), with its rollback, runs with the deployment.

### Round 11 third review (new reviewer): artist 75.5, staff 64

It tested what no check covered (an expired session, stale data, a dead input on air, form submits other than the header
buttons). Each finding was checked in the code and confirmed; fixed:

| Found | Fixed |
|---|---|
| Show night signed out still said "Updated just now"; a cue to the login page showed "Saved" | Detected: "Signed out: this page has stopped updating"; a cue says "Not sent: you were signed out"; a sent cue says "Sent" |
| On air drawn once on every staff page but Show night and Emergency | The header light and the On air element refresh every 15 s from one server-rendered piece (`/staff/on-air`) |
| A dead input on air read "On air" | "On air · no picture or sound" on Show night; "No picture or sound from …" in the On air element |
| Staleness grey, 13 px, far down, not announced; the green room swallowed failures | A notice at the top of Show night and the green room, announced once, when not updated for 20 s or signed out |
| Any form submit in Event Studio dropped other forms' unsaved edits | A submit with another form unsaved stops and says what to save first |
| The Details hint said a time change goes back to draft on a published event | Says the change is held until "Publish changes" |
| History: a bare "edited" on taking back a held edit; continuity changes missing | Changes against what the editor saw; "back to the published version, nothing held"; continuity plan changes in the event's history |
| /join/2026-12-18 for a 25 Dec show (the key is the date the show was made for) | /join takes the public link too, and staff pages show that |
| Strips clipped at 390 with no cue | Every sideways strip fades where more is hidden |
| Today's graphics item opened Details | Opens Graphics |
| Polish | The named monospace font is loaded; the preview keeps names legible on a phone (7 px floor, full name on hover); the poster preview caches; leaving mid-upload asks; the artist's checklist rows show they open; the on-air name guessed from an open window is labelled |

Not changed: the show key itself (stable links and the archive command use it).
Full audit after these fixes, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0;
no sideways scroll; worst layout shift on portal pages 0.018; browser checks 43 of 43 and 3 of 3. Portal tests: 150 pass.

### Round 11 fourth review (new reviewer): artist 81, staff 73.5, the highest yet

Four findings, each confirmed in the code, all fixed; and three things this round made worse:

| Found | Fixed |
|---|---|
| Show night: an artist on air with no picture or sound lost the row's on-air marking ("air warn" did not match "air"; this round's own fault) and the warning was not amber | Kept on air, with "On air · no picture or sound" in amber |
| Event Studio: a touched field kept the state buttons blocked after it was put back; "undo" had no way to happen | A form back as it was is not unsaved; the save bar has "Undo changes" |
| A published event's flyer changes went public at once | Held until "Publish changes", like the details (D-021) |
| The files deadline had no time zone, and neither deadline was shown in the artist's own time | "end of day Pacific" and the moment in the artist's own time, on the signup list, signup page, Files and the artist's page |
| (this round) the checklist arrow wrapped onto its own line on phones | Stays on the row |
| (this round) Event Studio's header took three rows on a phone | "Make the next show" moved to the Details tab (it is not a publishing control); Take off sits on the state row |
| (this round) the On air element's links wrapped one alone | Kept together at the end |
| Polish | Cancel upload asks first; "under 1 ms" for the link; Continuity says "No plan saved yet" and what "Cleared destinations" means; page titles end "CLUB66 staff"; Programme names "Make the next show" |

Kept: red on destructive buttons (Decline, Take off, Remove flyer), as the convention for destruction; noted by the
review against the brief's "red for on-air and emergency". The tests' per-test reset now clears the flyer and held
edits (a gap that let one test's flyer leak into the next).
Full audit after these fixes, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0;
no sideways scroll; worst layout shift on portal pages 0.018; browser checks 44 of 44 and 3 of 3. Portal tests: 150 pass.

## Round 12: open items from the round-11 reviews

Signups' secondary links under More (they were off-screen on a phone) and the owner filter whole; availability shown
once; Programme's timeline blocks give times and full names on hover; Show night names wrap whole and quiet links are
28 px on a desktop; Tracker's Edit under the task title; Publishing's "Sets to publish"; no set length for visual loops;
"Check your email" says what to do if no link comes or the address was wrong; spacing and wraps (VJ green room, Today's
"(review)"); the poster's buttons one size. Kept: the Emergency page's fixed feedback area between buttons and note.
Full audit, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways scroll;
worst layout shift on portal pages 0.012; browser checks 44 of 44 and 3 of 3. Portal tests: 150 pass.

### Round 12 review (new reviewer): artist 79, staff 72

Within the spread between reviewers (the fourth round-11 review gave 81 and 73.5). Five findings, each checked in the
code and confirmed; fixed: Show night now reads aloud a change to what is going out (Stopped, safe slate, a silent
input), not only who is next; the artist's On air chip refreshes while the page is open, and the withdraw note fits any
time on air; the Graphics preview says when a phone is too narrow to draw the whole name instead of contradicting its
caption; Continuity names each staged file by its set in the running order (the engine's id on hover), asks before
removing a standby, puts its notes in the save bar and speaks plainly; Programme no longer says "Engine: nothing
scheduled now" under an On air banner. Polish: an invited VJ is not asked a set length; the upload bar is a progress
bar for screen readers; the On air tag carries a symbol; staff page titles end "CLUB66 staff"; space between Today's
banner and the show line. Not done (structural): the page name as the h1 on the three show pages, a shorter Signups
header, the show picker in Event Studio, inline status in Tracker, choosing an archived set from a list.

### After the round-12 review: structural items, two faults from the full runs

The page name is the heading on Signups, Programme and Event Studio, with the show on one line under it and the shared
picker folded to "Change show"; Event Studio has the same switcher (`/staff/events?event=…`). Signups on a phone: in
the All, Confirmed and Live sets queues the running-order summary is left to wider screens, since the list gives the
same times in order and Programme is linked above (the queues without confirmed times keep it). Publishing: a cut set
was matched to an artist by name alone, newest booking first, so an artist booked again would have been offered last
month's set under the coming show; a set is now matched only to a show that has happened, the artist's first show that
ended after the recording began (from the cut tool's file name), and each row gives the show's date. The audit has a
local archive with November's cut sets, so the list is captured; the round-12 review only saw the typed path.

Found by the full runs and fixed: the Graphics preview moved the page by 0.033 on a phone as the name shrank to fit
after the first paint and the "cut short" note appeared in the paragraph below (the note is now inside the frame, the
name's line keeps its height, the name is fitted as the frame is read and again when the web font arrives: 0); Event
Studio's Programme, Signups and Public page links were under 24 px once the date left their line (24 px, capitalised).
Not done: Tracker's inline status (kept: rows read as text until Edit, a decision already taken).

Full audit on 5f862fa, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 44 of 44 and 3 of 3. Portal tests: 155 pass.

### Round 13 review (new reviewer): artist 79, staff 70

Within the spread between reviewers. Six must-fix findings and three regressions, each checked in the code; all but one
confirmed and fixed (df67503, 99a6640):

| Finding | Now |
|---|---|
| Show night called a set "Done" and folded it away when its end time passed, though the engine never acknowledged it went out (a no-show read as done) | "Not seen on air" in amber, kept in view; only sets the engine saw go out fold as done |
| An invited VJ who signed up with another address was signed up unlinked, with no word | The form says the invitation went to another address and offers the open VJ signup; an invitation the musician has dropped is a plain VJ signup with its own set length |
| The artist's page changed only its On air chip, so it could read "Confirmed" beside "You're on air now" | When the answer changes, the whole show card is drawn again from the server and said once (browser check) |
| Tracker's open editor said "Done", a status there; on a phone rows were about twice their intended height | "Close"; the T-minus beside the title; the 60 px kept for the old Edit position gone |
| Fields at 15 px: iPhone Safari zooms into them | 16 px, and on phones and touch screens no page can set them smaller |
| On a phone or tablet the first signup was marked current with nothing open | Marked only where it is shown beside the list |

Polish: a search no longer recounts the queues ("0 to review" with one waiting); Emergency's output line has a symbol,
not read aloud; the green room says ahead of or after the slot by the server's clock; the chosen set length has the
same check mark as other tiles; Today's attention rows have an arrow; a command does not break inside a word; "Crew
resources"; eyebrows say "CLUB66 staff" where they repeated the heading; the recording question reads as a question.
The audit fixture now stores deadlines as the end of a Pacific day (the screenshots showed "end of day Pacific" beside
a mid-afternoon time). Not confirmed: "Decline has no confirm" (a confirmed artist's Decline asks first and is refused
while they are on air). Not changed: the date shown in words beside a date field (the field's own format depends on
the browser's locale); the On air artist not being "next" in their own slot (round-6 decision); names cut short in
Programme's phone timeline (full in the lane cards below); muted and killed states (the engine does not report them
per artist yet).

Full audit on 99a6640, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no
sideways scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 156 pass.
Follow-up (engine, needs review before any deploy): the engine knows which sources were killed but does not send it to
the portal, so the portal cannot yet say "killed" for an artist's input.

### Round 14 review (new reviewer): artist 74.5, staff 71

The artist score is the lowest since round 11 and the staff score within the spread; the reviewer weighed type and
time blocks harder (visual hierarchy 3.5) and found no fault in the artist journey that the earlier reviews had not.
Three must-fix findings and four regressions, each checked in the code; all confirmed and fixed (e9a10ce):

| Finding | Now |
|---|---|
| Signups opened on To review and its search stayed there: "house" found nothing though a confirmed artist plays house | A search looks through every signup of the show; a queue narrows it after; an empty queue says how many match in All |
| The Archive command printed a date-shaped id under another show date | It says whose id it is, and that the id keeps the date the show was first made for |
| The Graphics preview's text is 7-9 px | A line under it gives what the card reads at 13 px, following the form |
| (found while fixing the last) The Graphics form showed the chosen revision, not the newest; "Saving makes revision 3" was counted from it; a saved revision could be approved only after choosing it on Details | The form edits the newest revision; Approve on each unapproved revision in the list; saving makes the new revision the show's choice only where that changes nothing on air |
| Show night: a wrapped type line or tag sat 8 px in | Aligned with the name |
| Deadlines led with Pacific, and their local line repeated the row's label | Own time first, Pacific under it; "before 8:00 AM", not "7:59 AM" |
| The On air element's links made a second row at 1280 | One row on a desktop |

Polish: menus close on Escape or a press outside; cue groups named and every cue's pressed state said; the green room
says "You're off air"; an invited VJ sees the invited address masked (l•••@example.com), never in full; "New placement"
under Placements; "1 file to check"; the slot length beside "asked for"; no second Files or Green room link when the
tabs show them; the recording line. Not changed: show pickers keep their Switch button (changing page on a select's
change is against WCAG 3.2.2); red on destructive buttons (decided); the portal's styles inline in each page (moving
them to a cached file is a larger change, listed for later); "on air since" for off-slot (not built); Event Studio's
phone header height.

Full audit on e9a10ce, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.011; browser checks 45 of 45 and 3 of 3. Portal tests: 157 pass.

### Round 15 review (new reviewer): artist 79.5, staff 71.5

Six must-fix findings and three regressions, each checked in the code; all confirmed and fixed (5c8b3d2):

| Finding | Now |
|---|---|
| The header's On air light was drawn once on Show night and the Emergency page (left out of the 15 s refresh because they refresh their own banner): after Stop it could say ON AIR all evening | Refreshed on every staff page, every 5 s on those two; an answer that does not come marks it "not updating"; Stopped and the safe slate show in it too, in amber with a square |
| The Emergency page read a signed-out operator as "engine not reporting" and pointed to the terminal route | Says signed out, and to sign in again |
| Show night's "Music next" skipped a set whose artist was on air days early (a test) | Only a set about to start (within 30 min) is left out |
| An upload session that had run out was reused at every try | Started again for the same file, once; another refusal clears it; signed out keeps it for after sign-in |
| The Graphics revision row broke on a phone (this round's Approve) | Stacked under the revision number |
| Today put Stopped and the safe slate below the milestones, and with no show coming did not show them | First, as on air is |

Polish: Stopped and Unknown carry a symbol in the On air element; uploads show a percentage; an invited VJ cannot pick
"DJ or musician"; a past show's page no longer invites people to take part; "Recorded files due (Pacific, end of day)";
the green room and the artist's page say the same about the recording; the Audience import list says what can be added.
Not changed: the show pickers' Switch button (WCAG 3.2.2); "on air since" for off-slot; Today's milestone grid; the
staff header's "Staff" link; the meter's red zone drawn only when reached.

Full audit on 5c8b3d2, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 158 pass.

### Round 16 review (new reviewer): artist 75.5, staff 70.5

Five must-fix findings and three regressions, each checked in the code; all confirmed and fixed (10388ba, afaeb3e):

| Finding | Now |
|---|---|
| A soundcheck passed by hand read exactly as one the engine measured (Show night, Today's readiness, the artist's "You're set for the night") and recorded no one | Records who (db/028 `soundcheck_by`, nullable; the engine's own pass clears it) and logs it; staff see "passed by hand (name)", the artist "marked done by the show team" with a test from their own setup suggested |
| The Programme slot form nested Contribution inside Contributor's label: the artist picker had no name | One label per control |
| The signup detail's Files tab counted each file twice | Once |
| The VJ invitation's disabled "DJ or musician" tile looked selectable | Dimmed, "Not with this invitation" |
| The artist's next step said "by Thu 24 Dec" with no time or zone | Time and Pacific, the artist's own time under it |
| A timeline block carried two titles | One |

Polish: Show night's connection states carry a symbol (● on air, ◉ receiving, ◐ no picture or sound, ○ not
connected, ? unknown); "Music next" says when that artist is already on air (read aloud only on a phone during the
show); Tracker has "Take it" for a task nobody owns; an invited VJ sees no set length and no music-only link in the
form's summary. The full run then found two of this round's own faults, fixed in afaeb3e: Take it's accessible name did
not contain its visible words; the Music next note pushed the cue buttons past a phone's first screen with a long
title. Not changed: no confirmation on "Pass soundcheck by hand" (it is undone with one press, and now says what it
is); red on destructive buttons; the Archive id note (asked for by the round-14 review); the meter's red zone; the
page styles inline.

Full audit on afaeb3e, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 159 pass.

### Director's go-ahead, 22 Dec: club66.tv button, larger portal items

**club66.tv deployed.** Patch 0006 (the shop's "BUY ON BIG CARTEL" printed a bare ↗, which an iPhone draws as the blue
emoji) went to `main` as PR #43 (squash `4ac5ef8`) with the shop browser test updated to the new text; regression,
browser and Netlify preview checks passed; the live `script.js` carries the site's line arrow. Patches 0001–0005 stay
local pending legal sign-off.

**Portal, the items the reviews kept naming** (c9b7879, 6d236f7, 9820e89, d168295):
- The shared styles (37 KB) are a file, `portal.css`, linked by a version of its content and kept a year; the page
  script is `portal.js`, deferred; the few lines that must run before first paint stay in the page. Pages are under
  40 KB. Measured on a throttled phone with an empty cache and no compression, a first visit's LCP is about 860 ms
  (about 550 ms with everything inline); later pages use the cached file, and production gzips it. Font preloads were
  tried and removed: about 230 ms slower, for a shift seen once.
- The artist's own time is set in the text face with even figures, not as mono sentences.
- Programme keeps to the programme: the template copy folds under it, and the next show is made in one place, Event
  Studio (on Programme only while there is no show at all).

Full audit on d168295, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 161 pass.

### Round 17 review (new reviewer): artist 80.5, staff 73

The highest artist score of the series and the second-highest staff score. Three must-fix findings and three
regressions, each checked in the code; all confirmed and fixed (769d1c8):

| Finding | Now |
|---|---|
| Event Studio said an unapproved choice meant the station default; the engine airs the newest approved revision up to the chosen one (r1 here) | The Details hint and the Graphics tab say what the engine will draw, by its own rule |
| "Files to check" kept a failed file, waiting for its new version, for good while its rights were unreviewed; a file with both checks waiting counted twice on its row | One rule everywhere: its sound check waiting, or rights waiting on a file that has not failed |
| The files milestone fell due before the artists' file deadline when files were due the day before the show | Deadline milestones never before the deadline, never after the show |
| Form errors in the on-air red (error summary, fields, Programme, Delivery, join list, running-order preview) | Amber, as every other problem state; Resources' Emergency link as the menu's |
| The artist's test deadline as "Thu 24 Dec, 7 PM Pacific" with "By, your time" | "Thursday 24 December, 7 PM Pacific", "Connection test by, your time" |

Polish: Archive "Not answered: no" instead of NO; Today's "not tested yet, due two days before the show"; "Make the
next show" folded on Details (it read as the form's button); no word left alone in the On air element; "5 MIN LEFT" on
one line in the phone cue row. Not changed: the VJ invitation does not name the musician (the invitation link can be
forwarded; the line-up is private); waitlist and decline do not email (stated on the page); Tracker's and Archive's
show pickers keep Switch; "muted" and "killed" need the engine to report them (listed).

Full audit on 769d1c8, published whole: 80 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 162 pass.

### Director, 22 Dec: one final schedule email, not one per slot change

"Don't alert the artist on every slot change; maybe a final update x days before the show." Built (9c9d3f0):

| When | What the artist gets |
|---|---|
| Confirmed | One email with their time, saying it can change until the final date |
| A move or cancellation before the final date (Programme or Signups) | No email. Their page shows it at once and says when the time becomes final. On Signups, "Email the new time now" is offered, unticked, for a change they must hear about at once |
| The final date (`SYNC_FINAL_SCHEDULE_DAYS`, default 3 days before the show) | One "Final schedule" email: their time(s), and what is still to do (connection test not run, file not arrived). Once; retried if the send failed; not sent to an artist told their time since (a late booking), nor for a show taken off; logged in staff activity |
| A change after the final date | Emailed at once, worded as a change ("New time"), not a second "You're confirmed" |

On deploy: a show already inside its final window sends its final schedules within a minute of the portal starting.
That is an external send, part of the deploy the Director approves. (Correction, 22 Dec: an earlier version of this
note named "the next show, Saturday 26 December". There is no such show: that date is the design audit's test data,
which moves TWO YEARS to five days after each run. TWO YEARS aired Friday 18 December.)

Also: "Check your email" has "Email me a new link" (round-17 review), for a signup to that show still waiting for that
address, rate-limited, with the same answer whatever happened.

Full audit, published whole: 81 captures (a real expired confirmation link added); axe 0; targets 0; focus not shown 0;
console errors 0; no sideways scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3.
Portal tests: 163 pass.

### Round 18 review (new reviewer): artist 76, staff 73

Four must-fix findings, each checked in the code: all confirmed, all about the edges of the 22 Dec email rule or the
colour rule, and all fixed (b976386):

| Finding | Now |
|---|---|
| After the final date the same change behaved three ways: the running-order save left "email" unticked, Signups ticked it, the slot editor always emailed without saying so | One rule, written once and shown on every form that changes a time: before the final date nobody is emailed; after it a confirmed artist's change is emailed, ticked by default where staff may untick |
| A slot change could email an artist who was only signed up ("your set has moved"), implying a booking | Slot-change emails go to confirmed artists only |
| Signups said moving always emails, and that Move slot "emails the new time", while the box was unticked before the final date | The copy follows the rule |
| Signups alone kept red for refusals, rejected files and failed checks | Amber, with a mark (✕, !) so they differ without colour |

The artist's final-time line is shorter and hidden while they are on air. Polish: the test deadline sits under the
sentence with own time first; the "signed up" page leads with own time; error summary links focus the field; an unknown
confirmation link says "not valid or expired"; recovery pages use the main button; Archive "No answer" (counts as no,
said once), full-width answer line on phones, cutter note folded; Today's output mark takes the output's colour and the
milestone grid has no empty cell; Signups times carry PT, availability before the time; "Visuals review" in the menu;
Tracker rows two lines on desktop; the artist page's row arrow is not read aloud. Not changed: headings inside the green
room's disclosure summaries (HTML allows heading content in a summary; screen readers differ, listed for the human
test); the Graphics preview's small text (a scaled picture of the 1920 × 1080 card, with "The card reads" beside it);
phone Programme timeline names cut short (the list under it has them in full).

Full audit on b976386, published whole: 81 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift on portal pages 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 164 pass.

### Round 19 review (new reviewer): artist 78, staff 75

Both scores up on round 18. Four must-fix findings, each checked in the code: all confirmed and fixed (263d7d2, 0328a3a):

| Finding | Now |
|---|---|
| Cancelling a confirmed artist's only slot left them "booked" at the old time: their page, green room and the final schedule email gave it | Programme refuses that cancel (slot editor and running-order save) and says what to do: move the slot, or waitlist or decline them on Signups, which takes the slot out and updates their page. A confirmed artist always has a time (the database requires it) |
| The final-schedule date could fall while signup was open, and no screen showed it | Never before signup closes (and at the latest an hour before the show); "Final schedules emailed to artists" is a show milestone on Today and the Tracker, done by itself once every confirmed artist has been sent theirs |
| The phone Programme timeline cut names through | Names only on a phone, two lines ending "…"; times in the list below |
| On a VJ signup the error summary's contribution link focused a hidden radio | It focuses the first control that is shown |

Also: the final date on the artist's card in their own time ("Final from, your time: …"); page names match the menu
("Visuals review", "Archive permissions"); Tracker rows always two lines; Show night marks an on-air row once; Today says
tests not yet due apart from "nothing waiting", with no empty band; Team's name field labelled on phones; email buttons
open the artist's page (sign-in only when needed); deadlines say "end of day" only when they are; "Files due (recorded
sets)"; the Graphics preview says it is scaled; failed emails amber on Signups.

Change to the email rule: the final-schedule date is now "SYNC_FINAL_SCHEDULE_DAYS before the show, or when signup
closes if that is later" (round 20 moved it to the line-up date; see below). The dates once given here for a "26
December show" were the audit's test data, not a real show (corrected 22 Dec).

Full audit on 0328a3a, published whole: 81 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift 0.021 (Show night on a phone, as its live part refreshed; under 0.1); browser checks 45 of 45
and 3 of 3. Portal tests: 165 pass.

### Round 20 review (new reviewer): artist 76, staff 72

A stricter read of the emails and edge states. Five must-fix findings, each checked in the code: all confirmed and fixed
(ad5ac0c, 681d4c8, 86903d5):

| Finding | Now |
|---|---|
| A long page name beside More ("Archive permissions") pushed "Visuals review" off the menu at 1280; the menu check only ran on Today | The page is "Archive"; the name beside More is capped (tooltip has it whole); menu items a little tighter below 1400 px; the check runs on every staff page, and at once found Crew resources squeezing the menu to 500 px (a narrow layout): every staff page is now full width, text pages keep a reading width inside it |
| Final schedules could go out before the line-up was due | The final date is SYNC_FINAL_SCHEDULE_DAYS before the show or the "Line-up confirmed" date, whichever is later; the Signup tab says when |
| The VJ invitation said a musician still in review "is playing" | It says whether their set is confirmed, and that signing up is not a booking for either of them |
| The final schedule (and confirmation, new-time) emails gave Pacific only | The artist's own time first, with their zone, then Pacific ("Sunday 27 December, 4–5 AM your time (Europe/Berlin); Saturday 26 December, 7–8 PM Pacific") |
| The final schedule counted artwork, or a recording that failed its check, as the recording | It reads the newest recording: "has not arrived yet" or "did not pass its check: send a new version" |

Regressions fixed: the Files page's deadline leads with the artist's own time; "Final schedule emailed, your time: …";
Signups follows the one email rule (no "email the new time now" before the final date). Polish: artist tabs "Shows |
Files | Green room" under "Your page"; "Take off club66.tv" folded in Event Studio; the automatic "Final schedules"
milestone shows "Automatic" and is not an unowned task; graphics revisions "r2"; Emergency named once on its own page on
a phone. Not changed: the VJ invitation page does not name the musician (the link can be forwarded); staff screens keep
the artist-facing format names; the green-room meter's red zone appears when reached; Tracker and Archive keep Switch.

Process note: 681d4c8 was committed with one test failing (an assertion on the More label's new tooltip; the portal
code was right). Corrected in 86903d5, with the full suite passing (166).

Full audit on 86903d5, published whole: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift 0.018; browser checks 45 of 45 and 3 of 3. Portal tests: 166 pass.

### Round 21 review (new reviewer): artist 74, staff 69.5

The strictest read so far, of the emails and the states behind the screens. Four must-fix findings, each checked in the
code: all confirmed and fixed (25babd1, 4ce80a4, 5c78e0e):

| Finding | Now |
|---|---|
| Waitlist, decline and back to review took a confirmed artist's slot away and told them nothing, though the pages promised a cancellation is emailed | A confirmed artist whose booking ends is always emailed that their slot is released, whatever the date, own time first; Signups, the confirming step and the email rule say so. Someone never confirmed is not emailed |
| The signup Live tab said "ON AIR · receiving" for an artist on air with no signal | Show night's words and symbols: "On air · no picture or sound", "Connected · no picture or sound" |
| The artist card's own-time line read "Final schedule emailed" before anything was sent | "Can change until, your time: …" |
| The change email, the only one after the final schedule, gave Pacific only | Own time first, then Pacific |

Regressions fixed: Emergency commands split mid-word on a phone (now one line each, scrolling in a focusable, named
box); the Signup tab's rule text names the day-before cap. Polish: the safe-slate mark is a square in the On air panel;
"Resources" in the menu and on its page; an invited VJ is not offered library loops; Show night's clock gives the day
when it is not show day (in the main clock only on a phone); the clock group is a labelled group. Not changed: Today on
a phone keeps done milestones out of the list (they are counted); the receipt and verification emails give the show's
Pacific time (sent before an artist has a slot); the VJ invitation goes to someone whose time zone is not known yet.

Two full runs before the published one caught my own regressions (the phone cue row pushed below the first screen by
the new clock day; scrolling command boxes without keyboard access); both fixed before publishing.

Full audit on 5c78e0e, published whole: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 167 pass.

### Round 22 review (new reviewer): artist 78, staff 75

Back up on both. Four must-fix findings, each checked in the code: all confirmed and fixed (acb0059, 044c8a6):

| Finding | Now |
|---|---|
| The confirmation and new-time emails ended the set at the length asked, not the length given (25 asked, 60 given: "10:35–11:00") | The length given; the "released" email uses the slot as planned |
| The confirmation email said "run your connection test any time before the show"; the artist's page and Today say two days before | It gives that date |
| A running-order slot could sit days before its show, count as a set done, and keep Show night "on" | A slot must lie between six hours before the show and its end; a stray early slot no longer stretches the show's window |
| Off show day, Show night on a phone hid the day and the on-air artist's countdown, as if the set were tonight | The title clock gives the weekday; the next line keeps the countdown unless the slot is today ("on air now" is left to the On air panel) |

Regression fixed: the artist page's heading is "Your shows", matching its "Shows" tab. Polish: "Your time can change
until …"; a finished upload leaves no greyed Cancel; Event Studio's Signup tab leads with the final-schedule date; cut
Signups names have a tooltip; Partners says when there are none; only the page's name is underlined beside More;
"club66.tv" in lower case on the not-found page. Not changed: Tracker and Archive keep Switch; the header "Staff" link
(the staff home, Today); headings inside the green room's disclosure summaries (listed for the human test); the receipt
and verification emails give the show's Pacific time; the 18 December show's fallback copy (used only when it has no
description).

Note on the audit fixture: the interaction checks add a finished "Warm-up mix" slot an hour before the run, days before
the fixture's show, so that Show night's fold of finished sets can be exercised. The portal now refuses such a slot
from Programme; the fixture writes it directly, for that check only.

Full audit on 044c8a6, published whole: 82 captures; axe 0; targets 0; focus not shown 0; console errors 0; no sideways
scroll; worst layout shift 0.010; browser checks 45 of 45 and 3 of 3. Portal tests: 168 pass.

### 23 December: VJ music monitor, in development (not deployed)

Built to CLUB66-ADD-VJ-AUDIO-2026-V1. The developer response, with VJA-01 to -07 and what is not yet shown, is
`docs/smart-vj/vj-music-monitor.md`. Commits a730ce3 (engine), 9efed0b (portal), c5e24eb (setup, response),
ff8f949 (a session already open is closed when the VJ is no longer allowed).

- A confirmed live VJ, inside their connection test or slot window, hears the programme music in the green room. It
  is taken before the safety delay and played over receive-only WebRTC through MediaMTX (third party, MIT).
- Join audio and Leave; mute until joined; a volume on the page only.
- Status tells listening, silent music and lost connection apart. Routing steps cover Resolume and TouchDesigner.
- Permissions:
  - a signed grant bound to the signup and the window, re-checked against the record on every start;
  - an open session is closed 2.5 s after the VJ is withdrawn;
  - listening is WebRTC only;
  - the engine publishes with its own secret, never logged.
- Fault isolation: MediaMTX away and back leaves the programme at 30 fps, and the monitor republishes by itself.

Evidence: `tools/vj_monitor_check.py` ALL PASS; portal tests 169; engine tests 250. Full audit on ff8f949: axe 0,
targets 0, browser checks 47 of 47 and 3 of 3.

Not shown:
- VJA-02 and VJA-07 need a real VJ with Resolume and TouchDesigner on a Mac and on Windows;
- VJA-03, the alignment buffer and its calibration, is not built;
- Mode C (an advance recorded reference) and the operator's view in Master Control are not built.

Two portal tests depended on the weekday they ran on and failed on 23 December; both were fixed in the tests, with no
product change.

Activation needs:
- the Director's go-ahead;
- Sophia's review of the engine change;
- a DNS record for the monitor host;
- `infra/gcp/vj-monitor.sh`, written and not run.

Booth line (`rc/challenger-vj`, 127170f): MIDI controller mapping in the Visual Booth.
- Learn; pickup, so knobs never jump; kept in the browser.
- Never mapped: programme and safety controls. Learn never holds back Kill.
- `tools/vj_midi_check.cjs` 10 of 10 against the real booth, with a stand-in controller. Not yet tried with a physical
  controller.

Booth line, also 23 Dec (e97a49e): a scene library that survives restarts.
- Scenes are kept in the engine's state folder and written safely. A scene the booth can't show now is kept and listed
  with the reason, never offered. An unreadable file is set aside, not lost.
- Delete asks for a second press.
- Checks: 22 booth unit tests and 13 of 13 browser checks; the booth line's engine tests pass (204).

VJ green room, 23 Dec: "From your VJ software into OBS".
- Window or Display Capture first, which works with any program.
- Then Syphon on a Mac (with a fallback for OBS 32's reported black Syphon sources) and Spout on Windows (with the
  Spout2 plugin and the graphics-card requirement for TouchDesigner).
- Then a browser source for Hydra, matching sizes, and NDI as optional.
- Shown to VJs only (tested). Spot audit of both green rooms: axe 0, targets 0.

Music monitor, later on 23 Dec (0e08a6f): the listening right is explicit, per VJ (§06).
- `db/029_vj_monitor_right.sql`, one migration with its rollback, to run with the deployment. No right recorded means
  no music.
- Staff allow it, and Stop ends it within seconds (§03), from the VJ's Live tab or Show night.
- Staff and Master Control see who is listening (VJA-07).
- The green room says why the sound stopped and reconnects a bounded number of times.

Evidence: portal tests 169, engine tests 250, `vj_monitor_check.py` ALL PASS. Full audit: axe 0, targets 0, browser
checks 48 of 48 and 3 of 3.

Decision for the Director: allow each VJ by hand (built) or automatically on confirmation.

Mode C, recorded collaboration, 23 Dec.
- With the musician's permission, the VJ paired with a recorded mix hears its approved revision privately, with
  seeking, until the show ends.
- A recorded VJ's video names the mix revision and start it was made for. Its length is checked, and a newer
  approved mix asks for a timing check.
- `db/030_vj_reference.sql`, one migration with its rollback.

Evidence: portal tests 170. Full audit: axe 0, targets 0, browser checks 49 of 49 (Mode C playback and seeking) and 3 of
3. Downloads stay off: listening only.

VJA-03 timing, 24 Dec (04481f2, 3cde268).
- **Built:** engine probes, off unless switched on, and a measuring tool. Both legs are timed on the engine's clock,
  on three emulated networks, with an hour-long soak.
- **Monitor to browser, p95:** 390 / 467 / 588 ms on the local, typical remote and international models. The target
  (≤ 500 ms) is met on the first two.
- **Music to the VJ's returned picture:** 834 / 932 / 1000 ms. Its spread is under 20 ms, and there is no drift
  accumulation over the hour.
- **Monitor path shortened from what was measured:** about 65 ms off p95 in a like-for-like pair of runs. This changes
  the engine, so it needs Sophia's review.
- **Alignment buffer:** not built. It is a proposal with three decisions for the Director, in
  `docs/smart-vj/vj-music-monitor.md`.

Booth line, 24 Dec (a97eb56): lights on the MIDI controller for layer on/off and a queued take. Booth checks: 14 of 14.

VJA-03 alignment delay, 24 Dec (1f72cf4): built in staging, off by default, not for use on air until approved.
- **What it does:** delays the music before composition by a guest VJ's measured lag. It sits after the monitor tap
  and before the encoder, separate from the safety delay. It is bounded (1,500 ms proposed), operator-set and
  audited.
- **Releases itself:** on Kill, Stop, a sound change, or the picture leaving the VJ, and discards what it held.
- **Shown in the broadcast output:**
  - marker and click went from 855 ms apart to within 18 ms;
  - the held click never aired after a sound change;
  - the safety delay stayed at 15 s, and the programme at 29+ fps.
- **Evidence:** engine tests 256; Master Control spot audit: axe 0, targets 0 at four widths.
- **Engine change:** needs Sophia's review. It also needs the Director's decisions on the maximum, the per-slot use
  and the fallback threshold.

Independent review of the VJ work, 24 Dec (b6442ba). A fresh reviewer read the engine and portal changes against the
addendum's rules: no critical fault in Kill / Stop. Nine findings, each checked in the code and fixed:
- **Most important:** a monitor session could be labelled as another VJ and so escape Stop. MediaMTX's check now ties
  the label to the grant.
- **Feed restarts:** one failure could start two monitor (or speaker) pipelines, doubling at each failure. Now one
  restart, one pipeline.
- **Session lifetime:** window ends now apply by the engine's own clock during a portal outage, there are at most two
  sessions per VJ, and Leave closes the session at MediaMTX.
- **Smaller fixes:** in the alignment stage; HTTP ranges for Mode C; auditing of every alignment request.

Evidence: portal tests 170; engine tests 258; the monitor and alignment checks pass. Full audit: axe 0, targets 0,
browser checks 50 of 50 and 3 of 3.

Booth line, 24 Dec (7f60280): OSC through a bridge on the operator's computer (python-osc), with the booth's own
guards. Programme and safety addresses are refused, and fader moves are coalesced. OSC checks: 9 of 9.

Camera feeds, 24 Dec (2c03b1f). The geographic spec's Phase 1 (recorded clips) and Phase 3 (near-live refresh),
approved by the Director for development. No source is admitted, no real camera was contacted, and nothing is
deployed. Details, the Los Angeles candidate register, the proposed time-lapse addition to the spec and the
Director's decisions are in docs/remote-visuals/cameras.md.
- **Capture:** live HLS clips, held stills, operator clips and time-lapses, and CLUB66's own time-lapse from stills,
  all through the checked fetch. Shared hosts are pinned to the operator's own path.
- **Rights:** the grant lists what may be done with the pictures; the default is nothing.
- **Review:** every capture waits for a person, who sees a six-frame contact sheet.
- **On air:** a camera picture plays only with its credit, labelled with when it was filmed. A near-live picture
  past its freshness ceiling comes off at once, and so does any camera picture when the camera switch or Clean
  picture is turned on.
- **Independent review:** 11 important findings, none critical, each checked and fixed. Among them: a malformed
  time could stop the main loop applying Stop; relative playlist addresses resolved one folder too high; the caption
  could change before the picture did; approval now needs the whole capture played.
- **Evidence after the fixes:** camera check 39 of 39 (including the caption found in the programme picture
  itself); unit tests 13; engine tests 274; portal tests 170. Soak: 30 min with the refresh worker, at least
  29.8 fps, engine CPU unchanged.

White look, 24 Dec (a914d38). The red anniversary poster look in white for every overlay:
- the artist card, Next set, Up next, the partner credit and the camera credit;
- station screens: the standard white ones, unchanged;
- previews in docs/design/look-white-*.png.

Fixed, 24 Dec: the CLUB66 logo (bottom right) and Up next's time line overlapped when both were on, in every look.
The logo now gives way while Up next is on and comes back after it; the approved layout is unchanged. The rule is a
pure function now (playout.layer_shown), tested in tests/test_engine_safety.py.

Decided, 24 Dec (Director): for rights, CLUB66 is treated as commercial, though it is not run as a business. Camera
grants must say commercial use is allowed (grant.commercial), and unset means refused (enforced in cameras.py,
tested). Non-commercial sources (ALERTCalifornia, HPWREN) are held until licensed, and the Hollywood Sign needs the
Hollywood Chamber of Commerce's licence.

Camera feeds, the next round (24 Dec):
- **Worker CPU:** a soak that measured the refresh worker itself found it at 0.96 of a core without a ceiling (five
  near-live cameras every minute). Two changes:
  - a capture is cheaper: a faster encoder preset with deblocking kept, and the contact sheet from the same decode;
    7.8 s of CPU for a 6 s capture instead of 11;
  - the worker has its own ceiling, a quarter of a core averaged over 10 minutes; over it, cameras wait their turn.

  Soak, 30 min: the worker averaged 0.20 of a core; the programme stayed at 29.8 fps or more; the engine's CPU was
  unchanged.
- **Disk:** no capture when under 2 GB is free (found when this machine's disk filled; the show's recordings share
  the disk).
- **Raw versus processed:** tools/camera_reel.py on synthetic stand-in footage, every result measured with the
  admission gate. Feedback zoom makes ordinary footage flash (15/s) and is not for camera pictures. Light trails and
  mono threshold calm a flashing picture. Hard cuts every 4 s measured 1.0 flash/s. See docs/remote-visuals/reel/.
- **Evidence:** camera check 39 of 39; unit tests 16; engine tests 278.
- **Second review (this round):** 1 important finding (cameras late in the list starved under the CPU ceiling) and
  8 minor, each fixed (see docs/remote-visuals/cameras.md).
- **Collections name cameras:** a curated collection can list `camera:<source>/<camera id>` and follows that
  camera's current approved capture.
- **Evidence:** camera check 40 of 40; camera unit tests 18; engine tests 280; Master Control audit clean.

UX addendum, Programming (24 Dec): Programme now shows what happened against the plan, closing the "no live states"
item (outstanding item 2; the programme clock in Master Control was already built).
- **Each slot says what happened:** aired (with a bar for what actually went out), started late, running or ran
  over, ended early, did not air, or not on air yet (with the engine's hold reason).
- **Running into the next slot:** said in a notice, in the present or the past tense.
- **Legend:** says that order changes are previewed and change nothing until confirmed. The axis is labelled Pacific.
- **Built from:** the actual start and end the portal already records when the engine carries a slot
  (programme.slot_states), so it shows only facts the system holds.
- **Phone fixes found by the audit:** the slot form and the staff header no longer widen the page.
- **Evidence:** portal tests 173 (two new, plus a page test); full audit as in docs/design-audit/README.md.

Still open from the UX addendum, needing people or browsers this container may not install:
- human usability sessions;
- screen-reader runs (VoiceOver, NVDA);
- WebKit and Firefox runs (the environment's rule is not to install other Playwright browsers here);
- field Core Web Vitals.

Programme live states, independent review (24 Dec): 3 important and 4 minor findings, each checked in code, all fixed.
- **Sets stayed open for good (important).** An end was written only when the next slot of the lane was confirmed.
  The last set of each lane, and a set before a gap, read as "running 48300 min over", stretching the timeline over
  a month. Now:
  - the portal remembers when it last saw each set on air;
  - it writes that time as the end once the set's planned time is over and the engine has moved on;
  - a set this process never saw (it restarted) keeps no end, and the page says "end not seen" without claiming a
    length.
- **"ON AIR" next to "not on air yet" (important).** "ON AIR" came from the schedule's current slot. It is now said
  only while the engine carries the slot and its source is on the bus (`programme.carrying`).
- **Facts stated beyond what was seen (important).** The wording is now "not seen on air" and "seen on air". The
  legend says times are as the portal saw them, every 2 seconds, and that nothing is recorded while the engine is
  not reporting, or in Manual. This is the Show page's wording.
- **Hold reasons lasted one tick (minor).** This is an engine fix and needs Sophia's review. A refused slot is not
  retried, but its reason was cleared after about 0.5 s. The reason now stands while the refused slot is the one
  applied (`Timeline.refused`), and goes when the slot changes or Auto resumes.
- **Other minor fixes:**
  - "ran 0 min into" no longer appears: a full minute is needed;
  - untitled slots in notices use the source label;
  - tests were added for the lane, the open last slot, Manual, stopped output and missing telemetry;
  - the page test now drives the portal through engine telemetry;
  - a no-op CSS rule was removed.
- **Evidence:**
  - portal tests 177;
  - engine tests 282 (tests/test_timeline_holds.py fails on the old engine);
  - full audit as in docs/design-audit/README.md.

Design Direction 07, multi-contributor cards (24 Dec, on-air checklist item 6): names too long for one line go on
two, as entered.
- **Where the line breaks:**
  - before a joiner the name already has (b2b, &, vs, x, with, feat.), so each act stays whole on its line;
  - otherwise at the most even break;
  - never a word added, dropped or moved;
  - the name shrinks only past that.
- **Where it applies:** Now playing, Next set, Up next, and the Event Studio preview with its note.
- **Engine changes, which need Sophia's review before any deploy:**
  - the card canvas is 540 px instead of 420;
  - the scrim is lifted for taller blocks;
  - red and white lines are kept within 860 px.
  - One-line cards are unchanged: the added area is transparent, and the rest differs by at most 4/255 in the Line
    scrim.
- **Contrast,** measured over CLUB66's own loops: every case meets 3:1 for names and 4.5:1 for small lines. The table
  is in docs/design/onair-checklist.md.
- **Evidence:**
  - engine tests 294 (tests/test_card_names.py, 12 new);
  - portal tests 177;
  - design audit of the Event Studio Graphics tab: axe 0, targets 0, no sideways scroll, layout shift 0.

Design Direction 07, social formats (24 Dec, on-air checklist item 16): the lineup poster comes in three formats
from the same saved lineup.
- **Post, 4:5:** 1080 × 1350, unchanged byte for byte.
- **Square:** 1080 × 1080.
- **Story, 9:16:** 1080 × 1920, with its text clear of the app's top and bottom bars.
- **Where:** Event Studio's Artwork tab has a download for each. They are staff-only, and an unknown format gives
  404.
- **Found by the audit, and fixed:**
  - the download links were too small to tap; they are buttons now;
  - the Graphics preview moved 0.012 on a phone when its web font arrived. It now waits for the font and is fitted
    once.
- **Evidence:**
  - portal tests (test_lineup_poster_comes_square_and_as_a_story);
  - audit of the Artwork and Graphics tabs: axe 0, targets 0, no sideways scroll, layout shift 0.

Multi-contributor cards, independent review (24 Dec): 5 important and 3 minor findings, each checked in code, all
fixed.
- **Joiners inside names (important).** "&", "x", "and" and "with" counted as joiners, so "PLANET X B2B AÏSHA DEVI"
  aired as "PLANET / X B2B AÏSHA DEVI". Only b2b, b3b, b4b, vs and versus are joiners now.
- **A person's name split to save size (important).** A name with a joiner now always breaks there, whatever the
  size, so each act stays whole. Only a name without a joiner gets an even wrap.
- **Some one-line red names now wrap (important, kept).** Red and white names between 860 and 1150 px now go on two
  lines. As one line they failed contrast: "Hurricane Richard" measured 2.9:1 and 4.2:1, against 3:1 and 4.5:1
  needed. This is recorded as the Director's call.
- **The Event Studio preview followed another rule (important).** It now uses the same rule. The original looks
  (Classic, Dark, Light, Grid) wrap too; Dark is the engine's default. The note no longer claims the preview's
  sizes are on-air sizes.
- **The camera check hard-coded 420 px (important).** It now uses the caption layer's own size. The partner credit
  and camera caption keep 420 px layers (`TOP_LAYER_H`), identical to before.
- **Minor fixes:**
  - after rounding, no line is wider than its limit (measured again in the real font);
  - the tests now use the real fonts and the review's cases;
  - one-line cards are drawn on the old canvas, so they cost what they did (191 ms) and are identical;
  - a wrong-sized card image is dropped with an error.
- **Engine change:** needs Sophia's review before any deploy.
- **Evidence:**
  - engine tests 299;
  - portal tests 178;
  - camera check 40 of 40;
  - audit of the Graphics and Artwork tabs: axe 0, targets 0, no sideways scroll, layout shift 0.

Booth line, 25 Dec (42fcce2, cc407ff): the development branch merged into the booth line (246 commits since 15 Dec).
- **Conflicts resolved:**
  - playout.py: both sides kept; the booth's beat tap after the alignment stage;
  - visuals.py and decisions.md: the development side;
  - Master Control: the development file with the booth's link, its status and the Director's one-screen layout
    (16 Dec).
- **Layout fixes found by the audit:**
  - the layout block now comes last in the stylesheet (Safety had landed in the middle column);
  - the Loop library moved to the wide left column;
  - a narrow Visuals section stacks its preview and buttons. "Cut to slate" was clipped at 1280 and 1440, also
    before the merge.
- **Phones:** Safety stays right after Sources.
- **Evidence:**
  - engine tests 301, portal tests 178;
  - booth unit tests 22/22; browser, MIDI 14/14 and OSC 9/9;
  - Master Control audit at four widths: axe 0, targets 0, one screen.

Guests' live pictures in the Visual Booth, 25 Dec (Smart VJ review PB-3). Development only; production BLOCK unchanged.
- **Portal (b8257f5):**
  - the guest's own permission to mix their picture, asked on their Live page for live A/V sets and live VJs (db/031,
    with rollback);
  - off unless given, and changeable during the set;
  - logged both ways and shown to staff;
  - sent to the engine on every grant.
- **Engine, booth line (75d1ec2):**
  - a live layer is drawn only while all of these hold: the output runs, the input is not killed, the guest is
    connected and allowed now, their permission is confirmed within 30 s, and the picture is live. It is black
    otherwise, checked on every frame;
  - the permission is never restored from the saved grants;
  - a take that would mix a picture it may not is refused with the reason;
  - Smart VJ never picks a live picture;
  - the visuals credit names the guests in the mix;
  - each change of who is in the mix is logged and archived.
- **Evidence:**
  - portal tests 179;
  - engine tests 307 on the booth line;
  - booth checks pass;
  - `tools/vj_live_layer_check.py` ALL PASS twice, with a real engine, SRT guest and stand-in portal: refused,
    allowed, in the output, credited, withdrawn in 0.8 s, killed black.
- **Needs:**
  - Sophia's review of the engine change;
  - the Director's word on the permission text;
  - db/031 with the deployment.

Live guest pictures, independent review (25 Dec): 3 important and 4 minor findings, each confirmed and fixed.
- **The booth's reader cut the programme short (important).** The booth read each live input's channel a second
  time. Intervideo readers share one timeout count, so the programme held a live input's last frame for ~0.7 s
  instead of ~1.0 s (measured both ways). Frames now come from a probe on the input's own pipeline, copied only while
  the guest may be mixed. 23 picture formats are read from GStreamer's own description, each verified against a known
  colour; any other is refused by name.
- **The permission followed the newest connection (important).** There is now one guest per input while the
  connected one is still sending, and each frame is tied to its sender's code.
- **Smart VJ took saved scenes with a guest's picture (important).** It no longer does.
- **Minor fixes:**
  - credits: no visuals credit back to the musician, and never by port;
  - every change of who is in the mix is logged, Kill and faults included;
  - the portal permission is cleared by a database rule when the format changes or the signup is withdrawn or
    declined, so it never silently comes back;
  - the portal test now uses a second signed-in artist.
- **Evidence:**
  - booth line (a403393): engine tests 335, booth checks pass, end-to-end ALL PASS twice;
  - portal tests 179.

Desktop review (26 Dec): a session on Eron's Mac reviewed the development branch (ca41c44) and the booth line
(694468d). Its report is `docs/release/desktop-review-findings.md`, copied unchanged from
`claude/review-desktop-20261226` (351b0ff). It found 5 important and 18 minor findings. Each was checked in the code
here, and every engine finding that could be run was reproduced before it was fixed.
- **Important, all fixed:**
  - **1. Guests' pictures read with the wrong layout (booth line).** Confirmed by running the engine's own input
    chain (file source, decodebin, the probe): a 1366 × 768 H.264 guest was 95 % wrong against ffmpeg's picture
    (mean error 97 levels). With the buffer's own plane layout (its video meta), it is 2 % (mean 2.0), the same as an
    unpadded 1920 × 1080 picture. A test now compares a padded decode position by position. The end-to-end colour test
    is tightened: its old threshold would have passed the fault.
  - **P1. "During my set" was every connection window.** The portal now sends the mix permission only while the
    guest's set runs: inside a planned slot (or their confirmed time before they are in the running order), or still
    seen on air past its end. Not their soundcheck, a connection test, the two hours before, or the gap between two
    slots. Only for a confirmed booking.
  - **C1–C3 (booth line).** A MIDI pad right after a knob move waits for the move to land, then acts (Cancel now
    cancels). Pickup is measured again after a recall. An OSC Take button's release is no longer a second take.
- **Minor, fixed:**
  - **P2.** db/031 also clears the permission when a booking leaves "confirmed" (waitlisted, released to review).
  - **P3, P4.** Programme no longer gives a set an end it never saw (after a portal restart), and no longer ends a set
    on one missed report: gone 20 s past its planned end, it is ended at its last sighting; seen again within half an
    hour, it is reopened.
  - **P5.** The timeline and the slot list use the same words, from one function. Without fresh engine reports, a
    set whose time has come reads "engine not reporting", not "not on air yet".
  - **P6.** A lineup too long for a poster shows its last names as "+ N more", never over the footer, and Event
    Studio says how many each format leaves out.
  - **Booth line:**
    - a frame-copy fault blacks that input only, until its next good frame;
    - a queued take whose guest may no longer be mixed is cancelled with the reason;
    - BT.2020 is read with its own matrix, and HDR is refused by name;
    - MIDI: a clean reconnect, forbidden stored mappings dropped, and a disabled Speed no longer kept for later;
    - OSC: address ranges, IPv6, refused senders logged, bad values refused without a traceback, failed edits kept,
      one request at a time, buttons rate-limited, and commands logged as from the OSC bridge;
    - the README's OSC check condition.
  - **Master Control (both branches):**
    - dropdowns and slider tracks drawn the same in every browser;
    - the status strip's More button is named.
  - **Master Control (booth line):**
    - the one-screen layout from 640 px high (audited at 1280 × 680);
    - "Next N…" and the wrapped transition buttons, found on the way.
- **Not changed, with the reason:**
  - **5. Card capitals: closed, no change (Director, 27 Dec).** The lineup is new every show and smpl. is not on the
    next one, so there is no per-artist spelling list to keep. Cards show each name in capitals as the artist
    typed it.
  - **P7. Headings inside `<summary>`** may be missing from VoiceOver's rotor. The review marks it suspected, and the
    pattern is used across the portal; it waits for a VoiceOver check on a Mac.
  - **Engine test counts:** the review counted 297 and 333 statically; pytest collects 299 and 339 (the booth line
    now has 4 more tests).
- **Evidence:**
  - development branch: portal tests 180, engine tests 299, Master Control audit at 1280, 1440, 1920 and 390 with no
    axe failures;
  - booth line: engine tests 339; booth unit checks; MIDI 17/17; OSC 13/13; smoke 160 frames at 30.2 fps;
    `vj_live_layer_check` ALL PASS with the guest's colour (255, 0, 254); Master Control audit at 1280 × 680,
    1280 × 800, 1440, 1920 and 390 with no axe failures.

CLUB66 studies: circles and pills (27–28 Dec, `platform/visuals/studies`). The Director looked at a Berlin studio's
generative studies and asked for CLUB66's own: "circles, pills, not the flowers; use libraries if they exist; faster,
morphing, scrolling".
- **What:** five ISF shaders, rendered offline at 1080p with the pinned ISF renderer into seamless loops.
  - Pill Lanes, Liquid Pills (pills that merge like liquid), Pill Grid, Halftone Drift and Bead Tide.
  - Real 3D pills and spheres (Inigo Quilez's ray intersections, MIT), with colour bands that follow the form.
  - The engine is unchanged.
- **Research and reviews:**
  - **Research on photosensitivity:** ITU-R BT.1702 counts rows of repeated shapes as stripes. So grids that move
    in place are five across at most, and dense fields only flow one way.
  - **An independent peer review of the first set** found:
    - a loop with a colour jump at its seam, which photosafe's seam figure missed, hence a new full-size colour
      seam check straight from the renderer;
    - a row vanishing on screen;
    - light that turned with the objects;
    - a seven-row pattern risk;
    - one study too close to a reference piece;
    - an overall look that undersold the brief.
    All were fixed, and the studies were then made two to three times faster after the Director's note.
  - **Discarded:**
    - Skia was measured and was slower on the server's CPU.
    - A hand-written live renderer was set aside for standard shaders.
- **Results:** all five pass.
  - Flashes: 0.5 to 1.0 a second, against a limit of 3.
  - Seams: like any frame step (ratio 0.74 to 1.14).
- **Filed:** Drive CLUB66 › 04 › 01_VIDEO ASSETS › Visual Library — CLUB66 Studies — REVIEW ONLY, with a README. The
  loops are PROPOSED in `show-library-admissions.md` for Sophia; nothing is loaded.
- **Later:**
  - making them music-reactive (the shaders already take a `drive` input);
  - the reference reels themselves, which this server cannot open.
- **Director, 28 Dec:** "3, 4, 5 were beautiful, keep." Pill Grid, Halftone Drift and Bead Tide are unchanged. The
  other two were reworked as asked ("scroll horizontally, more pulsing and interesting"):
  - Pill Lanes scrolls sideways with depth (parallax) and pulses on a 120 BPM beat;
  - Liquid Pills scrolls sideways and pumps on the beat.
  Both re-rendered: 1.5 flashes a second (limit 3; the pulses change size, never brightness); seams 0.96 and 0.69.
  On Drive, the superseded copies were replaced.


## CLUB66 studies: final renders and the admission package (29 Dec)

- **Renders:** all twelve studies are rendered as final masters and pass: 0.0–1.5 flashes a second, loop seam
  ratios 0.69–1.00. Pill Tide failed its first full render (seam 1.92) and was re-rendered after a fix: its row
  number used the 17 rows drawn instead of the pattern's 14-row period.
- **Drive:** review copies replace the stale ones; the unchanged Liquid Pills copy stays (its master checksum
  matches the record). A "Load package" folder holds the masters byte for byte, in parts, with `SHA256SUMS` and
  `LOAD.txt`; the rejoin was tested and all twelve verify.
- **Admission:** the rows in `platform/visuals/show-library-admissions.md` carry the figures and checksums, PROPOSED
  for Sophia.
- **Not done:** nothing is loaded. This container has no Google Cloud credentials. The load needs Sophia's ruling and
  Eron's written authorization naming the commit.

## Broadcast graphics 2027: rounds 3 and 4 (29 Dec)

- **Direction:** the Director asked for "more elegant", "Pentagram … that level of execution", and "too many weights,
  keep the simple weights and typefaces from the black-and-white Two Years".
- **System:** one grid (12 columns, 96 px margins, 8 px baseline) and one padding rule. Type is aligned by its measured
  ink. Only the TWO YEARS faces and weights: Inter ExtraBold, Inter Display ExtraBold for names, Inter Bold.
- **Independent review:** findings checked in code and pixels, then fixed: loose tabs, off-margin type, mixed label
  sizes, film browning the ink, film on the cards, slivers in Window, a one-frame cut in every ident at 2.0 s.
- **Checks:** all twelve clips (three sets, four screens each) at 0–1.0 flashes a second, none red.
- **Status:** design exploration in `platform/engine/station/sets/`. Nothing on air changes until a set is chosen and
  built into the engine's cards and station screens.

## The 2027 looks in the engine: Fog, Window, Spectrum (29 Dec)

- **Asked:** the Director, on the round-4 reels: "add all 3".
- **On-air looks:** Master Control › On-air look › 2027: Fog, Window, Spectrum.
  - `club66_engine/cards27.py` draws the artist card, Next set, Up next, the partner credit and the camera credit in
    tabs on the design system's grid, with the TWO YEARS type.
  - Type is placed by its rendered ink; a name on two lines is spaced by its accents and descenders.
  - Contrast over any picture: ink on paper 18.3:1, white on the #024 blue 8.3:1.
- **Station screens:** Starting soon, Intermission and End screen in each look (`tools/build_station_sets27.sh '#024'
  '22.01.2027'`).
  - Each is 168 s with the standard screens' sound (the approved voice), BT.709-tagged, at 7–18 MB.
  - Every file measures 0.5 flashes a second at most, and the loops join without a jump.
  - The lower left is left to Next set, two-line names included.
- **Partner layer:** it now reaches the frame's right edge. The older looks' credits land on the same frame pixels
  (checked for every look).
- **Tests:** `tests/test_looks27.py`, 18 new. Engine suite: 325 passed.
- **Python:** the GStreamer bindings on this machine are built for Python 3.12, and `python3` is now 3.13, so the
  engine suite runs as `python3.12 -m pytest`.
- **Not changed:**
  - the corner bug (a fixed watermark layer);
  - the cards' motion: the engine's fade and slide; the tabs' own extend-and-retract stays in the design file.
- **Status:** development only. The engine changes need Sophia's review, and nothing deploys without the Director's
  written authorization naming the commit.

## The 2027 bumpers: design pass with two peers (30 Dec)

- **Asked:** the Director: "design pass those videos with the peers, and the direction of your bumpers".
- **Reviewers:** two independent peers reviewed on-air reels of Fog, Window and Spectrum, briefed with the #024 draft,
  the Type Spectrum screenshot, the TWO YEARS rules and the Director's words. One looked at direction
  (Pentagram-level), one at craft as delivered (4,500 kbps, phones, layering). Each finding was checked in frames,
  measurements or code before it was fixed; the record is in `platform/engine/station/sets/README.md`.
- **Would have aired wrong, now fixed:**
  - The TWO YEARS voice under #024: the screens now carry the approved bed alone. It is mastered to −41 LUFS, about
    −32 on air as under the voice. A test measures each file.
  - Starting soon and End composed around a Next set card the engine never shows there.
  - Idents that ended on an empty field.
  - CLUB66 appearing twice in Fog's ident.
  - Slivers of the # in Window.
  - Red in the spectrum, which would clash with "red for the last sets".
  - 1 px edge lines from the weave.
- **Direction:**
  - Each loop is a 24 s phrase (12 bars) with the #024 draft's slide and the type-led page.
  - Each screen has a role: Starting soon builds, Intermission breathes and turns to the page, the End rests on the
    page.
  - The film's distortion appears only while something moves (offset slices of rows).
  - Halation is kept off the ink.
  - Idents are 8 s, start at once and end on the mark.
- **Cards (engine):**
  - The 2027 looks slide their cards in from the edge at full opacity, on the design's ease
    (`playout.card_motion_points`); every other look keeps its fade.
  - Names at the TWO YEARS card sizes: 96 px, and 52 px on Up next.
  - Next set has a 30 px label and its time at 52 px, so the countdown reads on a phone.
  - Up next sits on the card's baseline.
- **Checks:** 9 station files, 168 s each, BT.709, at 0.5–1.5 flashes a second. Engine suite: 331 passed.
- **Raised for the Director (not done):**
  - wiring the ident into the engine, with a sound sting;
  - a dark ground late in the night (Fog's paper against dark sets);
  - 4:5 and 9:16 posters;
  - the edition's colour as Fog's core.
- **Status:** development only; Sophia's review before any deploy.

## The 2027 looks in Helvetica; the Director's four (30 Dec)

- **The typeface.** The Director: "this isn't the Helvetica from our TWO YEARS mother, same weights". The 2027 system
  had fallen back to Inter, because Helvetica Neue is not installed on the render or broadcast machines.
  - Now one weight, as the original: Helvetica Neue Bold where CLUB66 installs a licensed copy
    (`CLUB66_HELVETICA_BOLD`, or `local()` in the design file).
  - Otherwise TeX Gyre Heros Bold: URW's Helvetica, free (GUST Font License), `fonts-texgyre`, added to the engine
    server's install.
  - The Monotype licence for the machines remains the Director's decision. The Drive copies are Apple's system files,
    for Apple computers only.
- **The four, approved "yes on all 4":**
  - **Edition colour:** Fog's core is the edition's colour (`COL=`); Spectrum's field the same. Never red.
  - **Night ground:** from midnight to 06:00 PT, Fog plays on an ink ground (look `fog-night`), switched by the engine
    once each screen is off air.
  - **The ident in the engine:** a station screen in Master Control (after End). It plays once from its first frame,
    with the look's own original sting (−29 LUFS mastered, about −20 on air), then hands back to what was on before,
    unless the operator moved on.
  - **Posters:** 4:5 and 9:16 per look, from the design system's poster mode (`tools/build_posters27.sh`), in
    `docs/design/posters/`.
- **Status:** development only; Sophia's review before any deploy (the sting is new audio on air).

## The ident, redone: a silent HTML overlay (31 Dec)

- **Asked:** the Director: "the idents won't have sound during broadcast when music is playing, will they? I'm not a
  fan of the video; maybe use HTML to generate it so it's better."
- **The finding:** as first built, taking the ident during a set would have replaced the music with its sting.
- **Now:**
  - **Silent overlay.** The ident is a transparent overlay over a set's picture, with no sound at all. The music and
    the visuals carry on underneath. It plays once from Master Control (Graphics › Ident), and looks without one
    refuse it.
  - **New motion, in HTML with GSAP** (`station/sets/ident.html`): slivers that open onto their type, letters rising,
    the edition number rolling up like an odometer, one slide with a single frame slip. It renders crisp, and the
    row slices are gone.
  - **The file:** VP9 with alpha (about 0.9 MB). The engine decodes it into a full-frame graphics layer.
- **Retired:** the sting, its generator and the video idents.
- **Tests:**
  - every ident is video-only with alpha;
  - the layer shows over a set's picture only;
  - decoding into the layer leaves the sound bus as it was;
  - a look without an ident is refused.
- **Status:** development only; Sophia's review before any deploy.

## The station screens in the ident's language (31 Dec)

- **Asked:** the Director, on the new ident: "beautiful". The same motion now runs through Starting soon,
  Intermission and End in Fog, Window and Spectrum (`station/sets/sets.html`, GSAP's SplitText).
- **The vocabulary:**
  - tabs run out as 8 px slivers and open from their middle onto their type (a clip, so the type never moves);
  - the letters rise in their own masks;
  - on Starting soon the edition number rolls up like an odometer and away again;
  - Fog's Starting soon builds from nothing, as the ident does.
- **The film layer** on the screens is now only the falloff, the dither and one deliberate frame slip per phrase. The
  row slices and the weave are gone.
- **Status:** development only; Sophia's review before any deploy.

## Cameras that need no permission (31 Dec)

- **Asked:** the Director: "are there any we need no permission for".
- **Found:** yes, US Government cameras (USGS, the National Park Service, NOAA), which are public domain and need only
  a credit. London's TfL JamCams come under an open licence that allows commercial use, with "Powered by TfL Open
  Data".
- **In Los Angeles:** one clean camera, USGS at Topanga Creek on PCH in Malibu, with stills every 15 minutes and its
  own time-lapse. The NPS Channel Islands cameras turned out to be explore.org's, so they are held.
- **Added to the register** (`docs/remote-visuals/la-camera-candidates.json`, all pending), with the evidence in
  `docs/remote-visuals/cameras.md`.
- **Next:** admission needs Sophia's record and the Director's admission; no outreach. No camera was contacted.

## The no-permission camera families, looked at (31 Dec)

- **Asked:** the Director: "check and show me all of them". Contact sheets went to the Director; no pictures were kept
  in the repository.
- **National Park Service:** 22 air-quality cameras, public domain, a still every 15 minutes with an archive. The
  strongest family: Grand Canyon, Big Bend, Joshua Tree and the others.
- **USGS volcano cameras:** the camera list mixes owners: FAA, NPS, WSDOT (copyrighted) and ski areas. Only the
  observatories' own cameras are clean. Kīlauea is the standout.
- **TfL JamCams:** 352 x 288 clips with TfL's roundel burned in, and some placeholders and corrupted stills. Mosaic
  material, once TfL's view on the logo is known.
- **Details:** `docs/remote-visuals/cameras.md`. Nothing admitted.

## Space sources (31 Dec)

- **Asked:** the Director: "are there any space". Yes, all public domain and needing only a credit:
  - **NOAA's GOES satellites:** the Southwest, with Los Angeles, every 5 minutes; the whole Earth every 10.
  - **NASA's SDO:** the Sun.
  - **NASA's EPIC:** the whole Earth, daily.
- **The pick:** GOES-West: near-live, our city, and city lights at night. Its burned-in NOAA emblem gets cropped.
- **Shown:** a 24 h time-lapse; no sudden brightness changes.
- **Details:** `docs/remote-visuals/cameras.md`. Nothing admitted.

## GOES-West, ready to admit (31 Dec)

- **Asked:** the Director: "do it".
- **Built:**
  - **The crop:** an operator's stamped emblem or caption strip can be taken off stills, clips and time-lapses. The
    grant must allow it, and at least half of each dimension is kept.
  - **GOES-West's two entries:** a near-live still every 5 minutes, and a 24 h time-lapse each day. Both are cropped
    to 16:9 with NOAA's emblem off and credited "NOAA/NESDIS STAR".
- **Proved:** a live capture from NOAA, and a 24 h time-lapse, through the real pipeline in a development copy of the
  library. Both were cropped, checked for flashes and waited for review.
- **Left:**
  1. Sophia records the evidence.
  2. The entries are copied into `sources.json`.
  3. Each capture is approved in Master Control.
- **Evidence:**
  - engine suite: 338 passed;
  - camera check: 40 of 40.
- **Status:** development only; Sophia's review before any deploy.

## GOES-West: cheaper captures, rights record ready (31 Dec)

- **Asked:** the Director: "procede".
- **Cost:** a still capture took 55.6 s of CPU at first; it is now 13.6 s, about 0.05 of a core at one capture every
  5 minutes. The hold is encoded once at 2 fps inside 1080p, and the library's pass makes it 30 fps. What airs is
  unchanged.
- **Rights record:** `docs/remote-visuals/rights/NOAA-GOES-WEST.md`, for Sophia to check and sign.
- **Open, the Director's decision:** approval cadence. Each near-live capture needs a person to play it through, so
  the 5-minute still needs an approval at least every 30 minutes on air. The options are in `cameras.md`.
- **Evidence:** engine suite 338 passed; camera check 40 of 40.

## The camera credit in micro meta (31 Dec)

- **Asked:** the Director: "the date and time of the clips should be micro meta", then "this is huge onscreen".
- **Before:** in the 2027 looks the credit was set like the partner credit, 30 and 24 px tabs, 673 x 112 px: a third
  of the frame's width.
- **Now:** all of it is micro meta (`cards27.MICRO`, 18 px, tracked +0.04 em as small type needs), in two stepped
  tabs: the place, then the credit with the date and time. 503 x 96 px.
- **Unchanged:** the tabs keep the system's padding rule. The older looks' credit (a 17 px small line) is as it was.
- **Evidence:** engine suite 339 passed; camera check 40 of 40.

## The bar (31 Dec)

- **Asked:** the Director: "build it and show me". The bottom crawl in the 2027 looks (`club66_engine/bar27.py`;
  Graphics > Bar in Master Control).
- **What it carries:** micro meta on a 32 px paper band at 80 px a second, with the CLUB66 logo turning between the
  pieces of type. Black, as the Director asked; once a bar.
- **Each pass:** the picture's lead, then the edition or now playing with the next set.
  - **A camera:** its credit. The top-left credit layer gives way only while the bar carries that same credit.
  - **A stock clip whose licence needs a credit:** VISUALS · credit. It cannot air without the bar
    (`Asset.eligibility`).
  - **Our archive footage** (`archive` on an asset): FROM THE ARCHIVE · edition · date.
  - **CLUB66's own loops:** nothing extra.
- **The lead changes at the cut.** It never shows over the station screens, in an emergency, with Clean picture or in
  the older looks. Switching to another look takes it off.
- **Proved in the real engine** (development):
  - the worker's own programme output, 66 s: a fresh GOES-West capture from NOAA, a loop marked as needing a sample
    credit, one marked as archive, a plain loop, then the 24 h time-lapse;
  - each lead appeared at its cut, the credit layer stood down only for the camera pictures, and 1,975 frames were
    pushed in 66 s;
  - the approvals and the two marks were made in a scratch copy of the library only.
- **Cost:** 0.6 ms a frame, under 2 % of one core.
- **Evidence:** engine suite 345 passed (`tests/test_bar.py`: 6); camera check 40 of 40.
- **Status:** development only; Sophia's review before any deploy.

## One logo at a time, and no stills on air (1 Jan 2027)

- **Asked:** the Director: "the bar should have 1 club66 at a time not 3" and "i don't want stills on air".
- **The bar:** the logo goes in only where the last one is at least a screen's width behind, so one is on screen at a
  time. A micro dot sits between the other pieces of type. Tested over 80 s, with a lead and without.
- **No stills:**
  - **At air time:** a camera's held still is refused ("stills don't go on air"). A time-lapse made from stills
    moves, so it airs. The library's programme `"stills": "on"` is the only way back.
  - **Fetching:** the refresh worker no longer fetches held stills while they are off.
  - **GOES-West:** the near-live still entry is withdrawn. GOES-West airs as its 24 h time-lapse, one approval a day.
  - **The camera check** still exercises the still pipeline, with stills on in its own fixture library.
- **Proved in the real engine:** a cue of the GOES still was refused ("cannot play: stills don't go on air"). The
  time-lapse, a sample-credit loop, an archive loop and a plain loop played with the bar: one logo on screen at a
  time.
- **Evidence:** engine suite 346 passed; camera check 40 of 40.

## The black-and-grey generated loops, blacklisted (1 Jan 2027)

- **Asked:** the Director: "those graphic ones that are black and grey generated are ass and need to be blacklisted".
- **Blacklisted:** all six of the library's generated loops (Interference, Tide, Lattice, Pulse field, Spiral,
  Horizon), in `engine/assets/visuals/blacklist.json`.
- **How they are matched:** by id, by checksum, and by picture fingerprint, so a re-render or an upload of the same
  loop is refused too.
- **The rules:**
  - a blacklisted clip never airs ("blacklisted: …", before every other rule);
  - acquisition and uploads refuse it;
  - the library builder skips it;
  - Master Control shows why.
  - A broken blacklist file takes nothing off air.
- **What airs now instead:** the library has no other loops yet. A set that calls for library visuals gets nothing
  from the player, and within about 2 s the supervisor moves the picture to the Intermission screen. Replacements are
  the next step: the CLUB66 studies (circles and pills) are shaders with a renderer, not yet rendered or admitted.
- **The checks:** the visuals, review and camera checks exercise engine mechanics with a library copy that has no
  blacklist (as they did before).
- **Evidence:**
  - engine suite 349 passed (`tests/test_blacklist.py`: 3, including an upload of Tide refused);
  - camera check 40 of 40; visuals check and review check all pass.

## Envato clips for #024: the Director's decision (1 Jan 2027)

- **The Director:** "we already said we can use the envato clips". Recorded as his decision that the Envato Elements
  clips from TWO YEARS may be used on #024.
- **What the written record held until now:** Evan's licensee authorisation (17 Dec) names the 18 December 2026
  broadcast, and Sophia's condition on the clips added that night was "this show only".
- **Open, for the licensee and Sophia:**
  - Evan's written authorisation for #024 (the items registered to it on his Envato Elements subscription);
  - Sophia's admission of the clips for #024.
- **Pexels:** four clips aired on 18 Dec; four more and 14225291 were kept out (Director). Whether the four that aired
  are used on #024 is the Director's call.
- **Where the files are:** bought stock clips never go into the repository or onto Drive. The show's clips are on
  the stopped show server's disk (not yet checked) and the Director's Mac.

## New Year stream: the analog instrument played by the music (1 Jan 2027)

The Director asked for the analog instrument the whole time ("isn't it supposed to be live with the music?"), in the new colours, with
space loops instead of Envato. The stream is postponed: he may bring a new mix or a dozen new tracks.

- **PERFORM offline:**
  - `tools/perform_bend.cjs` gives a steady character.
  - `tools/perform_music.cjs` is PERFORM played by a mix, using PERFORM's analyser settings, ear and knobs, plus the sound on
    the deflection.
  - `tools/perform_music_check.cjs` checks the analyser against Chromium's AnalyserNode: worst bin 0.0013 dB.
- **One-off assets:** `engine/assets/oneoff/hny-2027` holds the Spectrum NEW YEAR screens, the credits and the recipes
  (NOAA GOES, NASA SDO and EPIC). The bent files aren't in git: each is 120 to 160 MB, past GitHub's limit.
- **Flash finding:** the kick on bend 80 over the red Sun measured 6 to 7 saturated-red flashes a second. The Sun now gets
  bend 25, and the preview measures max 2.0. This is the Director's call under the warn-not-block policy.
- **Not reviewed:** nothing here is reviewed (Sophia), approved for air, or deployed.
- **Longer clips and normal sections** (Director, later the same day): each picture now runs 60 s with a slow zoom, and
  the glitch alternates with the clean picture (normal, kick, glitch).
  - The kick sections use at most half the glitch: a full swing flashed 4.5 to 5 a second.
  - The 2 min preview measures max 1.0 flashes/s.
  - Scripts: `engine/assets/oneoff/hny-2027/recipe/long_preview.py` and `kick_test.py`.
