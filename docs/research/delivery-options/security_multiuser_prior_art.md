# Security, multi-user design and prior art for a Claude Code usage clock service (as of 2026-12-27)

Scope: one person with 1 or 2 Macs today, growing to 100 to 10k users, each with their own LaMetric
TIME and Macs. This file covers the threats per transport, how a user's token reaches a poll
endpoint, how Macs sign in and pair, what data is sensitive, abuse and cost at scale, and prior art.
Local code is cited by path. "Fetched" means the page itself was read. "Snippet" means only a
search-result summary was seen.

Local code read:
- `worker/README.md` (the Worker API and its secrets)
- `worker/src/index.ts` (auth, cache, D1)
- `worker/src/merge.ts` (the snapshot shape)
- `CLAUDE.md` (repo rules: no Admin API, no undocumented endpoints)

## Threats and controls per transport option (LAN push, cloud push, clock polls a serverless endpoint, MQTT, WebSocket)

### Takeaway
LAN push keeps everything on the home network, and its only secret is the device API key, which must never leave the LAN. The poll option is the only one that both scales to many users and fits a custom LaMetric indicator app with a public URL. MQTT and WebSocket are documented only for LaMetric's own "My Data DIY" app, and no source shows them with credentials or TLS. No fetched source documents a cloud push mode for indicator apps; only two LaMetric pages were read on this, and cloud push was not searched for directly.

