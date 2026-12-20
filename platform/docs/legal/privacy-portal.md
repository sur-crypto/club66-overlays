# Privacy: what the artist portal holds, and what club66.tv/privacy says

20 December 2026. Engineering: Adrian Laurent. **A draft for the Director and counsel, not legal advice.**
Sources: a read-only inventory of the portal code (schema `platform/db/*.sql`, `platform/sync/club66_sync/*.py`,
engine archive tools), every point checked against the code at the commit this file lands in. Production may differ where
noted as uncertain.

## 1. Where the public notice is wrong today

| club66.tv/privacy says | What the portal does |
|---|---|
| 01: "We collect email addresses (and any message content you send)" | Also stage name, city, links, genres, set length and format, availability and notes, tracklists, uploaded audio, video and artwork, live picture and sound, and the artist's time zone (filled in by the browser, not shown on the form). A musician can enter a **third person's** name and email (their VJ), whom staff may then email. |
| 02: "We do not maintain physical logs" | The server's access log (system journal) records each visitor's IP address and the page requested. Sign-in and confirmation secrets were in it too; removed today (section 4). How long the journal keeps it is not set in our setup. |
| 04: "limited data … with service providers solely to operate the Site" | Also: Resend sends every email (staff alerts carry the artist's email, city, format, VJ details and availability); Google Cloud stores everything (us-west1); the broadcast goes to Twitch and Mixcloud Live; with the artist's permission and staff release, a set, its tracklist, genres and artwork go to Mixcloud. |
| 05: "You may request … deletion of your data at any time" | The portal has no delete or export function. Only a sign-out removes anything (the session). Withdrawing a signup or unsubscribing keeps the record. A request can be met, but only by hand in the database and buckets, and published Mixcloud uploads must be removed on Mixcloud. |
| (nothing) | Stage names are public by design: on air, in the public event API and lineup once an event is published, on posters and Mixcloud. |

The green room also tells live artists: "Without the first [archive permission], your set is not kept." The engine
records **the whole broadcast** into one private file when the operator turns the archive on; only the per-set copies
respect the permission. Sets of artists who said no are inside the full recording, which is kept in the private archive
bucket with no deletion date. Decision 1 below.

## 2. What the portal holds (summary)

| Who | Data | Why | Where |
|---|---|---|---|
| Artists and VJs | Email, stage name, city, links, genres, format, set length, availability, notes, time zone, tracklist; VJ reel link and tools | Booking, running the show, publishing with permission | Postgres on the portal server; nightly backups to a private bucket |
| Artists and VJs | Uploaded audio, video, artwork (as uploaded: embedded tags and photo data are not removed) | Playing and, with permission, publishing the set | Private Google Cloud bucket; approved sets copied to the engine server |
| Live artists | Picture and sound sent to the studio | The broadcast | Live on Twitch and Mixcloud Live; recorded when the archive is on (above) |
| Artists | Permissions given (rights, archive, publish) with dates | Proof of permission | Postgres |
| A musician's VJ | Name and email entered by someone else | Inviting them | Postgres; invitation email via Resend |
| Interest list, audience list | Email, consent wording and date, optional time zone | Telling them when signup opens or a show starts | Postgres; emails via Resend |
| Audience list imported from club66.tv forms | Email, entered as confirmed without a fresh confirmation email | Show reminders | Postgres |
| Staff | Email, name, roles, who did what | Accountability | Postgres |
| Everyone | IP address | Rate limits (memory only, gone on restart); server access log (journal) | Portal server |
| Everyone | Two cookies: `c66_csrf` (form safety, 24 h) and `c66_s` (sign-in: 30 days artists, 12 h staff) | Security and sign-in | Browser |

No analytics, no advertising, no other cookies on the portal. Nothing is sold.

## 3. Proposed text for club66.tv/privacy (draft, in the page's own style)

Replace 01 and add a portal section; keep the rest, corrected where marked.

> **01 / COLLECTION** — On club66.tv we collect email addresses (and any message you send) for event access, updates
> and direct communication. If you perform or send visuals, our artist portal (sync.club66.tv) also collects what you
> give us to book and present your set: stage name, city, links, genres, format, availability, notes, tracklist, the
> files you upload, and your time zone (from your browser, so we can show you times in yours). If you name a VJ, we
> store their name and email to invite them. We do not request sensitive personal information.
>
> **02 / STORAGE** — Stored with Google Cloud in the United States (Oregon), encrypted. Our server keeps a technical
> access log (IP address and page) for security for [N] days.
>
> **02B / BROADCAST + ARCHIVE** — Live sets are broadcast publicly on Twitch and Mixcloud Live, with your stage name
> on screen. [Decision 1: either "We keep a private recording of the whole broadcast for [N] days to make set copies
> for artists who allowed it, then delete it" or "We keep a private recording of the whole broadcast."] A copy of your
> own set is kept only if you allowed it, and published (for example on Mixcloud, with your name, tracklist, genres and
> artwork) only if you allowed it and we released it.
>
> **04 / DISCLOSURE** — We do not sell, trade, or rent your personal information. Service providers that handle it to
> run CLUB66: Google Cloud (hosting), Resend (email), Twitch and Mixcloud (broadcast and, with your permission,
> publishing). Your stage name is public when you play: on air, in our published lineup and on event posters.
>
> **05 / RIGHTS** — You may request access, correction, or deletion of your data at any time by contacting us; we
> reply within [N] days. Deleting removes your signup, files and permissions from the portal; a set already published
> on Mixcloud is removed there too. Unsubscribe links are provided in all transmissions.

## 4. Fixed today in the portal

- **Secrets out of the access log.** Sign-in, email-confirmation and unsubscribe links carry a one-time secret in the
  address, and the server wrote every address to the journal. The portal now writes `[token]` instead, and drops staff
  search terms (which can be names or emails). Checked on a real server: the secret appears 0 times in the log.
  Takes effect at the next portal update (`app.RedactSecrets`, test `test_access_log_never_keeps_one_time_link_secrets`).
- **Lineup poster not reachable early.** The signup link's preview image (`/join/<date>/share.jpg`, a guessable address)
  served the event flyer for any event, and a flyer can be the lineup poster with confirmed artists' names. It now
  shows the flyer only while signup is open or once the event is published; otherwise the plain CLUB66 card
  (test in `test_flyer_upload_replace_and_public_use`).
- **Terms and Privacy linked** under the Sign up button and in every page footer.

## 5. Decisions for the Director (with counsel)

1. **The full broadcast recording.** Recommended: keep the promise artists were given. Delete the whole-programme
   recording once the per-set copies are made and checked, with a fixed limit (for example 30 days after the show).
   Applies to TWO YEARS: its recording, if the archive was on, holds sets of artists who said no. Nothing is deleted
   without your written go. The alternative is to change the green-room sentence to say the whole broadcast is kept.
2. **Retention periods** for: signups and files of past shows; unused sign-in links and expired sessions (engineering
   suggests 30 days, no downside); the access log; backups. Until set, everything is kept indefinitely.
3. **Deletion and export on request:** a staff tool, or a written by-hand procedure. Either needs Mixcloud removal included.
4. **Staff alert emails** carry the artist's full details through Resend. Recommended: a short alert with a link to the
   signup on the portal instead.
5. **Imported audience list** (from club66.tv forms) was entered as confirmed without a new confirmation email. Counsel
   to confirm the original club66.tv form wording covers show reminders.
6. **Twitch and Mixcloud Live** may keep their own recording of the stream (Twitch "store past broadcasts"; check the
   Mixcloud Live setting). If on, declined sets are kept there too, outside our control.

## Uncertain (not visible in the repository)

Production may differ from this snapshot; the journal's retention on the portal server; whether Resend tracks opens or
clicks and how long it keeps mail; whether the archive was on for TWO YEARS; whether the lineup poster was used as a
flyer before publication.
