# Setup and upkeep effort for each way of getting Claude Code usage onto a LaMetric TIME (as of late 2026)

Research date: 2026-12-27. Reading only. No accounts were made, and nothing was sent to the clock or to any cloud.

This note is about **effort**, not money. The cost figures are in the sibling notes and in `docs/design/delivery-options.md`, and they are not repeated here.

How to read the source labels:
- **Fetched** means I opened the page in full on 2026-12-27, through a fetch tool that summarises the page. Quoted words from a fetched page are as the tool returned them. Where I could not be sure the words were the page's own, I paraphrased without quote marks.
- **Snippet** means I saw the claim only in a search summary.
- **Earlier note** means a sibling note in this folder fetched the page on 2026-12-27. I did not reopen it. The sibling note gives the detail.
- **Repo** means I read it from this repository's own code or docs.
- A page with no date of its own is given as "undated, fetched 2026-12-27".

How steps are counted, in every table below: **one step** is one command typed on a Mac, one form submitted on a website, one choice or one field filled in the LaMetric phone app, or one action in a cloud dashboard. A step that a script could do is still counted until the script exists. The counts are split into:
- once per owner (or once per service);
- once per Mac;
- once per clock;
- owner work for each new user.

Two people are scored:
- **(a) the owner.** They set it up once for themselves: one or two Macs, one clock. They already have a LaMetric account, a developer-site login, a device key saved on one Mac (the backlog says it was checked on 2026-12-26), an old indicator app with a push URL and token, and a Cloudflare account with a domain.
- **(b) a new user of a multi-user service.** They have their own Macs and their own clock, and start from nothing but a LaMetric account and Claude Code.

Every multi-user onboarding step below is **proposed**. The repo has no multi-user code yet (Repo: `worker/src/index.ts`, `docs/design/delivery-options.md`).

## What every option shares: accounts, Mac steps, and what the repo already has

### Takeaway
Every option needs the same three pieces on each Mac: the `lametric` CLI, the Claude Code hooks, and a launchd job. The first two exist, with a dry-run installer. The launchd job exists only as a template with no installer, so today it is four or so hand steps per Mac. Every option also needs the LaMetric phone app. Only DIY local push needs the developer site (to read the device key). Only the old indicator app paths need a developer-site app.