### Cited Findings
- **Modes offered for indicator apps.** LaMetric's help article lists two communication types, Poll ("LaMetric will update data from the server") and Local Push ("Works in local network only"). The article was modified 2020-09-11 (fetched). — [LaMetric: Indicator app](https://help.lametric.com/support/solutions/articles/6000011972-indicator-app)
- **The push access token is a header.** After you save a push app you get a "local push URL, access token and data format". The example sends the token as the header `X-Access-Token` (fetched). — [LaMetric docs: First indicator app](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- **Poll is the documented choice for auth.** The docs say to use Poll when data "requires authentication or additional user parameters" (seen in a snippet that quotes the docs page). — [LaMetric docs: First indicator app](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- **Device API authentication.** The header is `Authorization: Basic Base64(dev:<api_key>)`. The only port shown is HTTPS on 4343, and the Python example passes `verify=False`. The page does not say "self-signed", and it does not mention port 8080 (fetched). — [LaMetric docs: Device authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-authorization.html)
- **Where the device API key comes from.** It can be read in the mobile app (2022+ devices only), on the developer portal, or through the Cloud API. A key made in the app "stays on the LaMetric device and works offline. It is not synced to the Cloud" (fetched). — [LaMetric docs: Device authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-authorization.html)
- **Many device endpoints share one auth scheme.** The device apps, notifications, state and stream endpoints all use the same `Basic dev:<device API key>` header (seen with `gh search code`). One device key therefore controls the whole device API, not only the display. — [lametric/Documentation repo](https://github.com/lametric/Documentation/tree/master/reference-docs)
- **A third-party project uses plain HTTP.** Its README says "LaMetric local API uses HTTP (not HTTPS) on your local network" and tests with `http://LAMETRIC_IP:8080/api/v2/device` (fetched README). — [LaMetric-Flight-Radar-App](https://github.com/loughlincodes/LaMetric-Flight-Radar-App)
- **MQTT and WebSocket exist, but only in the My Data DIY app.** LaMetric's "New communication methods" article lists HTTP Poll, HTTP Push, MQTT Channel (connect to an external broker and subscribe to a topic), MQTT Discovery (Home Assistant) and WebSocket. It says nothing about authentication. Modified 2025-01-17 (fetched). — [LaMetric: New communication methods](https://help.lametric.com/support/solutions/articles/6000268373)
- **The DIY app's MQTT screen.** A LaMetric guide says the screen asks only for a host and port (snippet only, not fetched). — [LaMetric: My Data DIY MQTT Discovery](https://help.lametric.com/support/solutions/articles/6000276820-my-data-diy-mqtt-discovery-home-assistant-protocol-)
- **MQTT Discovery limits.** A forum reply says Discovery needs app v2.0.9 or later and only LaMetric TIME devices made from 2022 (snippet only). — [LaMetric forum](https://lametric.freshdesk.com/support/discussions/topics/6000069654)
- **The OWASP risks that map onto these options.** API2:2023 Broken Authentication (tokens stolen or impersonated). API4:2023 Unrestricted Resource Consumption (requests that exhaust compute or paid services, which causes denial of service or higher costs; paraphrased). API8:2023 Security Misconfiguration. API9:2023 Improper Inventory Management (debug endpoints, old API versions) (fetched). — [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10)

### Inferences
- **LAN push from the Mac.**
  - Threats: the device key is a full-device credential, because the same key drives notifications, apps and state. If it is sent off the LAN, through a relay, a log or a tunnel, anyone who reaches the clock can take it over. `verify=False` on 4343 allows a man-in-the-middle attack on the LAN. The push token for the indicator widget is a second secret.
  - Controls: keep the device key in the Keychain (the repo already does this, per `CLAUDE.md`). Never route 4343 or 8080 through a port-forward, tunnel or relay. Pin the clock's certificate on first use instead of `verify=False`.
  - Why it does not scale: it needs the Mac and the clock on the same LAN, so it fails when a laptop leaves home.
- **Clock polls a serverless endpoint.**
  - Threats: the poll token is a bearer secret held in LaMetric's cloud and app settings. If it travels in the query string, it lands in access logs. A leaked token shows the victim's usage, but the attacker cannot write anything.
  - Controls: read-only scope for the poll token, store only its hash (done today), rotate it, rate-limit per token, and return a generic 401.
  - This is the only option where the clock pulls with no inbound path to the home network.
- **MQTT and WebSocket.**
  - Only the My Data DIY app shows them, so the frames must fit that app's format, not your own app's.
  - No source shows username/password or TLS fields. A public broker topic would then be readable by anyone who guesses the topic name. Treat that as a gap to check on the device, not a reason to pick MQTT.
  - For 10k users, a broker also means per-user ACLs and a long-lived connection per clock. That is more moving parts than a stateless poll.
- **Cloud push.** No fetched source shows a cloud push URL that works for indicator apps today. Treat it as unavailable until it is checked in the developer portal.
- **The current Worker** (`worker/src/index.ts`) already covers API2 well: hashed secrets, constant-time compare, a generic 401, and fail-closed on a bad secret setting. Its gaps for multi-user use are in the abuse question below.

### Gaps
- Whether the LaMetric TIME's certificate on 4343 is self-signed or signed by a LaMetric CA. The docs only show `verify=False`.
- Whether firmware in late 2026 still serves plain HTTP on 8080. The only source is a third-party README.
- Whether My Data DIY's MQTT or WebSocket settings offer username, password or TLS. Check on the device.
- Whether any LaMetric cloud push endpoint exists for custom indicator apps in 2026. Check in the logged-in developer portal.

## Public LaMetric poll app: how each user passes their own token, URL query versus header, and mitigations

### Takeaway
LaMetric's public docs do not say how a poll app sends user settings or credentials. Third-party poll backends show two patterns: settings arrive as URL query parameters, and at least one app receives user credentials in an `Authorization: Basic` header. A per-user token should therefore go in a header-based auth field if the developer portal offers one, not in `?token=` as today. LaMetric's own OAuth2 docs describe calling LaMetric's API, not how a poll app authenticates to your service.

### Cited Findings
- **Basic credentials in a header, options in the query.** lametric-robinhood's poll route throws "Invalid login." when `req.headers.authorization` is missing. It base64-decodes the header into username and password, and reads the user's display choices from `req.query.display`. Its README says "The LaMetric Time polls the Google Cloud Run service every minute." Last push 2021-03-21 (fetched with `gh api`). — [torreyleonard/lametric-robinhood Poll.ts](https://github.com/torreyleonard/lametric-robinhood/blob/master/src/routes/Poll.ts)
- **Settings read from the query string.** LoL-LaMetric (last push 2017-11-26) reads `req.query.region` and `req.query.name` (`gh search code`). — [dolanmiu/LoL-LaMetric](https://github.com/dolanmiu/LoL-LaMetric)
- lametric-octopus (last push 2026-12-26) reads `c.req.query('location')` and `c.req.query('cheapest')`, and wraps its `/lametric` route in a cache (`gh search code`). — [MattieTK/lametric-octopus](https://github.com/MattieTK/lametric-octopus)
- **LaMetric's OAuth2 is for LaMetric's own API.** The flow is an authorize URL with client id, redirect URI, scope and state, then a code-for-token exchange (snippet of the docs page). — [LaMetric docs: OAuth2 Authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/cloud-authorization.html)
- LaMetric support said API v2 calls use the header "Authorization: Bearer xyz". The token response showed `expires_in` 7200 and scopes "basic devices_read devices_write". The thread is about 10 years old (fetched). — [LaMetric forum: API v2 Bearer](https://help.lametric.com/support/discussions/topics/6000038885)
- Another LaMetric support thread says the redirect URI must match on both sides, and "you should always request offline access" (about 11 years old, fetched). — [LaMetric forum: OAuth redirect](https://help.lametric.com/support/discussions/topics/6000033241)
- **What the current Worker does.** The poll token arrives in `?token=`. Only its SHA-256 is stored, as `POLL_TOKEN_SHA256`, and the check is constant-time (`pollTokenOk`, lines 114 to 122). — `worker/src/index.ts`
- **Header keys suit rate limiting.** Cloudflare lists "API keys in `Authorization` headers" and "specific query parameters" as good rate-limit keys (fetched). — [Cloudflare: Rate limiting binding](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)

### Inferences
- **What the Robinhood code suggests.** LaMetric's poll app form probably has a "Basic" style auth option. Its username and password fields would reach your endpoint as `Authorization: Basic`. This is inferred from one app's code, not from LaMetric docs.
  - If the option exists, put the user's poll token in it, for example username = a tenant id and password = the token.
  - The query string would then carry only non-secret settings, such as which frames to show or tokens versus USD.
- **Why the query string is worse.** It appears in Cloudflare logs, in Workers Logs if the URL is logged, in any proxy's access log, and in LaMetric's own cloud request logs. A header avoids most of those places.
  - Today's `log()` helper never logs the URL, which is good. But Workers request logs or Logpush could still record it.
- **Mitigations whichever way the token travels.**
  - Make tokens of 128 bits or more, randomly generated.
  - Store only the hash, keyed by its first bytes for lookup, or as `HMAC(server_key, token)` so a database leak cannot be brute-forced offline.
  - Give each token one scope (read the frames of one user) and no write rights.
  - Allow two tokens per user during rotation (old and new), and revoke one by deleting its row.
- **A tenant field for one user at a time.** A per-user "poll token" field can be a LaMetric "user parameter" (text field). That works with no OAuth server.
  - LaMetric's OAuth2 option would only matter if your service ran its own OAuth server and LaMetric's app form let you point to it. No source shows that.

### Gaps
- No LaMetric doc names the auth options on the poll app form (None, Basic, OAuth2), the parameter types, or how they are encoded on the poll request. This can only be checked in the logged-in developer portal at developer.lametric.com.
- Whether LaMetric's cloud or the device itself sends the poll request. The help article implies the server side but does not say. This decides whose IP addresses the Worker sees.
- The poll intervals LaMetric allows. One app says "every minute"; no official list was found.
- Whether a private app, or an app shared with "a limited number of users", can have per-user parameters. The help article mentions both sharing modes but gives no detail.

## Mac authentication and onboarding at scale (100 to 10k users): per-Mac secrets, device-code sign-in, OAuth, revocation, pairing with no web UI

### Takeaway
Hand-set per-Mac secrets in one Worker secret (`MAC_SECRETS`) work for one person but not for 10k. The standard fix is the OAuth device flow, as GitHub documents it (the RFC itself was not fetched). The Mac shows a short code, the user approves it on a phone or browser, and the Mac receives its own revocable token. Pairing the clock is the same pattern in reverse: the service issues a poll token that the user pastes into the LaMetric app's settings.

### Cited Findings
- **How the device flow works at GitHub.** The device asks for a `device_code`, `user_code`, `verification_uri`, `expires_in` and `interval`, then polls with `grant_type=urn:ietf:params:oauth:grant-type:device_code`. The default expiry is "900 seconds or 15 minutes". The errors are `authorization_pending`, `slow_down` (adds 5 seconds to the interval) and `expired_token`. Code entry in the browser is limited to "50 submissions in an hour per application", and the flow must be switched on in the app's settings (fetched). — [GitHub Docs: Authorizing OAuth apps, device flow](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps)
- **Today's design.** `MAC_SECRETS` is "a JSON map of caller name to the hex SHA-256 of that caller's bearer secret". The key for a Mac must equal the `host` its snapshot sends, and "config and messages accept any caller in this map". Rotating means putting a new hash, then giving the caller its new secret. — `worker/README.md`
- A Mac can write only the row whose `host` matches its caller name. A mismatch is logged as `ingest_wrong_host` (lines 225 to 226). — `worker/src/index.ts`
- **The undocumented route is ruled out.** Projects that read usage directly reuse Claude Code's own OAuth token from the Keychain against an undocumented endpoint. This repo rules that out ("never undocumented endpoints"). — [claude-meter](https://github.com/shavindraSN/claude-meter); `CLAUDE.md`

### Inferences
- **No Anthropic sign-in covers this.** Anthropic has no official usage API for Pro or Max plans (see the prior-art question below). So "sign in with Anthropic" cannot both identify the user and read their usage through a supported path.
- **Suggested onboarding for many users, with no web page of our own.**
  1. The user runs `lametric login` on a Mac. The CLI runs GitHub's device flow directly, against a GitHub OAuth app with the device flow switched on. It prints `https://github.com/login/device` and a `user_code`.
  2. The user opens that URL on a phone and approves. The CLI receives a GitHub token and sends it once to the Worker (for example `POST /v1/register`). The Worker checks it with GitHub, reads the GitHub user id as the tenant id, mints its own device token, and discards the GitHub token.
     - The other choice is our own device-code endpoint with our own approve page (email magic link). That removes the GitHub account requirement, but it adds a web page and email sending to build.
  3. The CLI receives a per-Mac token with the scope "write my snapshot, tenant T, device D". It is stored in the Keychain. The Worker stores only the token's hash.
  4. Each later Mac repeats step 1 and joins the same tenant.
  5. To pair the clock, the CLI asks the Worker to issue a read-only poll token for tenant T. The user pastes it into the LaMetric app's settings field. This is the one copy-and-paste step that cannot be avoided, because the LaMetric app holds the token.
- **Data model change.** Replace the `MAC_SECRETS` JSON secret with a D1 table `devices(token_hash PRIMARY KEY, tenant_id, device_id, kind, created_at, last_seen, revoked_at)`.
  - A secret holding 10k entries is hard to edit, and every rotation redeploys it.
  - Revocation becomes deleting or marking one row.
  - "List my Macs" and "revoke this Mac" become CLI commands.
- **Fix the object-level check (OWASP API1, Broken Object Level Authorization).** Today "config and messages accept any caller in this map". With many users that would let one user's Mac change another user's config. Every write must be scoped by the tenant id taken from the token, never from the request body. The `host` check moves from "caller name equals host" to "device_id from the token".
- **Reads need tenant scope too, not only writes.** `loadSnapshots` runs `SELECT host, ts, body FROM snapshots` with no filter (`worker/src/index.ts`, line 161). The README says tokens, cost and sessions "add up across Macs". So with many users, every clock would show the sum over all users. The config and messages tables are also global: one row of config, and messages shown on every poll. Each of the three tables needs a `tenant_id` column, and every query must filter on the tenant from the token. This also keeps each cache miss from reading every row in D1.
- **Per-Mac secrets still make sense for the single-user phase.** They are simple, and the current code is correct for one tenant. Move to the device flow only when a second person signs up.

### Gaps
- Whether LaMetric lets a third party fill in an app's settings for the user (deep link or API), which would remove the paste step. No source found.
- Whether Anthropic offers any third-party OAuth "sign in with Claude" for consumer accounts in late 2026. Not researched far enough to say; none appeared in the searches.

## What is sensitive in the snapshot, what must never leave the Mac, and privacy for a multi-user service

### Takeaway
Today's snapshot is already minimal. It holds the limit percentages and reset times, today's tokens and estimated cost, hourly token counts, session counts and a state. It holds no project names or paths. The status line JSON it is built from does carry the working directory, project directory, transcript path and session id, and those must stay on the Mac. The one personal field that leaves today is `host`, the Mac's hostname, which is the row key and is logged.

### Cited Findings
- **The snapshot's fields.** `host`, `ts`, `five_hour {pct, resets_at}`, `seven_day {pct, resets_at}`, `today {tokens, est_cost_usd}`, `hourly_tokens[]`, `sessions {active, waiting}`, and `state`. The merged view adds `stale_hosts[]`. — `worker/src/merge.ts`
- **Logging.** The Worker logs `ingest` with `host`, `ts` and `state`, and the cron job logs `stale_hosts`. Its `log()` helper says "Never a secret value". — `worker/src/index.ts`
- **Fields in the status line input** (fetched):
  - `cwd` and `workspace.current_dir`
  - `workspace.project_dir`
  - `transcript_path` ("Path to conversation transcript file")
  - `session_id`
  - `model`
  - `cost.total_cost_usd` ("Estimated session cost in USD, computed client-side at list price ... May differ from your actual bill")
  - `rate_limits.five_hour` and `rate_limits.seven_day`, each with `used_percentage` and `resets_at`
  - `rate_limits.spend_limit`, behind a Claude apps gateway

  — [Claude Code docs: Status line](https://code.claude.com/docs/en/statusline)
- **When `rate_limits` appears.** It "appears only for claude.ai Pro, Max, and Ultra subscribers, or behind a Claude apps gateway that sets a spend limit", only after the first API response, and each window may be absent (fetched). — [Claude Code docs: Status line](https://code.claude.com/docs/en/statusline)
- **What ccusage sends.** ccusage reads local agent logs. Official releases send at most one daily ping with the version, OS, CPU architecture, first command name and a random install id. "Nothing from your agent logs is sent." Telemetry is off with `--offline`. ccusage can group Claude Code usage by project with `--instances` and filter by `--project` (fetched). — [ryoppippi/ccusage](https://github.com/ryoppippi/ccusage)
- **What one prior-art project says leaves the machine.** claude-meter's README lists only usage calls to `api.anthropic.com` and the JPEG upload to the clock's LAN address, and says it has no telemetry, analytics or third-party services (fetched; paraphrased). — [claude-meter](https://github.com/shavindraSN/claude-meter)

### Inferences
- **Sensitivity tiers.**
  - **Never leaves the Mac:** paths (`cwd`, `project_dir`, `transcript_path`), transcript content, prompts, file names, git branch, `session_id`, project names from ccusage `--instances`, any OAuth or Keychain token, and the device API key.
  - **Leaves but is personal:** the Mac hostname (often "Firstname's MacBook"), plan tier (shown by whether the windows exist), the cost estimate, and activity times. `hourly_tokens` and `state` together show when a person works, and whether they are at the keyboard now ("waiting").
  - **Low sensitivity:** limit percentages and reset times on their own.
- **Changes for many users.**
  - Replace `host` with a random `device_id` given at pairing. Let the user set a display label that stays on the Mac or is optional.
  - Stop logging the host name.
  - Keep `hourly_tokens` coarse (hourly buckets, today only).
  - Set a retention rule: only the latest snapshot per device is kept (already true: one row per Mac with upsert), plus deleting a tenant's rows on account removal.
  - Publish a one-page privacy note listing exactly the fields above.
- **The clock itself is a disclosure.** The frames sit on a display other people in the room can see, and they pass through LaMetric's cloud on each poll. Let the user choose the "tokens" or "USD" view and hide cost. `today_as` already exists in config.
- **Cost is an estimate.** Both `cost.total_cost_usd` and ccusage's cost are list-price estimates. Show them labelled as estimates, not as a bill.

### Gaps
- What LaMetric's cloud keeps from poll responses (frame text) and for how long. No LaMetric privacy page on poll data was fetched.
- Whether Cloudflare Workers Logs keep query strings by default. Not fetched; check the Workers Logs docs before the token stays in `?token=`.

## Abuse at scale: Workers rate limiting, cost attacks on poll endpoints, and caching keyed without the token

### Takeaway
Cloudflare counts every request that reaches the Worker, including cache hits, so caching saves CPU and D1 reads but not request charges. The Workers rate limiting binding is cheap but approximate and per location, and is best keyed on the token hash, not the IP address. The current frames cache key leaves out the token on purpose, which is safe for one tenant. With many tenants it would serve one user's frames to every other user, so the key must carry a tenant id taken from the checked token.

### Cited Findings
- **Rate limiting binding.** It is configured with `limit` and a `period` that "Must be either `10` or `60`" seconds. Limits "are approximate and apply separately in each Cloudflare location" and are eventually consistent. For a strict global limit, the docs recommend Durable Objects. Using IP addresses or locations as the key is "not recommended". The bindings do not show in the dashboard; watch 429s in Workers Logs (fetched). — [Cloudflare: Rate limiting binding](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/)
- **Workers pricing** (fetched). — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
  - Free plan: 100,000 requests per day and 10 ms CPU per invocation.
  - Paid plan: $5 a month minimum, 10 million requests a month included, then $0.30 per million, with no egress charge.
  - Cached responses: with the Workers Caching feature, "requests served from the Worker's cache are billed at the same per-request rate", and CPU is billed only on a miss. That line is about the platform caching feature. This Worker instead calls `caches.default` from inside its own code, so every poll runs the Worker and hashes the token whether or not the cache hits. Either way, caching does not lower the request count.
  - D1 free tier: 5 million rows read a day, 100,000 rows written a day, 5 GB.
- **The current frames cache.** It checks the token first, then looks up a cache key that leaves the token out: "one cached answer per app", with `max-age=30` (lines 243 to 265). — `worker/src/index.ts`
- **OWASP API4:2023 Unrestricted Resource Consumption** covers requests that exhaust compute or paid services, which leads to denial of service or higher costs (fetched; paraphrased). — [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10)

### Inferences
- **Request volume, worked out from the pricing above (not measured).**
  - **One user:** a clock polling every 30 seconds makes 2,880 requests a day, and two Macs posting every 60 seconds make 2,880 more. That is 5,760 a day, well inside the free 100k.
  - **About 15 users:** the free tier runs out at roughly 15 to 17 such users.
  - **10k users:** clocks polling every 60 seconds make 14.4 million requests a day, about 432 million a month, or about $127 a month at $0.30 per million beyond 10 million, plus the $5 base. At 30 seconds it is about $256 a month plus the $5 base.
  - **10k users' ingest:** 20k Macs posting every 60 seconds add 28.8 million requests a day and 28.8 million D1 writes a day. That is far past D1's free 100k writes a day.
  - So ingest should post only on change or every few minutes, and the poll interval should be the slowest the display tolerates.
- **Cost attack.** An attacker who sends junk tokens still makes billable Worker requests, because the rate limit binding runs inside the Worker.
  - The cheap first defence is to reject fast: a token shape check before hashing, then a per-token-prefix rate limit.
  - A Cloudflare WAF rate-limiting rule in front of the route would drop floods before they reach the Worker. That is not covered by the fetched pages.
  - A spend alert on the account caps the damage.
- **Rate limit keys.**
  - Poll: key on the hash of the token, or the tenant id after auth.
  - Ingest: key on the device id.
  - Unauthenticated floods: key on the route plus the first 8 characters of the token. This is a fallback only, because LaMetric's cloud (if it is the poller) shares IP addresses across all users.
- **Multi-tenant cache rule.** Build the key as `/v1/frames/<app>?tenant=<tenant_id>`, where the tenant id comes from the token lookup after auth. Never use the raw token, and never use the request URL as it arrives, because it holds `?token=`.
  - Auth must still run before the cache lookup, as it does today, so a cached answer never skips the token check.
  - This is OWASP API1 (Broken Object Level Authorization) in cache form.
- **Inventory (API9).** `/v1/health` returns only `{ok, age_seconds}`. Keep it that way, and keep old API versions off once `/v2` exists.

### Gaps
- Whether requests blocked by a WAF rate-limiting rule are billed as Worker requests. The pricing page says "Only requests that hit a Worker will count", which suggests not, but this was not confirmed on the WAF docs.
- D1 paid pricing per million rows written was not fetched, so the 10k ingest cost is not priced.
- The IP addresses LaMetric polls from are not known (see the poll question above).

## Prior art: AI or developer usage on LaMetric, Tidbyt, AWTRIX/Ulanzi, TRMNL and e-ink displays, Claude Code usage trackers, and whether Anthropic has an official usage API for Pro/Max

### Takeaway
No fetched project shows Claude Code usage on a LaMetric TIME. The close neighbours are a GeeKmagic clock (LAN push), an ESP32 desk meter (Bluetooth), a Mac menu-bar app with Tidbyt push, a TRMNL webhook plugin, and an AWTRIX blueprint over MQTT through Home Assistant. Each is single-user and pushes from the user's own machine. None runs a shared multi-user service. Several read usage from Anthropic's undocumented `/api/oauth/usage` endpoint. Anthropic's official analytics APIs exclude subscription (Pro, Max) usage, so the status line `rate_limits` field is the only documented source.

### Cited Findings
- **claude-meter** shows Claude Code usage on a GeeKmagic SmallTV.
  - It sends a multipart POST to the clock's `/upload` over the LAN, and only that transport is built.
  - Usage comes from `/api/oauth/usage`, "the same endpoint the desktop app uses", reusing Claude Code's OAuth tokens from the Keychain or `~/.claude/.credentials.json`. It writes refreshed tokens back.
  - It honours `Retry-After` and polls every 60 seconds by default.
  - Created 2026-04-19, last push 2026-05-30 (fetched, dates from `gh api`). — [shavindraSN/claude-meter](https://github.com/shavindraSN/claude-meter); [DEV write-up](https://dev.to/shavindrasn/turning-a-desk-clock-into-a-claude-code-usage-meter-p1p)
- **Claudius** is a Mac menu-bar app.
  - It reads the Claude desktop app's cache file first (no network), then the OAuth usage API with Claude Code's Keychain token, then local JSONL estimates. It refreshes every 5 minutes.
  - It treats the Keychain token as "strictly read-only" because refresh tokens are single-use.
  - It can push to a Tidbyt with a Tidbyt API token, a device id and the Pixlet CLI.
  - Created 2026-03-10, last push 2026-09-07 (fetched). — [NSLuke/Claudius](https://github.com/NSLuke/Claudius)
- **Clawdmeter** is an ESP32 desk dashboard with 2.4k stars, paired over Bluetooth ("appears as a keyboard"). It shows session and weekly usage and reacts to hooks. Its README does not say which data source it uses.
  - Created 2026-05-11, last push 2026-12-27. Covered by TechCrunch on 2026-05-14 (fetched README).
  - A search snippet says it reads the Claude OAuth token from the Keychain and polls every 60 seconds. The fetched README did not confirm this, so treat it as unconfirmed.

  — [HermannBjorgvin/Clawdmeter](https://github.com/HermannBjorgvin/Clawdmeter); [TechCrunch](https://techcrunch.com/2026/05/14/clawdmeter-turns-your-claude-code-usage-stats-into-a-tiny-desktop-dashboard/)
- **A TRMNL e-ink plugin** (post dated 2026-03-26). A launchd script scrapes Claude Code's `/usage` output and POSTs session %, weekly all-models % and weekly Sonnet % to the author's own TRMNL webhook every 5 minutes. It has "no background daemons, no network listeners". The post does not say how the webhook is secured (fetched). — [Carl Edwards: Claude usage on TRMNL](https://thecarledwards-site.pages.dev/posts/claude-usage-trmnl)
- More TRMNL recipes exist, "Claude Usage" and "Claude Code Dashboard" (snippet only). — [TRMNL recipe 263932](https://trmnl.com/recipes/263932); [TRMNL recipe 278858](https://trmnl.com/recipes/278858)
- **An AWTRIX 3 (Ulanzi TC001) blueprint for Home Assistant.** It reads a Claude usage sensor, for example from hass-claude-usage, and pushes it to AWTRIX over MQTT (snippet only). — [Home Assistant community: AWTRIX Claude usage display](https://community.home-assistant.io/t/awtrix-claude-usage-display/1011789)
- **claude-usage-stick** is an ESP32 usage stick. Created 2026-04-23, last push 2026-12-09 (dates from `gh api`; README not fetched). — [oauramos/claude-usage-stick](https://github.com/oauramos/claude-usage-stick)
- **Non-AI LaMetric poll apps run as public cloud backends:**
  - lametric-robinhood on Google Cloud Run, polled every minute, Basic auth header (2021).
  - lametric-octopus, Hono with a cache (2026).
  - LoL-LaMetric (2017).

  — [lametric-robinhood](https://github.com/torreyleonard/lametric-robinhood); [lametric-octopus](https://github.com/MattieTK/lametric-octopus); [LoL-LaMetric](https://github.com/dolanmiu/LoL-LaMetric)
- **Usage trackers:**
  - ccusage reads local logs, works offline, and sends no log data (last push 2026-12-28 UTC). — [ryoppippi/ccusage](https://github.com/ryoppippi/ccusage)
  - Claude-Code-Usage-Monitor (last push 2026-12-16; README not fetched). — [Maciek-roboblog/Claude-Code-Usage-Monitor](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor)
  - ccstatusline-usage (snippet only). — [pcvelz/ccstatusline-usage](https://github.com/pcvelz/ccstatusline-usage)
- **The official status line source.** `rate_limits.five_hour` and `seven_day` give `used_percentage` and `resets_at` for Pro, Max and Ultra subscribers (fetched). — [Claude Code docs: Status line](https://code.claude.com/docs/en/statusline)
- A GitHub issue reports `rate_limits` missing from the status line JSON in some versions (snippet only; resolution unknown). — [anthropics/claude-code#45133](https://github.com/anthropics/claude-code/issues/45133)
- **The undocumented endpoint.** Community scripts call `/api/oauth/usage` with an OAuth token that has the `user:profile` scope, and warn that calling it more often than about every 180 seconds gets you rate-limited (snippet only). — [cship usage_limits.rs](https://docs.rs/crate/cship/1.7.1/source/src/usage_limits.rs); [gist](https://gist.github.com/jtbr/4f99671d1cee06b44106456958caba8b)
- **Anthropic's official analytics APIs exclude subscriptions** (snippets only; pages not fetched):
  - The Claude Code Analytics API docs say that when someone signs in with a Pro, Max, Team or Enterprise plan, "their usage is attributed to their claude.ai organization, and this API doesn't return it".
  - Claude support says Claude Code usage analytics are not available to individual Pro, Max or Ultra plans.
  - A GitHub issue says the endpoint returns only `customer_type: "api"` records.

  — [Claude Code Analytics API](https://platform.claude.com/docs/en/manage-claude/claude-code-analytics-api); [Claude support 12157520](https://support.claude.com/en/articles/12157520); [anthropics/claude-code#27780](https://github.com/anthropics/claude-code/issues/27780)

### Inferences
- **Every prior-art project chose push from the user's own machine.** The transports are a LAN upload, Bluetooth, a vendor webhook (TRMNL, Tidbyt) or MQTT through Home Assistant.
  - The reason is the same each time: the usage data lives on the developer's machine, so a server in the middle adds an account and a secret with little gain for one user.
  - A multi-user hosted relay like this design has no direct precedent among Claude usage displays.
- **Vendor webhooks show the multi-user pattern.** TRMNL and Tidbyt each run the vendor's own cloud with one webhook URL or API token per user. That is the same shape as "one poll token per clock".
- **The data source rule rules out half the prior art.** claude-meter, Claudius and probably Clawdmeter depend on the undocumented `/api/oauth/usage` endpoint. They also hold Claude Code's OAuth refresh token, which Claudius notes is single-use and can break the CLI's login. This repo's rule (status line plus hooks plus `ccusage --offline` only) avoids both risks. The cost is that windows appear only after a session's first response.
- **No official Anthropic usage API exists for Pro or Max** in what was found. The status line field is the only documented source.

### Gaps
- No LaMetric-specific Claude or ChatGPT usage app was found, on GitHub or in the LaMetric app store. The LaMetric store itself was not searched directly.
- The READMEs of Claude-Code-Usage-Monitor, claude-usage-stick, the TRMNL recipes and the AWTRIX blueprint were seen only as snippets.
- Clawdmeter's data source and its BLE protocol doc were not fetched.
- The Anthropic Analytics API page and the support article were seen only as snippets. A checker should fetch both.
- No prior art for ChatGPT or Codex usage on LED or e-ink displays was searched.
