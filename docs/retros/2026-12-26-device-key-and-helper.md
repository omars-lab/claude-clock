---
date: 2026-12-26
repo: claude-clock
session: workspace-secret-scan
branch: device/save-push
folded: no
---

## Snags
- `lametric/device.py` `find()`: the clock does not advertise over Bonjour on this network, so
  `device find` found nothing. A TLS handshake that looks for the maker's name in the certificate
  (`is_lametric`, `scan`) found it in seconds. Bonjour alone is not enough.
- `scripts/claude-clock-pusher`: launchd runs it without the `.env`, so a setting read only from
  the environment (the push URL) is never there. Every setting the pusher needs must have a
  Keychain or state-folder fallback.
- `lametric device save-key`: the password manager was logged out, so the save failed after the Keychain save.
  The Keychain-first order meant the clock still worked meanwhile.

## Worth copying
- The learn kit's page shapes (structure only, words from a fixed list) let a helper learn a site
  behind a login without sending its text or values. Planted fake keys never left the test page.
