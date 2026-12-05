# EX-01: legacy C66 Console and club66.tv audit

For: director. Addendum: Public Experience, Event Studio & C66 Console Audit V1, sections 02, 05, 09.
Discovery was read-only: no production change, no deploy, no write to either repository. No credential values appear here.

Evidence labels:
- **Observed:** read in source at the revision named.
- **Tested:** rendered and exercised locally from that source.
- **Inferred:** a conclusion drawn from the code but not confirmed.
- **Inaccessible:** could not be checked from here.

## 1. What was found, and where

| Item | Location and revision | Deployment | Evidence |
|---|---|---|---|
| Public site club66.tv | `sur-crypto/club66tv`, branch `main` (only branch), `7505f94` "Remove venue from live title", 2026-11-15 | Netlify (`netlify.toml`: static publish of the repo root, plus one function) | Observed, tested locally |
| **"C66 // NODE_01" crew page**: the only thing found that is named C66 and acts as a console | `club66tv/crew.html` (served at `/crew.html`) | Same Netlify site | Observed, tested |
| GoStream overlay launcher, "Club66 · GoStream Overlay URLs · 29 May 2026" | `club66-overlays/index.html`, `3261317`, 2026-05-28 | GitHub Pages or local files for GoStream (inferred) | Observed |
| Station overlays: starting soon, intermission, end, lower third, video frame, 6 artist cards | Byte-identical copies in both repositories | Served from club66.tv and this repository | Observed (compared with `cmp`) |
| Parameterised artist card `club66-artist-card.html?name=…&venue=…` | `club66tv` only | club66.tv | Observed, tested |
| `sur-crypto/surdam-console` (Next.js) | `a9278f3`, 2026-07-21 | Not checked | Observed: **not CLUB66**. It is a Surdam/Aequilibra/SSG business console with no CLUB66 or C66 references. |
| Live club66.tv as currently served | Cloudflare in front of the Netlify edge; Are.na proxy function answers 200 | Production | **Tested** 5 Dec: `script.js`, `style.css`, `club66-artist-card.html` and `sitemap.xml` are byte-identical to `7505f94`. `index.html` and `crew.html` differ only by Netlify's deploy-time rewrites (form wiring, `/privacy` and `/terms` clean URLs). Production = `7505f94`. |

**Open question for the director:** is the "C66 Console" you built the crew page above, or something else? Possibilities include a GoStream/OBS scene setup, a Notion workspace, or a tool outside these repositories. Code search across all `sur-crypto` repositories found nothing else. If it lives elsewhere, I need its location or access; nothing about it is assumed below.

## 2. Feature inventory

### club66.tv (observed in `index.html`, `script.js`, `style.css`; 4,306 lines)

| Function | How it works | Evidence |
|---|---|---|
| Archive grid | Merges the Are.na channel `club66-grid` (via a Netlify function proxy, 10-min cache), Mixcloud `club66tv` cloudcasts, an Instagram feed and the Big Cartel shop. Newest first, filters ALL / MUSIC / VISUAL / SHOP, accent-insensitive search, 2- or 4-column layout, item viewer with previous/next and embeds. | Observed; external feeds are empty offline |
| Live overlay "CLUB66 LIVE" | Twitch embed (channel `club66tv`) plus chat; a Mixcloud tab that links out to mixcloud.com/live/club66tv; theatre and fullscreen modes; a floating LIVE pill | Observed |
| Live detection | Twitch embed `ONLINE`/`OFFLINE` events, i.e. the provider's actual state, not the schedule | Observed (good; matches EX-07's intent for the Twitch surface) |
| Countdown | `updateCountdown()` is empty ("Date TBD — countdown paused"). Its date rule computes the **last Saturday, 4 PM PT**, with July/August overrides. The specs say **second-to-last Friday, 7 PM PT**. | Observed: rule conflicts with spec V2 |
| Email signup | Netlify Forms `signup` (sidebar) and `live-notify` (live overlay). No double opt-in, unsubscribe or delivery log in this code. | Observed; Netlify dashboard contents inaccessible |
| Consent | Cookie gate that blocks embeds until accepted, with a manage panel | Observed, tested |
| Analytics | Umami (cookieless page analytics) | Observed |
| Theme | Light/dark toggle stored in localStorage | Observed, tested |
| SEO | Canonical, Open Graph and Twitter tags (one site-wide image), sitemap with 3 URLs, robots | Observed; no per-event share previews |

### Crew page `crew.html` ("C66 // NODE_01")
- **Gate:** a passcode check in browser JavaScript. The passcode is in the public page source, so it is decoration, not access control. It protects nothing; the linked services have their own logins.
- **Behind the gate:** link cards to the Google Drive raw-upload folder, the Notion team wiki, Are.na grid control and Big Cartel admin. Also a clock, the viewer's public IP (via ipify) and static status lights ("GRID: ONLINE", "DRIVE: SYNC_PENDING"). The lights are hard-coded and report nothing real.
- **Missing:** no event management, titles, graphics control, artist operations or broadcast control.

Evidence: observed and tested.

