# club66.tv security review (public pages), 5 December 2026

Scope:
- Every page served from `sur-crypto/club66tv`: `index.html`, `script.js`, `crew.html`, `privacy.html`,
  `terms.html`, `success.html`, the overlay and card pages, and the Are.na proxy function.
- Production was verified identical to the repository; tests ran against production where stated.

| # | Finding | Severity | Status | Evidence |
|---|---|---|---|---|
| S1 | **Reflected XSS** in `club66-artist-card.html`: the `venue` URL parameter was written as HTML, so a crafted club66.tv link ran script on the domain. | High | **Fixed and live** (`891b6e5` on `main`, deployed by Netlify) | Tested in production before (script ran, element injected) and after (shown as text, nothing runs) |
| S2 | **Stored XSS via feeds**: archive grid and viewer wrote feed titles, artists and image addresses as HTML. Are.na `source.title` is scraped from whatever page a block links to, so third parties control it. | High | **Fixed on review branch** `claude/security-archive-feeds` (`c32ad77`); not deployed | Tested locally with production code: a malicious feed injected an image handler before, nothing after; live feeds render identically (17 cards) |
| S3 | **Third-party HTML inserted as-is**: Are.na embed HTML went in with only size and style removed. Bandcamp embeds come through the public `api.allorigins.win` proxy, whose answer was inserted as HTML, so whoever runs that proxy could run script on club66.tv. | High (supply chain) | **Fixed on the same branch**: only an allowlisted player address is used, in an iframe we build | Tested: a `<script>` and a foreign iframe were injected before, nothing after; live embedly and Mixcloud players unchanged |
| S4 | **Unchecked link and media schemes**: a feed link could be `javascript:`, and Spotify/Apple player addresses were trusted on a substring match. | Medium | **Fixed on the same branch** (http/https only; host check) | Tested (no `javascript:` links after) |
| S5 | **No Content-Security-Policy** in production. Nothing limits injected script, and the site loads many third parties: Twitch, Mixcloud, embedly, Umami, Google Fonts, Are.na, Big Cartel, Instagram feed. | Medium | Open | Production headers checked: HSTS only. Adding a CSP needs a staged report-only phase to avoid breaking embeds. The same branch adds `nosniff` and `Referrer-Policy`, which change no behaviour. |
| S6 | **Crew page passcode in public source**: `crew.html` checks it in the browser, so it protects nothing. The Drive upload folder and Notion wiki addresses are readable in the public source. | Medium (information exposure) | Open, per your instruction to keep the resources until a replacement works | Observed. Whether those links are safe depends on Drive and Notion sharing settings, which can't be checked from here. The replacement (staff resources behind portal sign-in) is being built. |
| S7 | `target="_blank"` links without `rel=noopener` | Low | Fixed on the branch | Modern browsers default to noopener; fixed anyway |
| S8 | `privacy.html`, `terms.html`, `success.html` | — | No issue found | Static content; privacy only redirects to a fixed address |
| S9 | Viewport blocks zoom (`user-scalable=no`) | Accessibility, not security | Open | WCAG 1.4.4 |

**To deploy S2–S4 and S7:** merge `claude/security-archive-feeds` into `main` in `sur-crypto/club66tv`; Netlify redeploys
automatically. To roll back, use the previous deploy in Netlify. It wasn't pushed to `main` from here because the
instruction to deploy immediately covered the artist-card fix.
