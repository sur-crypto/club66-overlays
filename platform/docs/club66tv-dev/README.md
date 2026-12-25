# club66.tv changes in development (not pushed, not deployed)

The Director asked for these to stay in development, with no publication to club66.tv (20 December 2026). They live
only as a local branch of `sur-crypto/club66tv` in the engineering workspace, and as these patch files, because pushing
any branch to that repository can start a Netlify build.

| Patch | What |
|---|---|
| `0001-…` | Terms 03A, first draft (superseded by 0002's text) |
| `0002-…` | Terms 03A, the reviewed final text; warning before the live picture (CONTINUE / AUDIO ONLY / MORE INFO); audio-only mode that stops every moving visual on the page |
| `0003-…` | Privacy notice: what the artist portal holds, storage and 30-day logs, new 02B broadcast and archive, providers, deletion on request (draft for legal review) |
| `0004-…` | Photosensitivity: fixes from the final review |
| `0005-…` | Privacy 04: sign in with Google |

Base for 0001–0005: `sur-crypto/club66tv` branch `claude/mixcloud-start-2959` (commit `8b3a68b`). To apply in a
checkout of that branch: `git am <path to this folder>/000[1-5]-*.patch`.

`0006-…` stands alone, on the site as it is now (`main` at `765fb65`, V0.66.083 with the shop): the shop's
"BUY ON BIG CARTEL" button printed a bare ↗ (U+2197), which an iPhone draws as the blue arrow emoji; it now uses
the site's own line arrow (`externalArrow()`), as Share, Listen and every other external link do. Local branch
`claude/shop-buy-arrow`; apply on `main` with `git am <path>/0006-*.patch`.
**Merged and deployed 22 Dec on the Director's go-ahead**: PR #43, squash commit `4ac5ef8` on `main`, with the shop
browser test updated to the new text (it expected the ↗ character); every check passed (regression, browser,
Netlify preview), and the live club66.tv `script.js` carries the line arrow.

Release needs: legal sign-off on 03A, the warning text and the privacy notice; the Director's go to merge and deploy;
and, before the privacy text goes live, the whole-broadcast recording rule switched on (ARCHIVE_PROGRAMME_DAYS=30 in
`platform/infra/gcp/bootstrap.sh`, SYNC_ARCHIVE_PROGRAMME_DAYS=30 for the portal) and the portal update deployed.
