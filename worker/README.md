# claude-clock Worker

The Cloudflare Worker behind `clock.bytesofpurpose.com`. Each Mac sends its Claude Code snapshot
here. The Worker keeps the latest one per Mac in D1, merges them, and serves the frames the
LaMetric clock polls. It is phase 2 of the design (cdk repo, `docs/design/lametric/design.md`,
sections 5.3, 5.4 and 6.4).

**Not deployed yet.** Nothing in this folder talks to Cloudflare until someone runs the deploy
steps below.

## API

| Method and path | Who calls it | Auth |
|---|---|---|
| `GET /v1/health` | The check script | None. Returns `{"ok": true}` and nothing else. It reads no data, because the time of the last snapshot would tell anyone when the owner was last active. |
| `POST /v1/ingest` | Each Mac's pusher | `Authorization: Bearer <that Mac's secret>`. A Mac can write only the row named by its own `host`. |
| `GET /v1/frames/claude`, `GET /v1/frames/quotes` | The clock's poll | `?token=<poll token>`. Answers are cached for 30 seconds. |
| `GET /v1/config`, `PUT /v1/config` | CLI, skill | Bearer secret |
| `POST /v1/messages` | CLI, skill, hooks, scripts | Bearer secret. Body `{text, icon?, ttl_seconds?}`. The message is the first frame of each poll until it expires (default 10 minutes, at most 24 hours). |

An unknown path gives 404, a wrong method 405, and bad auth 401 with no detail.

The rules match the Python side (`lametric/snapshot.py`, `lametric/frames.py`):

- Each limit window comes from the newest snapshot that has it. It is dropped once its reset time
  has passed.
- Tokens, work tokens, cost, sessions and waiting add up across Macs. Work tokens (tokens without
  cache reads) add up over the Macs that send them. When no Mac sends them, the clock shows total
  tokens instead.
- Hub comments and artifacts belong to the owner, not the Mac, because two Macs may see the same
  repos. Each comes from the newest fresh snapshot that has it, and they never add up.
- A Mac silent for more than 15 minutes is stale. Its sessions, state, today's numbers, comments
  and artifacts stop counting. When every Mac is stale, the clock shows one `idle` frame.
- The frames are usage first: `WAIT n` when a session waits, then today's work tokens (or `$cost`
  when the config says `today_as: "usd"`), then `<n> cmt` (comments today), then `<n> art`
  (artifacts in all). A limit window (`5h 85%`, `7d 90%`) shows, with the warning icon, only once
  its rounded percent reaches `warn_at` (80 by default). With none of these, the state is the only
  frame.
- The cron trigger (every 10 minutes) deletes expired messages and logs which Macs are stale.
  Staleness itself is worked out from each snapshot's time when it is read, not stored.
- The quotes app returns one placeholder frame for now (a TODO in `src/frames.ts`).

## Files

| File | What it is |
|---|---|
| `src/index.ts` | Router, auth, D1 reads and writes, cron handler |
| `src/merge.ts` | Checks a snapshot and merges all Macs (pure functions) |
| `src/frames.ts` | Builds the frames (pure functions, same texts as `lametric/frames.py`) |
| `migrations/0001_init.sql` | D1 tables: `snapshots`, `config`, `messages` |
| `test/` | Unit tests, with a fake D1 over Node's built-in SQLite that loads the real migration |
| `wrangler.toml` | Worker name, custom domain, D1 binding (placeholder ID), cron |

## Tests

Node 22.18 or later runs the TypeScript tests directly (no build step). Bare `node` on the
owner's Mac is v18, so put v22 first:

```sh
export PATH="$HOME/.nvm/versions/node/v22.22.3/bin:$PATH"
npm install        # in worker/
npm test           # node --test
npm run typecheck  # tsc --noEmit
```

## Secrets

Secrets are set with `wrangler secret put`. They are never written in this repo. The values live
in the Keychain (and the backup command, if set), and the repo names only the entry.

| Secret | What it holds |
|---|---|
| `MAC_SECRETS` | A JSON map of caller name to the hex SHA-256 of that caller's bearer secret, for example `{"<mac host>": "<sha256 hex>", "cli": "<sha256 hex>"}`. The key for a Mac must be the `host` its snapshot sends. Config and messages accept any caller in this map. |
| `POLL_TOKEN_SHA256` | The hex SHA-256 of the clock's poll token. The token itself goes in the LaMetric app's settings. |

The Worker stores only hashes, so a leaked secret setting does not reveal the secrets. To make
a hash without the value landing in shell history, pipe it from where it is kept:
`<your secret store's read command> | tr -d '\n' | shasum -a 256`. `make worker-secrets` does this for you.

Rotating a secret is one step: put a new hash, then give the caller its new secret.

## Deploy (built; not run yet)

The owner runs one script, which does every step in order and stops at the first problem:

```sh
scripts/worker-go-live.sh <path of the private-site checkout>
```

It makes the Cloudflare tokens in private-site and points this repo's `.env` at them
(`CF_TOKENS_ENV`). Then it runs the dry run (`make worker-plan`), asks, and deploys
(`make worker-apply`). Last, it makes the secrets (`make worker-secrets`). The deploy itself
lives in `lametric/worker_deploy.py`:

- The D1 database is found by name each run, so its id is never saved. It is made in the EU
  jurisdiction, which can only be set at creation. The real id goes only into
  `wrangler.deploy.toml`, which is generated and gitignored.
- The firewall rule in `firewall-rule.json` goes on the zone before the Worker answers anything.
- Wrangler is pinned in `lametric/worker_deploy.py` and run through `npx`, so the tests don't
  install it.
- One step stays by hand: a Cloudflare Access app for `clock.bytesofpurpose.com` with one Bypass
  policy. The dry run checks for it.

Why each guard exists, and what is accepted for now: `docs/design/delivery-options.md`, section
"Hosting for one person".