### Overlays and cards (both repositories)
- Static HTML pages loaded into GoStream/OBS as browser sources. The six artist cards are hand-copied pages, one per artist.
- `club66-artist-card.html` generalises the card through URL parameters. Its date is hard-coded to 29 May 2026.

Evidence: observed.

## 3. Risks and technical debt

1. **Security (fix soon, small):**
   - `club66-artist-card.html` writes the `venue` URL parameter into the page as HTML. A crafted club66.tv link can run its own script on the club66.tv domain (reflected XSS). The fix is one line (`textContent`).
   - **Tested: present in production** (the served file is identical to the repository).
   - Not changed here, per the discovery rule. It needs your go-ahead, or a hand-off to whoever deploys club66.tv.
2. **Crew passcode:**
   - The crew page's passcode is public, and the Drive upload folder and Notion links are in the public source.
   - Whether those links are protected depends on each service's sharing settings. Those settings are inaccessible from here and should be checked.
3. **Schedule rule:** the site's show-date rule (last Saturday, 4 PM) contradicts the spec. If the countdown is re-enabled as written, it will show the wrong date.
4. **Duplicated overlays:** the same overlay files are kept in two repositories, and the cards are hand-made per artist. The engine now draws cards for any name.
5. **Hard-coded dates:** the artist card says 29 May 2026; the launcher page is dated 29 May 2026.
6. **Fragile front end:** the README documents z-index "god layers", "nuclear fixes" and Safari workarounds. Any change needs testing on mobile Safari in portrait and landscape.
7. **Accessibility:**
   - `user-scalable=no, maximum-scale=1.0` prevents zoom (fails WCAG 1.4.4).
   - Several controls are `div`/`span` elements with click handlers. Labels are sometimes present, but the keyboard behaviour is not checked.
   - A full axe pass needs the live feeds (planned once club66.tv is reachable).

## 4. Function by function against the new requirements

| Existing function | Overlaps with | Recommendation | Why |
|---|---|---|---|
| Public site shell, archive grid, filters, search, viewer | Public website (05, 07) | **Retain and extend** | Working, indexed, with its own identity. Add On Air/Programme states and approved credits from a read-only public API. Keep URLs. |
| Are.na as editorial CMS | Editorial entries (07) | **Retain** | It is the existing CMS; the addendum says extend rather than build a parallel CMS. Event and contributor data come from the platform API alongside it. |
| Twitch embed live detection, theatre/fullscreen, Mixcloud link-out | Public live state (05, 06) | **Extend** | Keep provider detection, and add engine-verified state with stale handling (EX-07). Concluded state and no autoplay surprises. |
| Countdown and date rule | Upcoming state (05) | **Migrate** | Replace the hard-coded rule with the approved programme from the platform API (one event record). |
| Netlify Forms signup / live-notify | Reminders (07, EX-08) | **Integrate** | Existing subscriber list. Add confirmed opt-in, unsubscribe and delivery log through the portal's mail service (Resend), importing the list only with your approval. |
| Umami | Audience measures (07) | **Retain** | Already privacy-conscious; add share/copy/outbound events. |
| Cookie/embed consent gate | Privacy | **Retain** | Keep; reuse for any new embeds. |
| Crew page link hub | Operations workspace | **Retire after replacement** | It has no functions of its own. The portal's staff area takes its role with real sign-in; keep the links there. Remove the false status lights. |
| GoStream overlay pages and per-artist cards | Event Studio, broadcast graphics (03, 04) | **Migrate** | The engine renders cards and slates natively. Their design becomes the "standard CLUB66 package" in Event Studio. Keep the pages online until the new path is accepted (rollback). |
| Parameterised artist card | Event Studio templates | **Retire** (after the XSS fix if it stays online) | Superseded by engine-drawn cards with live preview. |
| surdam-console | — | **Out of scope** | Not a CLUB66 tool. |

## 5. Integration plan (summary)

- **No second event database.** The portal's `event` and `programme_slot` tables become the one event record. They gain the fields in section 03: subtitle, series, edition, public slug, artwork, graphics package and approval state.
- **A read-only public API** (`/public/v1/…`) on the portal. It serves approved events, programme, credits, station state and archive links only, cached, with no private fields.
- **club66.tv reads that API.** The countdown, live/upcoming/concluded state and credits switch over in a staged change to the club66tv repository. That change needs your approval and access to the Netlify deploy. Rollback is the previous Netlify deploy.
- **Stable share URL:** proposed as `club66.tv/live/<date>`, with per-event Open Graph images. Resolving it server-side needs a Netlify function or an edge redirect to the portal for the metadata. To be confirmed against the existing site.

## 6. Access needed

1. The location of the C66 Console, if it is not `crew.html`.
2. Netlify: who deploys club66.tv, and whether Forms data may be exported for reminders.
3. Approval to fix the artist-card XSS on club66.tv.

## Screenshots

`shots/`: the site home at desktop and phone sizes, the crew gate and the overlays, rendered locally from `7505f94`. External feeds (Are.na, Mixcloud, Instagram, Twitch) are not reachable offline, so the grid is empty. That reflects the capture environment, not the production site.