### Cited Findings
- Per-Mac install today is a clone, then `uv tool install --editable .`, then `python3 scripts/install-claude-hooks.py` as a dry run and again with `--apply`. The hooks and the status line call the bare `lametric` command. — Repo: `README.md`
- The hooks installer is not applied yet. It waits on the owner, because the Claude Code settings file is a link into another repo. — Repo: `docs/tasks/backlog.md`
- On a second Mac, the workspace settings already call `lametric`. Until the CLI is installed there, "its hooks fail quietly". — Repo: `docs/tasks/backlog.md`
- The launchd job is a **template**. "The installer replaces `__REPO__` … and `__HOME__` …, creates the log folder …, then copies this file to `~/Library/LaunchAgents/`." The job is `KeepAlive` and runs `scripts/claude-clock-pusher`. — Repo: `launchd/*.plist`
- The launcher runs `uv run lametric push --loop` from the repo. It needs Node 20 or later from nvm for ccusage, and logs `ev=pusher_no_node20` if Node is missing. — Repo: `scripts/claude-clock-pusher`
- I searched the repo's `.py`, `.sh`, `.md` files and the Makefile for `launchctl` or `LaunchAgents`, and found no installer for that template. The Makefile has no install target for it. — Repo: `Makefile`, grep run on 2026-12-27
- The device key and the old app's push token are kept in the Keychain and in the password manager. `lametric device save-key` and `lametric device save-push` check a copied value on the clock before saving it. — Repo: `CLAUDE.md`
- My Data (DIY) is LaMetric's stock app. It is installed from the Market and set up in the phone app, with no developer-portal app. The Market listing says the clock fetches "without the need for an intermediary server". — Earlier note: [LaMetric Market: My Data DIY](https://apps.lametric.com/apps/my_data_diy__with_no-code_possibilities_/8942) (undated); [dxos plugin-lametric README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md) (2026-08-19)
- LaMetric's own setup text for DIY poll has three steps: expose the data at a URL, install the app, then configure it with that URL and an update interval. It does not describe how to install the app or which screens the phone app shows. — Fetched: [LaMetric help: My Data DIY](https://help.lametric.com/support/solutions/articles/6000225467-my-data-di) (last modified 2024-11-01)
- "It doesn't appear possible to export, import, or share My Data DIY configuration." — Earlier note: [jtlog: No-code LaMetric CheerLights with MQTT](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/) (2023-10-21)
- DIY push needs My Data DIY 2.0.0 or later, and firmware 3.0.16 or later (2.3.7 or later on models made before 2022). — Earlier note: [ioBroker.lametric docs: My Data DIY](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md) (2024-09-06)
- A community user set up DIY polling of a static JSON file over two days (2023-03-23 to 2023-03-24). First "nothing appears on the Lametric Time", because the file was in a folder the server did not serve. Once it was moved, "Yes it works." A later post regenerated the file every 15 seconds from a timer. — Fetched: [openHAB community: LaMetric customized content with URL via My Data (DIY)](https://community.openhab.org/t/lametric-customized-content-with-url-via-my-data-diy-app/145493) (posts dated 2023-03-23 to 2023-03-26)
- LaMetric Support said hiding the DIY app when no data arrives is "Currently, this is not supported" (about 2023). — Earlier note: [LaMetric forum: New DIY app - MQTT problem](https://help.lametric.com/support/discussions/topics/6000068612)

### Inferences
- **Per-Mac baseline, today: 7 steps.** They are: clone, `uv tool install`, hooks dry run, hooks `--apply`, then the launchd job by hand (fill the template, make the log folder, copy it into LaunchAgents, load it with `launchctl`). A launchd installer with a dry run would bring this to **5 steps**. I estimate it at **2 to 4 hours** (the template and launcher exist; tests and a dry run are new). Every option uses this baseline, so it does not change the ranking. On the owner's first Mac the CLI is already installed, so only the hooks `--apply` and the 4 launchd steps are left: **5 steps**.
- **What stays running on each Mac in every option:** the launchd pusher or sender, while the Mac is awake. I found no source on launchd jobs during sleep. Presumably a sleeping Mac sends nothing, and the options differ only in how the clock behaves when that happens (see each section).
- **Silent failures common to all options:** a second Mac without the CLI fails quietly (backlog), and a launchd job without Node 20 loses only today's tokens, not the limits.
- **The DIY app keeps whatever it last received.** LaMetric says the app cannot hide itself when no data arrives. So every push option (LAN, MQTT, WebSocket) can show stale numbers that look current. The poll-through-Worker option is the exception, because the Worker itself turns a silent Mac into an `idle` frame (see the Worker section).
- **Typing on the phone is the main hand step for a new user.** DIY settings cannot be exported or shared, so every clock is set up by hand, field by field.

### Gaps
- No LaMetric source shows the DIY app's settings screens in the current phone app: the field order, whether a field can be pasted into, or input limits. The field names come only from ioBroker (2024) and jtlog (2023).
- No source says what the DIY app shows when a poll fails (an error frame, the last data, or a blank). Indicator poll apps back off exponentially on errors (earlier note: [LaMetric help: GitHub Followers app](https://help.lametric.com/support/solutions/articles/6000105072-creating-github-followers-app-for-lametric), 2020). Nothing says the same for DIY.
- I found no Apple source on whether a `KeepAlive` launchd agent runs during Power Nap or with the lid closed.

## LAN push through My Data (DIY)

### Takeaway
On the phone this is the easiest option: install DIY, pick Push mode, and type nothing. The code is not there yet. The CLI posts only to the old v1 indicator path with `X-Access-Token`, so the DIY path, Basic auth, the widget-id lookup and frame `index` are about half a day to a day of work. Upkeep risk: it covers one Mac at home only, it puts the full-device key on every Mac that pushes, and a stale screen looks current.

### Cited Findings
- DIY local push is `POST /api/v2/widget/update/com.lametric.diy.devwidget/<widget-id>` on 4343 (HTTPS, self-signed) or 8080, with Basic `dev:<device API key>`. "The widget ID differs per device", and is found through `GET /api/v2/device/apps`. — Earlier note: [lametric-relay device-notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md) (2026-09-18, hardware-tested)
- The app "must be set to Push mode in the LaMetric mobile app (unset, it answers ok and ignores the update)". "Every frame needs an explicit `index`." "A 2xx is not evidence anything rendered." The widget id "is not shown anywhere in LaMetric's apps or portal". — Earlier note: [dxos plugin-lametric README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md) (2026-08-19)
- The device API key is under Devices on developer.lametric.com, and the username is always `dev`. — Earlier note: [dxos README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md)
- `push_frames` posts to the saved push URL with `X-Access-Token`. The push URL check accepts only `/api/v1/dev/widget/update/com.lametric.<id>/<version>`. — Repo: `lametric/device.py`
- The CLI already has `lametric apps` (`GET /api/v2/device/apps`) and `lametric device find` (Bonjour search). The device key is already saved and checked. — Repo: `lametric/cli.py`, `docs/tasks/backlog.md`
- Neither frame builder sets `index`. Two Macs pushing to one widget overwrite each other. A laptop away from home stops updating the clock. — Repo: `docs/design/delivery-options.md`, `docs/tasks/backlog.md`
- The clock's address came from the LAN. "A DHCP reservation in the router would keep the address fixed." — Repo: `docs/tasks/backlog.md`
- The device key uses the same `Basic dev:<key>` header as notifications, the app list and device state, so it controls the whole device API, not one app. This is the design doc's reading of LaMetric's auth page. — Repo: `docs/design/delivery-options.md`, citing [LaMetric docs: Device authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-authorization.html) (undated)

### Inferences
- **Accounts:** a LaMetric account, plus a developer-site login to read the device key. No card. No cloud.
- **Owner steps from today: 2 once, 2 on the clock, and the 5 baseline steps on the Mac (9 in all; 6 once a launchd installer exists).**
  - On the phone: (1) install My Data (DIY) from the Market; (2) set Push mode.
  - Once: (3) find and save the widget id (a new command; the `apps` call exists); (4) look at the clock's screen to confirm, because a 2xx proves nothing.
  - On the Mac: the baseline hooks `--apply` and the launchd job.
  - The device key is already saved. On a fresh setup add three more steps: log in to the developer site, copy the device key, run `save-key`.
  - **Characters typed on the phone: none.**
- **A second Mac** would need its own copy of the full-device key. That widens what a stolen laptop exposes, and the two Macs would still overwrite each other. In practice this option is **one Mac**.
- **What must stay running:** that Mac, awake, on the home network.
- **Upkeep:**
  - The clock's DHCP address can change. `device find` exists, but the launchd job uses the saved address.
  - The DIY path and auth are documented only by third-party code. LaMetric could change them in an app update.
  - Push needs minimum DIY and firmware versions.
  - **How failure shows:** when the Mac sleeps or leaves home, the clock keeps the last frames. The only hint is the reset countdown, which stops moving.
- **Work left: 4 to 8 hours.** That covers the v2 path and Basic auth in `push_frames`, saving the widget id, `index` on every frame in both builders, tests, and one check on the real screen. The launchd installer adds 2 to 4 hours.
- **For a new user (self-install, no service):** this is the same path, about **10 steps**, counted with a launchd installer: install `uv`, install the CLI, the hooks, the launchd installer, `device find`, a developer-site login with the key copy, `save-key`, saving the widget id, and two phone steps. It is the simplest self-install, but it is limited to one Mac at home.

### Gaps
- Which token the DIY app shows for push (the device key or a separate one) is unsettled. A 401 on the first request would settle it.
- Whether one clock can hold two DIY widgets (one for usage, one for quotes) is untested.

## LAN push through the old indicator app

### Takeaway
For the owner, this has the fewest steps, because the code exists: the copy button, `save-push` and the v1 pusher. It rests on one unknown: whether a years-old app still takes the legacy v1 local path on current firmware. For a new user it is **not available**, because the developer site no longer makes new Local Push apps.

### Cited Findings
- On developer.lametric.com, a new indicator app's Local Push type only says "Please use My Data (DIY) app". — Repo: `docs/design/delivery-options.md` (seen first-hand in the logged-in portal; no public source)
- "LaMetric does not permit a custom indicator app to be pushed to locally." The project does not say whether an app made years ago still takes the v1 path. — Earlier note: [dxos LaMetric design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md) (2026-08-19)
- LaMetric's guide still documents `https://<ip>:4343/api/v1/dev/widget/update/com.lametric.<id>/<version>` with `X-Access-Token`, values from the "Published V1" tab. — Earlier note: [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html) (undated)
- The helper's "Copy for the clock" button copies the push URL and token to the clipboard. `lametric device save-push` checks both by showing one frame, then saves them and clears the clipboard. The step left is "the owner presses it on the real app page and runs `lametric device save-push`, then the pusher's launchd job goes in." — Repo: `docs/tasks/backlog.md`, `CLAUDE.md`
- The helper is installed once in Firefox, from a local server that `make userscript` starts. The two repo files disagree on whether the plugin version it needs is merged. The Makefile says that version "merged on the marketplace's main on 2026-12-27". The backlog says the branches are unmerged and gives a worktree to run from until they merge. — Repo: `Makefile`, `docs/tasks/backlog.md`

### Inferences
- **Accounts:** a LaMetric account and a developer-site login (both held). No card.
- **Owner steps from today: 3 once, 0 to 1 on the clock, and the 5 baseline steps on the Mac (8 or 9 in all; 4 or 5 once a launchd installer exists).**
  - Once: (1) start the helper and open the app page; (2) press "Copy for the clock"; (3) run `lametric device save-push`, which proves the path on screen.
  - On the clock: possibly one phone step, if the private app is not already in the clock's rotation.
  - On the Mac: the baseline hooks `--apply` and the launchd job.
  - Without the helper, the URL and token can be copied from the page by hand.
  - **Characters typed on the phone: none.**
- **What must stay running:** one Mac, awake, at home.
- **Upkeep:**
  - The path is legacy and closed to new apps, so a firmware or portal change could end it with no notice.
  - The token can update only this one app, a smaller exposure than the device key.
  - It presumably fails the same way as DIY push: the last frames freeze on screen. The source on this is about the DIY app, not indicator apps.
- **Work left:** 0 hours of code if `save-push` shows the frame. Then 2 to 4 hours for the launchd installer. If the frame does not show, this option is dead and the DIY section applies.
- **New user: not available.** New apps cannot get Local Push. Sharing the owner's app would mean sharing its token.

### Gaps
- No 2025 or 2026 source shows a legacy indicator app's v1 local push working on current firmware. The `save-push` check is the test.

## LaMetric cloud push

### Takeaway
It is easy to set up if it still works: the same token, a different host, and the Mac can be anywhere. Nobody has recorded a successful POST in 2025 or 2026. A user saw delays of up to 3 minutes in 2021, and one token updates the app for everyone. So the owner can try it in under an hour, but nothing should depend on it. **Not available to new users.**

### Cited Findings
- The cloud endpoint still answered an `OPTIONS` probe in August 2026 (405, allowing POST). No successful POST is recorded. — Earlier note: [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md)
- "It appears that at some point in time Lametric dropped support and usage of their cloud mode." — Earlier note: [Apprise wiki: Notify_lametric](https://github.com/caronc/apprise/wiki/Notify_lametric) (last edited 2026-01-10)
- A cloud push "can take 3 minutes" (2021). — Earlier note: [Home Assistant community](https://community.home-assistant.io/t/lametric-time-local-push-instead-of-cloud-push/285226)
- The launchd pusher builds the push URL from the saved widget path and the clock's saved LAN address. `device.py` has a LAN-host check (`is_lan_host`) and a redirect guard. — Repo: `CLAUDE.md`, `lametric/device.py`

### Inferences
- **Accounts:** a LaMetric account and a developer-site login. No card, no cloud of our own.
- **Owner steps: 3 once, 0 to 1 on the clock, and the 5 baseline steps on the Mac,** the same as the old app, plus a small code change so the pusher can target the cloud host instead of the LAN address. I estimate that at **1 to 2 hours**, with a test.
- **What must stay running:** one Mac, awake, anywhere with internet. LaMetric's cloud carries the rest.
- **Upkeep:** an undocumented service with no stated commitment. How a failure shows is unknown: LaMetric may accept the POST and drop it, and the screen freezes. Two Macs still overwrite each other.
- **New user: not available.** The path has no user id, so one token reaches every install of the app. That is an inference no source confirms.

### Gaps
- Whether a cloud POST is still delivered in late 2026, and how fast.

## The clock polls our Cloudflare Worker: single user (the owner)

### Takeaway
The steps are the most moving parts of the single-user options: a cloud deploy, a secret per Mac and a URL typed on the phone. It is also the easiest to **keep running**: two Macs merge, a laptop away from home still counts, the device key never leaves the LAN, and a silent Mac turns into an `idle` frame instead of frozen numbers. Two to three days of work are left: the Mac sender, a deploy script, a launchd installer and small fixes. The deploy itself is about 8 hand steps, or 2 to 3 with a script.

### Cited Findings
- The Worker "is not deployed yet". The README's deploy steps:
  1. `wrangler d1 create`, with the id put in `.env`, not in `wrangler.toml`;
  2. write the id into an uncommitted copy of `wrangler.toml`;
  3. `d1 migrations apply --remote`;
  4. `wrangler secret put MAC_SECRETS` and `POLL_TOKEN_SHA256`;
  5. add a Cloudflare Access application with a Bypass policy, because "the zone's wildcard Access app gates every new name";
  6. `wrangler deploy`, where the custom domain creates the DNS record;
  7. `curl` the health and poll paths.

  It adds: "Wrangler is not a dependency yet … Add it, pinned, with the deploy script." — Repo: `worker/README.md`
- Hashes are made by piping from the password manager, for example `<secret store read command> | tr -d '\n' | shasum -a 256`. "Rotating a secret is one step: put a new hash, then give the caller its new secret." `MAC_SECRETS` is one JSON map for all callers. — Repo: `worker/README.md`
- `wrangler.toml` holds a placeholder D1 id, a custom-domain route, `workers_dev = false` and a 10-minute cron. — Repo: `worker/wrangler.toml`
- `package.json` has only TypeScript and type packages as dev dependencies, with no wrangler. — Repo: `worker/package.json`
- Deploy is waiting on "the Cloudflare token setup … and a D1 database". — Repo: `docs/tasks/backlog.md`
- Wrangler's flow: create the project, log in through the browser on first use, then `npx wrangler deploy`. — Fetched: [Cloudflare Workers get started](https://developers.cloudflare.com/workers/get-started/guide/) (updated 2026-11-13)
- `wrangler d1 create` asks whether to add the binding to the Wrangler config for you, and you confirm. The page applies a schema with `wrangler d1 execute --remote --file`. — Fetched: [Cloudflare D1 get started](https://developers.cloudflare.com/d1/get-started/) (updated 2026-12-08)
- "A Mac silent for more than 15 minutes is stale … When every Mac is stale, the clock shows one `idle` frame." — Repo: `worker/README.md`
- No Mac-to-Worker sender exists. — Repo: `docs/design/delivery-options.md`, `docs/tasks/backlog.md`
- DIY HTTP Poll is shown with URL, interval (15 s in the example), and username and password fields. — Earlier note: [ioBroker.lametric docs](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md) (2024-09-06)
- Workers Free fails closed with Error 1027 for the rest of the UTC day after 100,000 requests. — Earlier note: [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
- Cloudflare's students page says "no credit card required". That is a separate program. I found no statement for the plain Free plan. — Snippet: [Cloudflare for Students](https://www.cloudflare.com/students/)

### Inferences
- **Accounts:** Cloudflare (held, with a domain) and LaMetric. No developer-site app is needed with DIY poll. Whether Cloudflare Free asks for a card is unsourced (see Gaps). It does not matter for the owner, who already has an account.
- **Cloud steps once, by hand, from the README: about 8.**
  1. Make the API token or run `wrangler login`.
  2. Create D1, and decline wrangler's offer to write the id into the committed config.
  3. Put the id in `.env`.
  4. Write the id into an uncommitted config copy.
  5. Apply the migrations.
  6. Put both secrets, after making each hash from the password manager.
  7. Add the Access bypass in the dashboard.
  8. Deploy, then curl.

  A deploy script with a dry run, following the repo's rule that settings live in a file and a script applies them, could cut this to **2 to 3 steps**: the token once, the dashboard Access bypass (unless the script also drives the Access API), and one script run. The Access step exists only because this zone has a wildcard Access app. A `workers.dev` name would skip it, but the config turns `workers.dev` off on purpose, because the clock's URL must never move.
- **Per Mac: 2 steps on top of the 5 baseline steps (7 in all).** The baseline's launchd job runs the sender.
  1. Make a bearer secret and store it in the Keychain and the password manager.
  2. Add its hash to `MAC_SECRETS`. The whole map is re-put each time, which is a deploy-side step.
- **Per clock: about 5 phone steps.** Install DIY, choose HTTP Poll, type the URL, set the interval, choose the predefined format. Plus one check that frames show. The URL is about `8 + host + 18 + 7 + token` characters: `https://`, the custom host, `/v1/frames/claude`, `?token=`, and a 22 to 43 character token. With a short host that is **about 75 to 105 characters, case-sensitive, typed on a phone**. Sending the URL to the phone and pasting it would cut the errors, if the field accepts a paste (unsourced). If the username and password fields exist, the token could go there instead, as two short fields.
- **What must stay running:** nothing at home but the clock. Each Mac sends while awake. Cloudflare runs the Worker and the cron.
- **Upkeep, and how failure shows:**
  - Rotating a token means putting a new hash, then retyping the URL on the phone. A Mac secret is one re-put of the map.
  - When a Mac is asleep or away, its numbers age out after 15 minutes and the other Mac carries on.
  - When every Mac is quiet, the clock shows `idle`. This is the one option where staleness **shows on screen**.
  - If the Worker or Cloudflare is down, what the DIY app shows is unknown.
  - The Free plan's daily cap is not reached by one person.
  - Wrangler and the compatibility date need an occasional bump. That is ordinary upkeep, with no fixed cycle found.
- **Work left: about 2 to 3 days.**
  - Mac-to-Worker sender: hash the snapshot without `ts`, send on change, heartbeat, bearer from the Keychain, `ev=` logs, tests. About 1 day.
  - Deploy script with pinned wrangler, dry run, secrets piped from the password manager, and a health check. 0.5 to 1 day, plus the Cloudflare token the backlog waits on.
  - `index` on frames, dropping or re-keying the 30-second cache, and Basic auth on the poll as well as `?token=`. 2 to 3 hours.
  - The launchd installer. 2 to 4 hours, shared with every option.
- **Alternative clock route: a private poll indicator app.** It takes about 4 portal steps (create, Poll type, URL and frequency, publish private, then confirm the email that arrives within about 2 minutes). Then about 2 phone steps (switch the store filter to private, install). It needs no long URL typed on the phone, if the URL carries no per-user token. For one person the token can sit in the app's URL in the portal, which is typed on a computer. This trades phone typing for portal steps. The backlog says the helper's plan runner has been checked only on a made-up copy of the site, not on the real one (Repo: `docs/tasks/backlog.md`).

### Gaps
- Whether a plain Cloudflare Free signup asks for a card in late 2026 was not found in a primary source.
- Whether DIY poll's URL field accepts a paste, and its length limit.
- What the DIY app shows when the poll URL errors or times out.

## The clock polls our Cloudflare Worker: multi-user, onboarding a new user

### Takeaway
For a new user this is the shortest path that works away from home and with two Macs: about **10 to 13 steps and no cloud account**, only GitHub (for sign-in) and LaMetric. One long paste on the phone cannot be avoided. On the owner's side it is the most code of the poll options, about **1.5 to 3 weeks**: tenant isolation, a devices table, device-code sign-in, packaging the CLI for people who do not clone the repo, and moving to Workers Paid with a rate limit and a spend alert.

### Cited Findings
- The Worker is single-tenant in five places. The snapshot query has no filter, the frames cache key leaves out the token, `config` is one row, rows key on `host`, and all Mac secrets sit in one map that "config and messages accept any caller in". — Repo: `docs/design/delivery-options.md`; `worker/src/index.ts`
- The proposed onboarding has five steps:
  1. `lametric login` runs GitHub's device flow;
  2. the user approves on a phone at `github.com/login/device`;
  3. the Worker mints a per-Mac token and keeps only its hash;
  4. each later Mac repeats the sign-in and joins the same tenant;
  5. the CLI asks for a read-only poll token, which the user pastes into the LaMetric app. That is "the one copy-and-paste step that cannot be avoided".

  — Earlier note: `security_multiuser_prior_art.md`
- GitHub's device flow defaults to a 15-minute expiry, handles `authorization_pending` and `slow_down`, and allows "50 submissions in an hour per application". It must be switched on in the app's settings. — Earlier note: [GitHub Docs: device flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- Anthropic offers no sign-in that also reads Pro or Max usage. — Earlier note: `security_multiuser_prior_art.md`
- The CLI is installed today with `uv tool install --editable` from a clone, and every session's hooks run it from that checkout. — Repo: `CLAUDE.md`

### Inferences
- **New user's accounts:** GitHub and LaMetric. That neither asks for a card is my assumption; I did not check it. No Cloudflare, AWS or broker account. No developer-site login, because poll needs no device key.
- **New user's steps (proposed):**
  - Per Mac, **about 6**: install `uv`; install the CLI from a package or git URL; `lametric login`, then type the short code on the phone and approve (counted as 2); the hooks installer with `--apply`; the launchd installer.
  - Per clock, **about 5 to 6**: run a command that prints or sends the clock URL; then on the phone install DIY, choose HTTP Poll, paste the URL, set the interval, choose the format.
  - **Total for one Mac and one clock: about 12. For two Macs: about 18.**
  - A first-time user might need 20 to 30 minutes. That is my estimate, not measured.
- **Owner work per new user: none.** Sign-in is self-service. This is what sets it apart from hosted MQTT.
- **What the new user must keep running:** nothing but their Macs. Nothing at home besides the clock.
- **Upkeep for the user:** almost none. A lost Mac is revoked by one command (proposed). A new clock means a new paste. Failure shows as `idle` when their Macs go quiet.
- **Upkeep for the owner:**
  - Patch and deploy one Worker.
  - Watch the spend alert.
  - Rotate the HMAC server key, if used.
  - The GitHub OAuth app's device-flow limit (50 code entries an hour per app) could slow a launch day.
  - Workers Paid needs a payment method. That is an inference: a paid plan bills a card.
- **Work left beyond the single-user list:**
  - Tenant id on every table and query, with a device id instead of `host`. 1 to 2 days.
  - A devices table with HMAC'd tokens, a register endpoint, GitHub device flow in the CLI, and list and revoke commands. 2 to 4 days.
  - A CLI that installs without a clone, a hooks installer that works from the package, and onboarding docs with a published field list. 1 to 2 days.
  - Workers Paid, a rate limit keyed on the token prefix, and a spend alert. 2 to 4 hours.
  - **About 1.5 to 3 weeks, counted with testing and review.**
- **Which clock route for many users:**
  - DIY poll means the user pastes a per-user URL, with no store review. LaMetric does not let DIY settings be shared.
  - A public Market poll app with a per-user text option could replace the URL with a shorter token field. Whether the portal offers that is unchecked, and Market review criteria are unknown.

### Gaps
- Whether a public poll indicator app can hold a per-user secret option on today's portal.
- Whether LaMetric has any deep link that fills in an app's settings, which would remove the paste. No source was found.

## Polling on AWS Lambda or another serverless host

### Takeaway
On the clock and phone it is the same as the Cloudflare poll. On the owner's side it is harder everywhere: a new account, a storage port (2 to 4 days), its own deploy tooling, and free-plan cliffs that are worse than Cloudflare's daily reset. AWS's own FAQ now says the Free plan lasts at most 6 months, after which the account is suspended, and erased 90 days later unless it is upgraded.

### Cited Findings
- "A payment method isn't required to sign up for most new customers" (AWS may still ask for one to check identity). The Free plan lasts at most 6 months or until credits run out, and "you cannot extend your Free plan beyond 6 months". At the end, "AWS suspends your account", keeps the data for 90 days, and "if you don't upgrade your account within 90 days, AWS will permanently erase your AWS account and all its content." — Fetched: [AWS Free Tier FAQs](https://aws.amazon.com/free/faqs/) (undated, fetched 2026-12-27)
- **Conflict:** the design doc and the hosting note give some AWS free allowances as "first 12 months". A search summary also said some AWS pages give credits a 12-month expiry from account creation. — Repo: `docs/design/delivery-options.md`; Snippet, URL not confirmed: the search returned several AWS FAQ pages, for example [AWS Free Tier FAQs](https://aws.amazon.com/free/free-tier-faqs/), without tying the claim to one.
- A port to Lambda keeps `merge.ts`, `frames.ts` and the auth helpers. It rewrites the handler signature, all storage calls, the cron (EventBridge) and the cache. Vercel and Netlify keep most of the router but change storage and cron. Supabase changes the D1 calls to Postgres. — Earlier note: `serverless_poll_hosting.md` (Key question 5)
- Vercel "can pause a Hobby team" over its limits, and a paused team "doesn't resume on its own". Supabase pauses free projects "after 1 week of inactivity". Deno Deploy "will be sunset in April 2027". Render's free Postgres expires after 30 days. — Earlier note: [Vercel fair use](https://vercel.com/docs/limits/fair-use-guidelines) (2026-12-15); [Supabase pricing](https://supabase.com/pricing); [Deno Deploy pricing](https://deno.com/deploy/pricing); [Render free tier](https://render.com/docs/free)

### Inferences
- **Which AWS limit to plan on:** the fetched FAQ states the 6-month Free plan and the suspension explicitly, so plan on it. The 12-month figures may describe the older free tier for accounts made before the change. The FAQ is undated, so this is a reading, not a fact.
- **Owner accounts:** AWS. A card is probably not needed at signup, but AWS may ask for one. The account turns into a paid one, or is suspended, within 6 months. Other hosts need their own accounts: Vercel, Netlify, Supabase or Google.
- **Owner steps once: about 10 to 12.**
  1. Sign up and verify the account.
  2. Set up MFA.
  3. Set up CLI credentials.
  4. Install the deploy tool (SAM, CDK or Terraform).
  5. Create the table.
  6. Create the function and its URL.
  7. Store the secrets in Parameter Store or Secrets Manager.
  8. Schedule the cron.
  9. Deploy.
  10. Check.

  An infrastructure-as-code template plus one script could cut the later steps to 1. The account steps stay manual.
- **Per Mac and per clock:** the same as the Cloudflare poll (7 per Mac, counting the baseline, and about 5 per clock). The poll URL is a vendor host, usually longer than a custom domain unless one is mapped, which adds DNS steps.
- **What must stay running:** nothing at home.
- **Upkeep:**
  - The 6-month Free plan ends in suspension, so a hobby setup must be upgraded deliberately or it stops, and is then erased.
  - Each other host has its own cliff: a Vercel pause that needs a manual restore, a Supabase idle pause, the Deno shutdown.
  - Node runtime versions on Lambda are retired over time. That is general knowledge, not sourced here.
  - Failure shows as on Cloudflare, because the Worker code's `idle` rule ports with `merge.ts`.
- **Work left:** the Cloudflare single-user list, plus **2 to 4 days** for the port and its deploy template. For multi-user, the same tenant work on top.
- **New user:** the same steps as the Cloudflare multi-user path, because the host is invisible to them. It ranks the same for them and worse for the owner.

### Gaps
- The current AWS signup flow was not walked through. The FAQ's "most new customers" leaves open who is asked for a card.

## Hosted MQTT (HiveMQ Cloud, EMQX Serverless, AWS IoT Core)

### Takeaway
It is a medium setup for the owner, harder for a new user, and it does not fix the two-Mac merge. HiveMQ and EMQX free tiers reportedly need no card, and EMQX's default spend limit of 0 hides the payment step. Each needs console steps for credentials and topic rules, a Mac publisher that does not exist (about 1 day), and **4 or 5 MQTT fields typed on the phone**. Whether the clock even has a username field is unknown. AWS IoT Core expects X.509 client certificates, so the clock would need a custom authorizer, and that makes it the hardest.

### Cited Findings
- The search summary says HiveMQ's pricing page lists Serverless as free with no credit card required, with no uptime SLA, on AWS only. — Snippet, URL not confirmed: the search listed [HiveMQ fully managed pricing](https://www.hivemq.com/pricing/fully-managed/) among others, without tying the claim to one page.
- HiveMQ's quick start covers the **Starter** trial, not Serverless:
  - Sign up with email, GitHub, Google or LinkedIn.
  - Create a broker, giving contact, billing and payment details for the 15-day trial.
  - Make credentials in the broker's **Access Management** tab with **Add Credentials**, with roles for permissions.
  - TLS only, on 8883, with WebSocket on 8884.
  - A REST API and API keys exist, but the page does not say they can create credentials.

  — Fetched: [HiveMQ Cloud quick start](https://docs.hivemq.com/hivemq-cloud/quick-start-guide.html) (undated, fetched 2026-12-27)
- On HiveMQ Serverless, each credential can hold one permission, so the Macs (publish) and the clock (subscribe) need separate credentials. — Earlier note: [HiveMQ blog](https://www.hivemq.com/blog/hivemq-cloud-serverless-vs-starter-mqtt-iot-or-iiot) (2026-02-27)
- EMQX Serverless setup:
  - New Deployment, then Serverless.
  - The spend limit defaults to `0`, and a payment-method button appears only when it is raised above 0.
  - Name it and press Deploy.
  - 8883 (MQTTS) and 8084 (WSS) are on by default.
  - **Before connecting**, add a username and password under Access Control, then Authentication.
  - Download the CA certificate from the Overview page if clients verify it.
  - The sidebar lists a "Serverless Deployment API", whose endpoints I did not read.

  — Fetched: [EMQX Cloud: Create a Serverless deployment](https://docs.emqx.com/en/cloud/latest/create/serverless.html) (undated, fetched 2026-12-27)
- The search summary says EMQX's try page states that Serverless needs no credit card. — Snippet, URL not confirmed: [EMQX try page](https://emqx.com/en/try)
- EMQX authorization is a blacklist by default, so isolation needs a deny-all `#` rule. The one-click whitelist "is not supported on Serverless deployments". — Earlier note: [EMQX Cloud default authorization](https://docs.emqx.com/en/cloud/latest/deployments/default_authz.html)
- AWS IoT Core's quick connect takes "15-20 minutes". It creates a thing, downloads a connection kit with "the thing's certificate files", a policy and a script, and runs an SDK sample on the device. — Fetched: [AWS IoT Core quick connect](https://docs.aws.amazon.com/iot/latest/developerguide/iot-quick-start.html) (undated, fetched 2026-12-27)
- AWS IoT MQTT on 8883 needs an X.509 client certificate. Username and password needs a custom (Lambda) authorizer. — Earlier note: [AWS IoT protocols](https://docs.aws.amazon.com/iot/latest/developerguide/protocols.html)
- The DIY MQTT screen shows Host, Port, "Use TLS", Topic and Data Format, and no username or password. A forum user stayed "not_connected" until the port was set. — Earlier note: [jtlog](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/) (2023-10-21); [LaMetric forum: MQTT Support](https://help.lametric.com/support/discussions/topics/6000019648)
- In DIY no-code mode, `{#topic}` and `{#topic.key}` read a given MQTT topic, and maths such as `{apower * 0.15}` is allowed. No-code mode offers only Data and Goal frames, with at most 10 conditional icons. — Earlier note: [LaMetric help: no-code capabilities](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-) (2025-01-17); [jtlog](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/)

### Inferences
- **Owner accounts:** a broker vendor (HiveMQ or EMQX, with no card reported, from snippets) and LaMetric. AWS IoT Core needs an AWS account (see the 6-month Free plan above).
- **Owner steps once, on EMQX: about 6 to 7.** Sign up, verify the email, create the deployment, add a Mac credential, add the deny-all rule, add the per-topic rule, and download the CA if needed. On HiveMQ: about 5, plus two credentials, because of the one-permission rule.
- **Per Mac:** 1 step on top of the 5 baseline steps (store the broker credential in the Keychain). The baseline's launchd job runs the publisher.
- **Per clock:** about 6 phone steps. Install DIY, choose MQTT Channel, then type the host, the port (8883), the TLS switch, the topic, and the format. The host is a vendor-assigned name, and the topic should be a secret of 22 or more random characters. That is **about 50 to 90 characters typed**, plus fields whose existence is unknown (username, password).
- **The merge problem:**
  - Two Macs publishing one frames payload to one topic overwrite each other.
  - The no-code `{#topic.key}` syntax and maths might let the clock add two Macs' topics together. That is untested, and it would give up the predefined frames and the art.
  - Otherwise a server has to merge, which brings back a Worker and removes the reason for MQTT.
- **What must stay running:** the broker (the vendor's), and each Mac's publisher. Nothing at home besides the clock.
- **Upkeep, and how failure shows:**
  - The clock's reconnect behaviour is undocumented.
  - A retained message, or simply the last one, stays on screen when the Macs stop, because the DIY app cannot hide itself. So **stale data shows silently**, unless the Mac's frames carry an age that the clock cannot compute itself.
  - The free tiers have caps (on connections, session minutes and traffic), and HiveMQ Serverless has no SLA.
  - Credentials rotate in the console.
- **Work left:** a Mac publisher (an MQTT client library, TLS, reconnect, heartbeat, tests), about **1 day**. A broker-setup script, if the vendor API allows one, 0.5 day. A merge design, 1 to 2 days or unknown. The clock check first: 1 to 2 hours in the phone app.
- **New user (multi-user service):** the user's steps are about the same as poll, but with **4 or 5 MQTT fields instead of one URL**. The owner must also make credentials for each user. On HiveMQ that means console clicks per user, unless the REST API can do it (unconfirmed). On EMQX it depends on the unread Serverless API. **AWS IoT Core** needs a certificate per device, or a custom authorizer the owner builds, so it ranks hardest.

### Gaps
- Whether HiveMQ's or EMQX's Serverless APIs can create credentials and ACL rules. This decides whether onboarding needs the owner by hand.
- Whether the DIY MQTT screen has username, password or client-id fields, and whether it checks certificates.
- The HiveMQ and EMQX "no credit card" claims rest on search snippets.

## Self-hosted Mosquitto on the Mac

### Takeaway
It needs no cloud account, but it is the most fragile setup to keep running. The broker lives on one Mac, so the clock stops when that Mac sleeps or leaves home, which is the same failure as LAN push, with more parts. Mosquitto 2.x refuses anonymous clients once a LAN listener is set. Since no source shows a username field on the clock, the likely config is `allow_anonymous true` on the LAN, or TLS and password work that the clock may not support.

### Cited Findings
- Homebrew's formula is at 2.1.4. `brew services start mosquitto` starts it now and at login. The config is `etc/mosquitto/mosquitto.conf` under the Homebrew prefix. — Fetched: [Homebrew formula: mosquitto](https://formulae.brew.sh/formula/mosquitto) (undated, fetched 2026-12-27)
- With no listener configured, Mosquitto 2.0 binds to loopback only. Once a listener is configured, `allow_anonymous` defaults to false. To let LAN devices in, add `listener 1883`, and either `password_file` with `acl_file`, a plugin, or `allow_anonymous true`, which the page advises only when unauthenticated clients are really needed. — Fetched: [Mosquitto: migrating to 2.0](https://mosquitto.org/documentation/migrating-to-2-0/) (undated, fetched 2026-12-27)
- Mosquitto `pattern` lines with `%u` give per-user topics. TLS needs `certfile` and `keyfile`. — Earlier note: [mosquitto.conf(5)](https://mosquitto.org/man/mosquitto-conf-5.html)
- A broker on a Mac "works only while that Mac is awake". — Repo: `docs/design/delivery-options.md`

### Inferences
- **Accounts:** none beyond LaMetric. No card.
- **Owner steps: 5 once, 6 on the clock, and 6 per Mac (about 17 with one Mac).**
  - On the broker Mac, once (5): `brew install mosquitto`, edit the config (a listener plus an auth choice), `brew services start`, allow the macOS firewall prompt (an inference: a new listener usually triggers it), and reserve the Mac's LAN address in the router so the clock's host field stays right.
  - On the phone (6): install DIY, MQTT Channel, host (the Mac's LAN address), port, topic, format.
  - Per Mac (6): the 5 baseline steps plus the publisher's config. The baseline's launchd job runs the publisher.
- **What must stay running:** the broker Mac, **awake and at home**, and every publishing Mac. If the broker Mac is a laptop, the clock stops whenever it leaves, even if the other Mac is at home.
- **Upkeep:** `brew upgrade` brings broker updates, and a major version may change the defaults, as 2.0 did. The Mac's address can change. With `allow_anonymous true`, any device on the LAN can publish to the clock's topic. It fails the same way as any push: the screen freezes silently.
- **Work left:** the same Mac publisher as hosted MQTT (about 1 day), plus a config file and a setup script with a dry run (2 to 4 hours). The merge problem is unchanged.
- **New user:** not a service. Each user would run their own broker. Counted with a launchd installer, that is about 16 steps for one Mac and one clock: install `uv`, the CLI, the hooks and launchd (4), the broker (5), the publisher config (1), and the phone (6). Each extra Mac adds about 5. It needs Homebrew and comfort with editing config files.

### Gaps
- Whether the DIY MQTT host field accepts a `.local` Bonjour name, which would remove the address reservation.
- Whether the clock's TLS client accepts a self-signed certificate.

## WebSocket on a Durable Object

### Takeaway
It costs as much effort as the Cloudflare poll, plus 1 to 3 days for the Durable Object and its socket handling, and it waits on an unverified clock mode (does DIY WebSocket accept `wss://` with a secret path?). Durable Objects with SQLite now run on Workers Free, so the owner needs no plan change. On the phone it is a few fewer fields than poll (no interval), but the URL is just as long.

### Cited Findings
- "Durable Objects are available both on Workers Free and Workers Paid plans". On Free, "Only Durable Objects with SQLite storage backend are available". Free daily limits: 100,000 requests, 13,000 GB-s, 5 million rows read, 100,000 rows written. They reset at 00:00 UTC. — Fetched: [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/) (updated 2026-12-23)
- With the Hibernation API (paraphrased from the tool's summary):
  - The object calls `this.ctx.acceptWebSocket(server)`, not `ws.accept()`, because `ws.accept()` prevents hibernation.
  - It defines `webSocketMessage` and `webSocketClose`.
  - The runtime answers pings itself without waking the object.
  - In-memory state is reset on hibernation, and the constructor runs again on the next event.
  - `serializeAttachment` keeps up to 16,384 bytes per connection, but attachments are lost when either side closes the connection.
  - Config: a `durable_objects.bindings` entry and a `[[migrations]]` block with `new_sqlite_classes`.

  — Fetched: [Durable Objects: WebSockets best practices](https://developers.cloudflare.com/durable-objects/best-practices/websockets/) (updated 2026-12-22)
- The DIY WebSocket mode is described only as "connects to an external system via web sockets". No source shows its URL form or whether it accepts `wss://`. — Earlier note: [LaMetric help](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-)
- The router, auth and D1 SQL carry over almost whole into a Durable Object, whose SQLite runs the same migration. — Earlier note: `serverless_poll_hosting.md`

### Inferences
- **Accounts:** the same as the Cloudflare poll. No plan change for one user.
- **Owner steps:** the same deploy as the Cloudflare poll, about 8 by hand or 2 to 3 with the script. The Durable Object migration rides in the same deploy. Per Mac: the same 7, counting the baseline. Per clock: about 4 phone steps (install DIY, WebSocket, URL, format), with a `wss://` URL of about the same length as the poll URL.
- **What must stay running:** nothing at home. The clock holds an open socket.
- **Upkeep, and how failure shows:**
  - When the socket drops, recovery depends on the clock's undocumented reconnect. If it never reconnects, the last frames stay on screen **silently**, because the app cannot hide.
  - The Worker can still send an `idle` frame when Macs go quiet, but only over a live socket. So the screen can go stale silently in a way the poll cannot.
  - The `serializeAttachment` limit of 16 KB a connection could hold the merged snapshot between Mac sends, without a storage write. But it is lost whenever the clock's socket closes, so a storage copy is still needed for a reconnect. This bears on the design doc's open question about the write per send.
- **Work left:** the Cloudflare single-user list, plus a Durable Object class with SQLite, socket accept and close, a send on each Mac ingest, an alarm in place of the cron, and tests. That is **1 to 3 days**, after a **1 to 2 hour** clock check that could rule it out.
- **New user:** the same steps as the poll path. One phone field fewer, the same paste. It ranks just behind the poll, because it is conditional on the clock check.

### Gaps
- Every clock-side fact: `wss://` support, certificate checks, reconnect, and whether the app sends anything after connecting.

## Ranked: easiest to hardest, for the owner and for a new user

### Takeaway
For the owner, today, the old indicator app's LAN push is the least effort, because its code already exists, if its v1 path still works. DIY LAN push takes about as many hand steps but needs 4 to 8 hours of code, and is the safe fallback. Both cover one Mac at home only. The Cloudflare Worker poll costs about 2 to 3 days more, but it is the easiest to keep running and the only option where a silent Mac shows up on screen. For a new user of a multi-user service, the Worker poll is clearly the easiest: no cloud account, no owner work per user, and one paste on the phone. Hosted MQTT adds fields, owner work per user, and a merge problem. AWS IoT Core and the old LaMetric paths are not workable for new users.

### Cited Findings
- The step counts and work sizes below come from the sections above, which cite their sources. The ranking itself is my judgement, so every line in the tables is an inference.

### Inferences

**Owner, setting it up once for themselves.** These are steps from today's state, counted with the launchd installer still missing, as 4 hand steps per Mac. "Per Mac" is the 5 baseline steps left on a Mac that already has the CLI, plus the option's own steps. "2 Macs" means it really supports two Macs and a laptop away from home. **The rank weighs total effort to get it working and to keep it working.** That means work left in the repo plus hand steps, then upkeep risk. A path with no commitment from LaMetric and known delays (cloud push) ranks below a path with more setup but little upkeep (the Worker poll). Rank 1 is also unproven, but one command on the clock proves it or rules it out.

| Rank | Option | Manual steps (once / per Mac / per clock) | Work left in the repo | 2 Macs | Stays running | Failure shows? | Why here |
|---|---|---|---|---|---|---|---|
| 1 | LAN push, old indicator app | 3 / 5 / 0 to 1 | 0 h code if v1 still renders; 2 to 4 h launchd installer | No | One Mac, awake, at home | No: frames freeze (presumed) | No code left and nothing typed on the phone. One `save-push` run proves or kills the legacy path. |
| 2 | LAN push, My Data (DIY) | 2 / 5 / 2 | 4 to 8 h (v2 path, Basic auth, widget id, `index`) + 2 to 4 h installer | No | One Mac, awake, at home | No: frames freeze | Supported path and nothing typed on the phone. Puts the full-device key on the Mac. |
| 3 | Clock polls the Cloudflare Worker | 8 (2 to 3 with a script) / 7 / 5 to 6 | 2 to 3 days (sender, deploy script, installer, small fixes) | Yes | Nothing at home; Macs when awake | Yes: `idle` frame after 15 min | Most steps at setup, least upkeep. About 75 to 105 characters typed on the phone, once. |
| 4 | LaMetric cloud push | 3 / 5 / 0 to 1 | 1 to 2 h | No (overwrite) | One Mac, anywhere | Unknown (presumed frozen frames) | As easy as rank 1 if alive. No 2025 or 2026 proof it delivers, and delays of up to 3 minutes. |
| 5 | WebSocket on a Durable Object | 8 (2 to 3) / 7 / 4 | Rank 3's work + 1 to 3 days, after a 1 to 2 h clock check | Yes | Nothing at home | Partly: silent if the socket dies | Rank 3 plus more code, gated on an undocumented clock mode. |
| 6 | Hosted MQTT (EMQX or HiveMQ) | 6 to 7 / 6 / 6 | About 1 day publisher + 1 to 2 days merge, or unknown | Only with a merge step | Vendor broker; Macs | No: last message stays | Console setup, 4 or 5 phone fields, unknown credential fields, and no merge. |
| 7 | Mosquitto on the Mac | 5 / 6 / 6 | About 1 day publisher + 2 to 4 h config script | Only with a merge step | Broker Mac awake and at home | No | No account, but the most parts and the worst failure mode (one Mac carries the clock). |
| 8 | Polling on AWS Lambda (or Vercel, Netlify, Supabase) | 10 to 12 / 7 / 5 to 6 | Rank 3's work + 2 to 4 days port | Yes | Nothing at home | Yes (`idle` rule ports) | Same clock side as rank 3, more account and port work, and a free plan that ends in suspension within 6 months. |
| 9 | AWS IoT Core | 12+ / 6+ / 6 | Publisher + custom authorizer, several days | Only with a merge step | Vendor broker; authorizer | No | Certificate-first auth the clock cannot present. Needs an auth service we would own. |

**A new user of a multi-user service, end to end.** These steps are counted with a launchd installer, because the service path is proposed and would ship one. Each Mac is about 6 steps: install `uv`, install the CLI, sign in (2), hooks, launchd. "Owner work per user" is what the owner must do by hand for each signup. The rank weighs user steps first, then owner work per user, then whether the path is proven.

| Rank | Option | User accounts (card?) | User steps (1 Mac + 1 clock / each extra Mac) | Owner work per user | Phone typing | Why here |
|---|---|---|---|---|---|---|
| 1 | Clock polls the Cloudflare Worker (multi-user) | GitHub, LaMetric (no card assumed) | About 12 / about 6 | None (self-service sign-in) | One pasted URL, about 75 to 105 characters | Fewest steps that work with two Macs and away from home. 1.5 to 3 weeks of owner code first. |
| 2 | WebSocket on a Durable Object (multi-user) | GitHub, LaMetric | About 11 / about 6 | None | One pasted `wss://` URL | Same as rank 1, one field fewer. Only if the clock check passes. |
| 3 | Polling on another serverless host (multi-user) | GitHub, LaMetric | About 12 / about 6 | None | One pasted URL, often a longer vendor host | Same for the user as rank 1. Worse for the owner (port, free-plan cliffs). |
| 4 | Self-install LAN push, DIY (no service) | LaMetric plus a developer-site login (no card assumed) | About 10 / not supported | None | None | Simplest for one Mac at home. Fails for two Macs or a laptop, and the user copies the full-device key. |
| 5 | Hosted MQTT service (EMQX or HiveMQ) | GitHub, LaMetric | About 13 / about 6 | Credentials and topic rules per user, unless the vendor API can do it (unconfirmed) | Host, port, TLS, topic: about 50 to 90 characters over 4 or 5 fields | More phone fields, owner work per user, credential fields unknown, and merge unsolved. |
| 6 | Self-hosted Mosquitto per user | LaMetric (no card assumed) | About 16 / about 5 | None (not a service) | Host, port, topic | Each user runs and patches a broker on a Mac that must stay awake at home. |
| 7 | AWS IoT Core service | LaMetric; certificates per device | Many: a certificate per device | A certificate or authorizer per device | Fields the clock may not have | The clock cannot present a client certificate. |
| n/a | LAN push, old indicator app | — | — | — | — | New Local Push apps are closed. |
| n/a | LaMetric cloud push | — | — | — | — | One token reaches every install. Not per user. |

**What would move the ranking:**
- If `save-push` renders on the clock, rank 1 holds for the owner. If not, DIY push takes its place.
- If DIY poll has working username and password fields, the long phone URL shrinks to a short URL and a short token, which helps both poll ranks.
- If DIY WebSocket accepts `wss://` and reconnects, rank 5 for the owner and rank 2 for a new user become real options. If not, they drop out.
- If the DIY MQTT screen has a username field, and a vendor API can make credentials, hosted MQTT for new users improves, but the merge problem remains.
- A launchd installer (2 to 4 hours) cuts 3 steps per Mac from every option, so it is the cheapest effort win across the board.

### Gaps
- None of the step counts or hour sizes was measured. They are counted from docs and code, and estimated. A timed run of the owner's own setup would calibrate them.
- The DIY phone screens, paste support and field limits are unsourced. Typing effort is given as a character count, not minutes.
