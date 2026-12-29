# Security ranking of the ways to get Claude Code usage onto a LaMetric TIME (as of 2026-12-27)

Research date: 2026-12-27. Reading only. No real key, token or password was used or asked for.

This file builds on the four notes in this folder and on `docs/design/delivery-options.md`. It does not repeat what they settle: the DIY push password question, the MQTT screen fields, cloud push status, the five multi-user bugs in the Worker, or the cost tables. It adds a threat model for each option, a ranking for one person and for a multi-user service, and answers to four key questions.

How sources are marked:
- "fetched" means the page itself was read on 2026-12-27.
- "snippet" means only a search-result summary was seen. Treat it as weaker.
- A page date is given when the page shows one. "Undated" means it shows none.
- Repo files are cited by path. They are the code as it stood on 2026-12-27.
- "(via `<note>.md`)" means the source was not re-fetched for this file. Its date and its fetch status (fetched or snippet) are in the named note.

The eight options:
1. LAN push to the My Data DIY app with the device API key.
2. LAN push to the old indicator app's v1 path with that app's access token.
3. LaMetric cloud push.
4. The clock polls a Cloudflare Worker: one user first, then many users.
5. The same poll design on AWS Lambda or another serverless host.
6. Hosted MQTT, either with a password broker or with a secret topic as the fallback.
7. Self-hosted Mosquitto on the Mac.
8. A WebSocket to a Durable Object, with a secret in the path.

Attacker goals used throughout:
- **Read:** see someone's usage.
- **Write:** put fake frames on a clock.
- **Take over:** control the clock through the device API key.
- **Bill:** run up our bill.

## Facts that hold for every option (repo code and platform docs)

### Takeaway
The repo's LAN code keeps the device key on the LAN while it is in use. But the key was copied from LaMetric's developer portal and is saved in the password manager, so it already lives off the LAN. Options 3 to 8 never need the device key. The Worker never holds it, so no Worker leak can take over a clock. Cloudflare Workers Logs is on for this Worker. By default it hides query parameters whose names contain `token` and headers whose names contain `auth`, but the rules are heuristic, and the logs are kept for 7 days.

### Cited Findings
- **Where the key comes from.** `save_key` rejects anything that is not a 64-hex key with "Copy the API key from developer.lametric.com > Devices". The key is then saved to the macOS Keychain (`claude-clock-lametric-device`) and to the password manager (`claude-clock/lametric-device-key`). — `lametric/device.py` (lines 327 to 341)
- **Three ways to get the key** (fetched; page undated). LaMetric's docs list the mobile app, the developer portal (User > My Devices > Devices tab) and the Cloud API (`GET https://developer.lametric.com/api/v2/users/me/devices`, `api_key` property). Only for the app is the key said to be local: "Key generated via the LaMetric app stays on the LaMetric device and works offline. It is not synced to the Cloud." The page names no way to regenerate, reset or revoke a key. It mentions only a "Generate API Key" button for when "it has not been generated yet". — [LaMetric docs: Device authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-authorization.html)
- **Sending to the clock.** The device key goes in `Authorization: Basic dev:<key>` to port 4343. TLS certificate checks are off, but only for private, link-local or loopback IPs, for `.local` names, and for the saved clock host. Every other host gets full TLS checks. Redirects and proxies are refused, "so a key or token never goes to the internet over unchecked TLS". — `lametric/device.py` (`is_lan_host`, `default_opener`, `_NoRedirect`, lines 119 to 155)
- **The certificate test is not pinning.** `is_lametric` looks for the bytes "Smart Atoms" in the clock's certificate during discovery. Later calls do not compare the certificate with anything. — `lametric/device.py` (lines 319 to 320 and 427 to 436)
- **Notifications still use the device key, whichever push path is chosen.** `notify()` calls `_device_call`, which sends the device key, and the hooks call `notify`. — `lametric/device.py` (lines 239 to 245)
- **What Workers Logs records** (fetched; page undated):
  - `request.url` is logged "including any query string, after redaction".
  - Request headers are logged. "Invocation logs do not include request bodies, response headers, or response bodies."
  - Maximum retention is "7 days".
  - New Workers have observability on by default.
  - Values hidden by default:
    - Query parameter values "when the parameter name contains `auth`, `jwt`, `key`, `pass`, `pwd`, `secret`, or `token`".
    - Header values when the name "contains `auth`, `jwt`, `key`, `secret`, or `token`", plus `cookie` and `set-cookie`.
    - "Parts of the URL that look like IDs or payment card numbers".
    - "Usernames and passwords in the URL".
  - `redact_query_string` drops whole query strings and "Defaults to `false`".
  - The page warns: "Redaction uses heuristic rules" and "Do not put secrets in URLs".

  — [Cloudflare: Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)
- **This Worker's logging settings.** `wrangler.toml` sets `[observability] enabled = true`. It sets no `redact_query_string` and no `head_sampling_rate`. — `worker/wrangler.toml`
- **The Worker has no runtime dependencies.** It has three devDependencies: `@cloudflare/workers-types`, `@types/node` and `typescript`. — `worker/package.json`
- **Cloudflare WAF rate limiting** (fetched; page undated). The Free plan gets 1 rule. On Free, Pro and Business it counts by IP only. Counting by query string or header is Enterprise only. Free counts over 10 seconds. — [Cloudflare: Rate limiting rules](https://developers.cloudflare.com/waf/rate-limiting-rules/)
- **Cloudflare Spend Management** (fetched; page undated). It supports Workers and Durable Objects. At the limit, "Cloudflare blocks supported operations until the next billing period or until you change the limit." The page also warns that "Metering delays, operations already in progress, and enforcement failures can allow spend to exceed a limit." A changelog entry dated 2026-11-13 announces it, and another dated 2026-06-15 says budget alerts are on by default. Both changelog entries were seen as search results only. Budget alerts only notify; they "do not pause or cap usage" (snippet). — [Cloudflare: Spend management](https://developers.cloudflare.com/billing/manage/spend-management/); [Cloudflare: Budget alerts](https://developers.cloudflare.com/billing/manage/budget-alerts/) (snippet); [Changelog 2026-11-13](https://developers.cloudflare.com/changelog/post/2026-11-13-spend-management/) (snippet)

### Inferences
- **Off the LAN already.** A key taken from the portal sits in at least three places: LaMetric's cloud account, the password manager and the Mac's Keychain. So "the device key never leaves the LAN" is true of how it travels, not of where it is stored. A leak of the LaMetric account or of the password manager gives the key. Using it still needs a path to the clock's port 4343 or 8080.
- **Every option still holds the device key today.** Even if push moves to the Worker, the hooks' `notify()` keeps it on the Mac. Only dropping LAN notifications would remove it from the Mac.
- **The unchecked TLS is the main LAN weakness.** Someone on the same Wi-Fi who can redirect traffic (ARP spoofing, or a rogue access point with the same name) could pose as the clock and capture the Basic header, which holds the device key. Pinning the certificate's SHA-256 at `device find` or `save-key`, and refusing a different one later, would close this. That is trust on first use, the normal fix for a self-signed device.
- **`?token=` is hidden in Cloudflare's own logs.** A parameter named `token` is redacted by default, so today's poll token does not appear in clear in Workers Logs. But that rests on the parameter's name and on heuristics. Anything Cloudflare does not control still sees the full URL: LaMetric's systems, if they relay the poll; a proxy; the clock's own logs.

### Gaps
- Whether a LaMetric device API key can be regenerated or revoked, and whether making one in the app replaces a key the portal already shows. No source found. Until this is known, a leaked device key may be permanent short of a factory reset, which is also not documented.
- Whether the clock checks the server's TLS certificate when it polls over HTTPS or connects to MQTT or `wss://`. No source found. A LaMetric forum thread about a "curl: (60) SSL certificate problem" error was seen only as a snippet. It concerns a developer's own curl call, so it says nothing either way.
- Whether a Cloudflare WAF block counts as a billed Worker request. The fetched WAF page does not say.

## Option 1: LAN push to the My Data DIY app with the device API key

### Takeaway
This is the weakest LAN option. The one secret it uses is a full-device credential with no documented way to rotate it. To use it, an attacker needs both the key and a network path to the clock. Nothing goes to the cloud at run time.

### Cited Findings
- DIY push is `POST /api/v2/widget/update/com.lametric.diy.devwidget/<widget-id>` on 4343 (HTTPS, self-signed) or 8080 (HTTP), with `Basic dev:<device API key>`. That is the same header that drives notifications, the app list and device state. — `docs/design/delivery-options.md` (section "Two local push paths, two different secrets"), citing [dxos README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md) and [lametric-relay device notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)
- Port 8080 is plain HTTP, and LaMetric calls 4343 the more secure port. — [LaMetric docs: Device discovery](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-discovery.html) (via `lametric_side.md`)
- The device answers with `Access-Control-Allow-Origin: *` (seen on hardware, 2026-08-19). — [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md) (via `lametric_side.md`)

### Inferences
- **What an attacker gains:**
  - **Take over:** yes, from the LAN. That means notifications, app switching and anything else the device API exposes.
  - **Write:** yes.
  - **Read:** only what the clock is showing.
  - **Bill:** none.
- **Where the secret sits:** Keychain, the password manager and LaMetric's cloud account (see the shared facts). It travels in a Basic header over TLS that is not checked. If someone sets up port 8080 by mistake, it travels with no TLS at all.
- **Blast radius:** one clock, fully. The key also lets an attacker add or change what the clock shows for anyone in the room.
- **Revoke and rotate:** none documented (see the Gaps above). This is the decisive weakness.
- **Transport:** TLS with no certificate check. Anyone on the LAN who can intercept traffic can capture the key.
- **What the provider sees:** nothing at run time. LaMetric already holds the key in the account.
- **Abuse and cost:** none.
- **Upkeep:** our stdlib client only.
- **A possible browser attack, not checked.** `Access-Control-Allow-Origin: *` suggests that a web page in a LAN browser could call the device API if it knew the key. Without the key it cannot. Treat this as a reason never to put the key in a browser app.
- **Controls that would move it up:** pin the certificate; use port 4343 only; generate the key in the app (2022+ devices) so the cloud copy goes away, if that replaces the portal key; put the clock on a separate IoT VLAN or SSID; drop the password manager as a second copy, or accept it as the backup.

### Gaps
- Whether the token the DIY app shows is the device key. This is settled with one request on the real clock (rank 2 in the design's checks).

## Option 2: LAN push to the old indicator app's v1 path with the app's access token

### Takeaway
For one person, this is the narrowest secret: it can only write frames to one app, and the push itself needs no device key. The doubt is whether the same token also works on the cloud push URL. If it does, a leaked token can write from anywhere, not only from the LAN.

### Cited Findings
- The push goes to `POST https://<clock>:4343/api/v1/dev/widget/update/com.lametric.<id>/<version>` with `X-Access-Token`. The token and path are saved by `save_push`: the token in the Keychain (`claude-clock-lametric-push`) and the password manager, the path in the state folder. The token is checked by sending one test frame. — `lametric/device.py` (`push_frames`, `save_push`, lines 262 to 271 and 388 to 402)
- The app's page shows both a local push URL and an access token. The old app still shows a cloud push URL and an access token too. — [LaMetric docs: First indicator app](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html); `lametric_side.md` (section on indicator push)
- New apps cannot get local push. dxos found on hardware (2026-08-19) that LaMetric "does not permit a custom indicator app to be pushed to locally". — [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md)

### Inferences
- **What an attacker gains:**
  - **Write:** yes, to one app.
  - **Read:** no.
  - **Take over:** no.
  - **Bill:** none.
- **Where the secret sits:** Keychain, the password manager and LaMetric's developer portal. On the LAN it travels in a header, over TLS that is not checked.
- **Blast radius:** fake frames in one app on one clock. **Unconfirmed:** the token may be the same one the cloud push URL takes. Neither the docs nor the repo says whether the local and cloud tokens are one value. If they are, the token writes from anywhere to every install of the app. For a private app, that is still only this clock.
- **Revoke and rotate:** not documented. The portal may let the owner regenerate the token, but no source says so.
- **Transport:** the same unchecked TLS as option 1. A LAN attacker gains far less here, though, because the token can only write frames.
- **What the provider sees:** nothing at run time.
- **Upkeep:** LaMetric could drop the path in firmware. That is a risk to availability, not to security.
- **The device key is still on the Mac** for `notify()`. Option 2 shrinks the secret on the push path only.
- **Controls that would move it up:** pin the certificate; confirm whether the token also works for cloud push. Check this from the portal's own description, not by sending to every install.

### Gaps
- Whether the local push token and the cloud push token are the same value.
- Whether the token can be rotated.
- Whether this path still renders on current firmware. The repo backlog lists it as not yet confirmed.

## Option 3: LaMetric cloud push

### Takeaway
One app token held by LaMetric writes frames from anywhere. LaMetric's cloud sees every frame. For more than one user it is ruled out, because the token is shared by every install. That last point is an inference that no source confirms.

### Cited Findings
- The endpoint is `https://developer.lametric.com/api/v1/dev/widget/update/com.lametric.<id>/<ver>` with `X-Access-Token`. The token is about 86 characters and ends in `==`. An `OPTIONS` request in 2026-08 got HTTP 405 with no CORS headers. — `lametric_side.md`, citing the [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md)
- One third-party wiki says LaMetric "dropped support and usage of their cloud mode" (undated). — [Apprise wiki](https://github.com/caronc/apprise/wiki/Notify_lametric) (via `delivery-options.md`)
- The Mac would check the TLS certificate of `developer.lametric.com`, because it is not a LAN host. — `lametric/device.py` (`default_opener`)

### Inferences
- **What an attacker gains:**
  - **Write:** yes, from anywhere on the internet.
  - **Read:** no.
  - **Take over:** no.
  - **Bill:** none to us.
- **Where the secret sits:** the portal and the Mac, sent in a header over checked TLS.
- **Blast radius:** every install of the app. This is inferred from the URL, which has no user id in it, and is **not sourced**.
- **Revoke and rotate:** not documented.
- **What the provider sees:** LaMetric's cloud sees every frame, and so every usage number, in plain text.
- **Abuse:** LaMetric's rate limits are unknown.
- **Upkeep:** none, but the path is legacy and LaMetric makes no commitment to keep it.
- **Multi-user:** any user who holds the token can write to every other user's clock. No control fixes that, short of one app per user.

### Gaps
- Whether a cloud push reaches every install or can target one. No source either way.

## Option 4: The clock polls a Cloudflare Worker (one user, then many)

### Takeaway
The clock's secret can only read, and the Worker never holds the device key. That makes this the safest internet-facing design. As coded today, the Mac secret is over-scoped: it can also replace the config and put text on the clock. The service also has no rate limit. For many users, the five tenant bugs in the design report are data leaks until they are fixed. Once fixed, this is the most secure shared design.

### Cited Findings
- **Routes and auth today:**
  - `GET /v1/frames/:app` takes the poll token from `?token=` only (`url.searchParams.get("token")`). It compares a SHA-256 against one `POLL_TOKEN_SHA256` that covers both apps.
  - `GET` and `PUT /v1/config` and `POST /v1/messages` accept any caller in `MAC_SECRETS`.
  - Messages are up to 200 characters, with a time-to-live of up to 24 hours. Nothing limits how many can be queued.
  - `/v1/health` has no auth. It runs `SELECT MAX(ts)` and returns `age_seconds`.
  - Bodies are capped at 16 KB.
  - Auth failures get a generic 401.
  - No route has a rate limit.

  — `worker/src/index.ts` (lines 114 to 123, 212 to 216, 272 to 314)
- **Config accepts extra fields.** `checkConfig` checks the known keys but does not reject unknown ones. `frameOptions` then spreads the stored config into the frame options. — `worker/src/index.ts` (lines 184 to 206)
- **Deployment settings:** `workers_dev = false`, and a custom domain. A comment says the zone's wildcard Cloudflare Access app needs a Bypass policy for this hostname, or Access answers with a 302. — `worker/wrangler.toml`
- **The Free plan stops serving** with Error 1027 for the rest of the UTC day once its 100,000 daily requests are used up. — [Workers limits](https://developers.cloudflare.com/workers/platform/limits/) (via `delivery-options.md`)
- **The rate-limiting binding** is approximate and counted separately in each location. Keying it on IP addresses is "not recommended". — [Cloudflare: Rate limiting binding](https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/) (via `security_multiuser_prior_art.md`)
- **OWASP API4:2023:** "Successful attacks can lead to Denial of Service or an increase of operational costs" (fetched; 2023 edition). — [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10)

### Inferences
- **One user, as coded today:**
  - **What an attacker gains:**
    - A leaked **poll token** lets them read one person's merged usage and queued messages. It cannot write.
    - A leaked **Mac secret** lets them write that Mac's snapshot (fake usage on the clock), read and replace the config, and post any text to the clock for up to 24 hours. Messages are unbounded in number, so it can also grow D1.
    - Neither secret can take over the clock.
  - **Bill:** on the Free plan, a flood stops the service for the rest of the day but costs nothing. On the Paid plan every junk request is billed, because the rate-limiting binding runs inside the Worker.
  - **Where the secrets sit:**
    - The poll token is in the clock's app settings. Whether those sync to LaMetric's cloud is unknown. Only its hash is in a Worker secret.
    - The Mac secrets will be in the Mac's Keychain once a sender exists. Only their hashes are in `MAC_SECRETS`.
    - The Cloudflare account and its API token, used for deploys, are the operator's key to everything.
  - **Revoke and rotate:**
    - A Mac is revoked by removing its entry and redeploying the secret.
    - The poll token is a single value, so rotating it means changing every clock app at once. There is no overlap window and no way to revoke one clock alone.
  - **Transport:**
    - Mac to Worker: checked TLS.
    - Clock to Worker: HTTPS, but whether the clock checks the certificate is unknown. If it does not, someone on the home network or the ISP path could read the poll token and serve fake frames.
    - Make sure the poll URL is `https://`. A plain `http://` poll URL would send the token in clear before any redirect. Cloudflare's "Always Use HTTPS" setting does not stop that first request.
  - **What the provider sees:** Cloudflare terminates TLS, so it sees every snapshot, every token in transit, and D1 at rest. Workers Logs keeps up to 7 days, with the redaction described in the shared facts.
  - **Upkeep:** low. There are no runtime dependencies, and Cloudflare patches the runtime.
  - **A setup risk (API8):** the Access Bypass policy must name this one hostname. A wider Bypass would open other apps on the zone.
- **Many users, as coded today:** not safe to run. Every clock reads everyone's sum, cached frames cross between users, and any Mac can change everyone's config (`delivery-options.md`, "The Worker skeleton is one tenant deep").
- **Many users, after the planned fixes:**
  - The fixes are tenant scoping, a `devices` table with HMAC'd tokens, a per-clock poll token, and device-code sign-in.
  - A leaked poll token then reads one user. A leaked Mac token writes one user's snapshot.
  - A database leak without the HMAC key gives no usable tokens.
  - A leak of the Cloudflare account exposes everyone. That is where MFA and narrowly scoped API tokens matter.
- **Controls that would move it up:**
  - Split the Mac secret's rights: snapshot-write only, with config and messages behind a separate owner secret or a CLI-only token. That fixes API5.
  - Cap messages per tenant.
  - Reject unknown config keys (API3).
  - Accept the poll token as Basic auth if the clock can send it. Keep the parameter name `token` if it has to stay in the URL, because that name is redacted by default.
  - Set `redact_query_string = true` once the token no longer travels in the URL.
  - Give each clock its own poll token, and allow two valid tokens per tenant during a rotation.
  - Check the token's shape before hashing it, then rate-limit on the token's hash or tenant. Never rate-limit on IP.
  - On Workers Paid, set a Spend Management limit for Workers and Durable Objects. It caps the bill, but it turns a cost attack into an outage, so set it well above normal use.
  - Remove `age_seconds` from the open health route, or put the route behind auth. Today it tells anyone when the user was last active.

### Gaps
- Who makes the poll request: the clock or LaMetric's cloud. This decides whether LaMetric's systems ever see the token (design check 1).
- Whether the DIY HTTP Poll's username and password fields exist and are sent as Basic. Only one third-party source (ioBroker) shows them.

## Option 5: The same poll design on AWS Lambda or another serverless host

### Takeaway
The app-level model is the same as option 4. The secrets, scopes and tenant fixes all carry over. The platform adds risk. A bare Lambda function URL that the clock can reach must be public. Edge filtering means putting CloudFront (which signs requests to the function with Origin Access Control, so the URL itself need not be public) and WAF in front. Whether AWS has a hard spend limit like Cloudflare's was not researched.

### Cited Findings
- **Function URLs** take `AuthType` `AWS_IAM` or `NONE`. With `NONE` and a public resource policy, "any unauthenticated user with your function URL can invoke your function". Since October 2025, new function URLs need both `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction` (fetched; page undated). — [AWS Lambda: Control access to function URLs](https://docs.aws.amazon.com/lambda/latest/dg/urls-auth.html)
- **Putting CloudFront in front.** Since April 2024, CloudFront Origin Access Control can limit a Lambda function URL to a given distribution. Traffic then passes Shield Standard and can have AWS WAF rules (snippet only). — [AWS What's New 2024-04](https://aws.amazon.com/about-aws/whats-new/2024/04/amazon-cloudfront-oac-lambda-function-url-origins); [CloudFront docs](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-lambda.html) (snippet)

### Inferences
- **The clock cannot sign AWS SigV4 requests.** A bare function URL must therefore use `AuthType` `NONE`. Behind CloudFront with Origin Access Control, CloudFront signs the requests, so the function URL can stay `AWS_IAM`. Either way, checking the user's token lives in our code, exactly as on the Worker.
- **What an attacker gains:** the same as option 4 for read and write. The cost attack is worse: without CloudFront and WAF, nothing filters requests before they are billed.
- **Where the secrets sit:** the same as option 4, plus the AWS account and IAM roles. IAM is a larger setup surface than a Worker (API8).
- **What the provider sees:** AWS sees everything in plain text after TLS ends.
- **Upkeep:** we own the runtime version and any dependencies, and AWS patches the platform. The storage layer and auth would be rewritten (`delivery-options.md`).
- **Controls that would move it up:** CloudFront with Origin Access Control and WAF rate rules; a cap on concurrency; budget alerts; scoped IAM; logs that never print the token.
- **Other hosts** (Vercel, Netlify, Supabase, Cloud Run) have the same model with their own edge controls. Their security controls were not researched here.

### Gaps
- Whether AWS has a hard spend cap like Cloudflare's Spend Management, and how reserved concurrency limits cost. Not fetched.
- What CloudWatch and API Gateway access logs record by default from query strings. Not fetched.

## Option 6: Hosted MQTT (a password broker, or a secret topic as the fallback)

### Takeaway
A password broker with access rules per user can scope rights as tightly as the Worker: the clock subscribes only and the Macs publish only. But it depends on the clock having username and password fields, which no source shows. The secret-topic fallback is a shared bearer link with no per-device auth. Anyone who knows the topic can read it. They can write to it only if the broker lets that topic be published without a credential. If the Macs hold publish-only credentials and the broker refuses anonymous publishing, nobody else can write (`mqtt_websocket.md`).

### Cited Findings
- **Use TLS with passwords.** HiveMQ advises that if MQTT CONNECT username and password are used, "you should strongly consider using TLS" (snippet only). — [HiveMQ: MQTT Security Fundamentals, TLS/SSL](https://www.hivemq.com/blog/mqtt-security-fundamentals-tls-ssl/) (snippet)
- **HiveMQ Cloud's default permissions** are "publish and subscribe, subscribe only, and publish only". From the Starter plan up, permissions are grouped into roles, each tied to a topic filter (snippet only). — [HiveMQ Cloud: Authentication and Authorization](https://docs.hivemq.com/hivemq-cloud/authn-authz.html) (snippet)
- **EMQX Cloud** allows by default, so isolating users needs a deny-all `#` rule, and its whitelist switch is not offered on Serverless. — `mqtt_websocket.md`, citing [EMQX Cloud default authorization](https://docs.emqx.com/en/cloud/latest/deployments/default_authz.html)
- **AWS IoT best practices** (fetched; page undated). They advise "a single identity per client", least privilege that "only allows it to connect with a known client ID, and to publish and subscribe to an identified and fixed set of topics", and checking the server certificate. Password-only clients need a custom authorizer. — [AWS IoT: Security best practices](https://docs.aws.amazon.com/iot/latest/developerguide/security-best-practices.html); `mqtt_websocket.md`
- **The clock's MQTT screen** shows host, port, a "Use TLS" switch, topic and data format. No source shows a username or password field. — `delivery-options.md`, citing [jtlog 2023-10-21](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/)

### Inferences
- **6a, password broker (only if the clock has credential fields):**
  - **What an attacker gains:**
    - A leaked clock credential reads one user's topic.
    - A leaked Mac credential writes fake frames to one user's clock.
    - Neither can take over the clock.
  - **Where the secrets sit:** in the clock's app settings, on the Macs, and in the broker's console.
  - **Revoke and rotate:** delete or rotate one credential in the console.
  - **Transport:** the password goes in the CONNECT packet. If the clock does not check the broker's certificate, a man in the middle on the path gets the password.
  - **What the provider sees:** all payloads and topic names.
  - **Abuse:** free tiers cap connections (HiveMQ Serverless about 100, EMQX 1,000 sessions, per `mqtt_websocket.md`). Anyone who opens connections can deny service to every user. Per-message plans bill floods by valid credential holders.
  - **Setup traps:** EMQX's default of allowing everything; one rule per credential on HiveMQ Serverless.
- **6b, secret topic:**
  - The clock subscribes with no credentials, or with one shared credential, to a topic such as `clocks/<128-bit id>`.
  - **What an attacker gains:** anyone who learns the topic can read it. They can also write to it if the broker allows anonymous or shared-credential publishing on that topic.
  - The topic name sits in the clock's settings, in the broker's logs and in the operator's view.
  - **Revoke:** move to a new topic and change the clock.
  - The broker must forbid subscribing to `#` and `clocks/+`.
  - There is no per-device identity, so a reader leaking the topic cannot be traced.
- **Upkeep:** the broker vendor patches the broker. We maintain the access rules and the credentials or topics for each user.
- **Controls that would move it up:** credentials with a single direction (subscribe-only for the clock, publish-only for the Macs); a username placeholder in the access rules; deny by default; TLS on 8883; a vendor that offers connection limits per credential; and confirming on the real clock that it checks the certificate.

### Gaps
- Whether the clock's MQTT client sends a username and password, and whether it checks the certificate. Both decide the rank (design check 4).
- Whether HiveMQ Cloud or EMQX Serverless allows anonymous subscribe at all, which 6b needs. Not researched.

## Option 7: Self-hosted Mosquitto on the Mac

### Takeaway
No cloud provider sees anything, and no device key is involved. But it adds a listening network service, and we own its patching, on a laptop that joins other networks. The clock may not trust a self-signed certificate, which would push the link to plain MQTT on the LAN.

### Cited Findings
- **Mosquitto defaults** (fetched; man page undated). `allow_anonymous` "Defaults to false, unless no listeners are defined in the configuration file, in which case it set to true, but connections are only allowed from the local machine."
- **ACLs:** an `acl_file` takes `topic`, `user` and `pattern` lines with `%u` and `%c`, and "If this parameter is defined then only the topics listed will have access."
- **TLS:** `tls_version` defaults to allowing TLS 1.3 and 1.2.

  — [mosquitto.conf(5)](https://mosquitto.org/man/mosquitto-conf-5.html)
- **Mosquitto 2.0** requires you to "choose your authentication options explicitly before clients can connect". Password files are made with `mosquitto_passwd` and reload on SIGHUP (fetched; undated). — [Mosquitto: Authentication methods](https://mosquitto.org/documentation/authentication-methods/)
- **Recent advisories:** CVE-2024-8376 was fixed in 2.0.19 (Debian tracker, snippet). CVE-2024-10525 affects the `mosquitto_sub` and `mosquitto_rr` clients, not the broker (snippet). DSA-5511-1 (2023-10) fixed several denial-of-service bugs (snippet). — [Debian: CVE-2024-8376](https://security-tracker.debian.org/tracker/CVE-2024-8376); [Debian: CVE-2024-10525](https://security-tracker.debian.org/tracker/CVE-2024-10525); [Debian DSA-5511-1](https://www.debian.org/security/dsa-5511) (all snippet)

### Inferences
- **What an attacker gains:**
  - **Read:** yes, if they are on the LAN and the link is plain MQTT.
  - **Write:** only if the access rules allow it.
  - **Take over:** no.
  - **Bill:** none.
- **The added surface is the Mac itself.** A broker listening on 1883 or 8883 is open on every network the laptop joins (a café, a hotel) unless the macOS firewall or the listener's bind address limits it. A future broker bug would be reachable there.
- **Transport:** the clock must trust the broker's certificate for TLS. With a self-signed certificate, it probably will not, but no source says. That likely forces plain MQTT on the LAN, where the payload and any password travel in clear.
- **Where the secrets sit:** the Mac's password file, which holds hashes. The hashing scheme is not stated on the fetched pages.
- **Upkeep:** we patch it through Homebrew and keep the password file and access rules ourselves. It works only while that Mac is awake.
- **Controls that would move it up:** bind the listener to the home interface only, or turn it off when away; deny anonymous access; set a read-only access rule for the clock's user; give the clock a certificate it trusts, if it can; and watch Mosquitto releases.

### Gaps
- Whether the clock trusts a self-signed or private-CA broker certificate when "Use TLS" is on.

## Option 8: WebSocket to a Durable Object with a secret path

### Takeaway
The security model is the same as option 4, with the clock's secret read-only. It adds two risks. A secret in the URL path is not reliably redacted, so a `?token=` parameter is safer. And a socket that has already opened, then hibernated, stays connected after its token is revoked unless our code closes it. The option only works if the clock accepts `wss://`.

### Cited Findings
- **Where auth belongs.** Cloudflare's Agents docs advise: "Keep authentication in the routing Worker, so each user can connect only to their own agent". State for each connection can be attached so that it survives hibernation (snippet only). — [Cloudflare Agents: Authentication](https://developers.cloudflare.com/agents/runtime/routing/authentication/) (snippet); [Durable Objects: WebSockets](https://developers.cloudflare.com/durable-objects/best-practices/websockets) (snippet)
- **Browsers cannot set WebSocket headers.** A search summary says Cloudflare's AI Gateway accepts a token in `sec-websocket-protocol` because "Browser WebSocket clients don't allow for custom headers". The summary did not tie the quote to a specific page, so the source is unidentified (snippet only, search on 2026-12-27). The quote is about browsers, not the clock.
- **Path redaction.** Workers Logs redacts query values by parameter name, but redacts URL paths only where parts "look like IDs or payment card numbers" (fetched). — [Cloudflare: Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)
- **Billing.** A WebSocket connect counts as one request, and incoming messages are billed at 20 to 1. — `delivery-options.md`, citing [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)

### Inferences
- **What an attacker gains:**
  - **Read:** a leaked clock secret reads one user's live frames.
  - **Write:** none, if the object ignores what the clock sends.
  - **Take over:** no.
  - **Bill:** junk connects are billed requests. A holder of a valid token can open many sockets to one object.
- **Where the secret sits:** the clock's settings, and a hash in D1 or the object's storage.
- **Transport:** `wss://`, but whether the clock checks the certificate is unknown.
- **Revoke:** delete the token row, then close any open socket tagged with that token's id. Otherwise a revoked clock keeps receiving frames until it reconnects.
- **What the provider sees:** Cloudflare sees everything.
- **Upkeep:** the same as option 4, plus the object's code.
- **Controls that would move it up:**
  - Send the secret as `?token=` rather than as a path segment, so the default rule redacts it.
  - Check it in the routing Worker before the object is called.
  - Store the token id in the socket attachment and close the socket on revoke.
  - Cap sockets per object.
  - Drop any message the clock sends.
  - Set a Spend Management limit.

### Gaps
- Whether the clock's WebSocket mode accepts `wss://`, sends any headers, or reconnects (design check 3).
- Whether a random 128-bit path segment counts as "looks like an ID" under Cloudflare's redaction heuristic.

## Ranked tables: most to least secure, for one person and for a multi-user service

### Takeaway
For one person, the old indicator app's LAN push holds the narrowest secret, and the Worker poll is the safest design that works away from home. For a multi-user service, the Worker poll with the tenant fixes is the most secure. The Worker as coded today, and cloud push, are not safe for more than one user.

### Cited Findings
- The ranks rest on the per-option findings above. Each line below follows from the cited facts in that option's section.

### Inferences
**How the options are ranked:**
1. The worst thing a leaked secret allows: taking over the clock is worse than writing fake frames, which is worse than reading usage.
2. Who can use the leak: a LAN attacker only, or anyone on the internet.
3. Whether the secret can be revoked.
4. How many third parties see the data.
5. The open network surface and the upkeep we own.
6. How exposed the bill is to a cost attack.

The criteria are weighed together, not applied in strict order. Reach can outweigh severity: a full-device secret that only works from the home LAN can rank above a read-only secret that works from anywhere, once the other criteria are counted.

The baseline matters too. In every option the device key stays on the Mac for as long as hook notifications use `notify()`. So option 1 does not add the key; what it adds is narrower. The key goes on the wire with every push, and the push path cannot use a smaller secret.

A rank marked "if" depends on a check on the real clock that has not been done.

**One person (one or two Macs):**

| Rank | Option | Why it sits here |
|---|---|---|
| 1 | Option 2: legacy indicator LAN push | The token only writes one app's frames, travels on the LAN only, and no cloud sees the data. It drops if the token also works for cloud push. |
| 2 | Option 4: Worker poll | The clock's secret only reads, and no device key is involved. It is internet-facing, Cloudflare sees the data, and today the Mac secret can also change the config and post messages. |
| 3 | Option 8: WebSocket to a Durable Object (if the clock accepts `wss://`) | It is option 4 plus a secret in the URL path that may not be redacted and sockets that survive a revoke. |
| 4 | Option 7: Mosquitto on the Mac | No cloud sees anything, but it adds a listening service on a laptop, probably plain MQTT on the LAN, and patching we own. |
| 5 | Option 1: DIY LAN push | The device key controls the whole clock and has no documented rotation. It is usable only from the LAN. The key is on the Mac in every option; here it is also sent with every push, and the push cannot use a smaller secret. |
| 6 | Option 6a: password broker (if the clock has credential fields) | Rights can be scoped, but the broker sees the data and the password is exposed if the clock skips certificate checks. |
| 7 | Option 3: cloud push | The token writes from anywhere, LaMetric sees every frame, and the path is legacy with no commitment. |
| 8 | Option 6b: secret-topic broker | Anyone who knows the topic can read it. They can also write to it if the broker allows publishing to it without a credential. There is no identity per device. |

**Multi-user service (100 to 10,000 users):**
- Options 1, 2 and 7 are not services. Each home runs its own, so no user's leak reaches another, and they keep their single-person rank inside each home. They are listed separately because they cannot merge Macs or work away from home.
- The shared services rank as follows.

| Rank | Option | Why it sits here |
|---|---|---|
| 1 | Option 4: Worker poll, with the tenant fixes, split Mac scopes, per-clock HMAC'd tokens, a rate limit on the token hash and a spend limit | Read-only clock tokens per tenant, no device key, a hard spend cap and the smallest platform surface. |
| 2 | Option 5: Lambda or another serverless host, with the same fixes | The same app model. To match what Cloudflare gives in one place, several AWS parts must be put together: IAM, CloudFront with Origin Access Control, and WAF. A bare function URL must be public (`NONE`); behind CloudFront it need not be. A hard spend cap on AWS was not researched. |
| 3 | Option 8: WebSocket to a Durable Object (if the clock accepts `wss://`) | The same as option 4 plus socket revocation and path-secret logging. More code to get right. |
| 4 | Option 6a: password broker with per-user access rules (if the clock has credential fields) | Good scoping, but one credential per user to provision, a vendor that sees all data, and connection caps that let anyone deny service to everyone. |
| 5 | Option 6b: secret-topic broker | One shared bearer link per user on a shared broker. The rules must deny wildcards. No per-device auth. |
| 6 | Option 3: cloud push | One token for every install, so any user can write to every clock. Rests on an unsourced inference. |
| Not safe | Option 4 as coded today | Every clock reads everyone's total, the cache crosses users, and any Mac can change the global config. |

**Controls that would move an option up:**
- **Option 2:** pin the certificate; confirm the token does not work for cloud push. If it does not, it holds rank 1.
- **Option 4:** split the Mac secret's rights; cap messages per tenant; reject unknown config keys; accept the poll token as Basic auth; give each clock its own token, with an overlap window when rotating; rate-limit on the token hash; set a spend limit; take `age_seconds` out of the open health route. With these, it could pass option 2 for one person who wants it to work away from home.
- **Option 8:** put the secret in `?token=`, close sockets on revoke, and cap sockets per object. With these it ties with option 4.
- **Option 7:** bind to the home network only, deny anonymous access, set read-only rules for the clock, and give the clock a certificate it trusts.
- **Option 1:** pin the certificate, use 4343 only, make the key in the app (2022+ devices) so the portal copy goes away, and put the clock on an IoT VLAN. A documented key rotation from LaMetric would move it up most.
- **Option 6a:** confirm the clock sends credentials and checks certificates; deny by default; set subscribe-only rights for the clock.
- **Option 5:** put CloudFront with Origin Access Control and WAF in front; cap concurrency; scope IAM.

### Gaps
- Two clock checks could change several ranks at once: whether the clock checks server certificates, and whether its MQTT client sends credentials.
- Whether LaMetric's cloud relays poll requests would lower options 4 and 5 for privacy. LaMetric would then see the token and the frames.

## Does a poll's token travel in the URL (and get logged) or in a Basic-auth header? What does each option force?

### Takeaway
Today's Worker forces the URL, because it reads only `?token=`. Cloudflare's own logs hide a parameter named `token` by default, but anything outside Cloudflare does not. A Basic header is possible only if the clock's poll form sends one, which one third-party source suggests for DIY HTTP Poll. WebSocket likely forces the URL, because no source shows any other setting. MQTT puts the secret in the CONNECT packet, or in the topic name if there is no password field.

### Cited Findings
- The Worker reads the token only from `url.searchParams.get("token")`. — `worker/src/index.ts` (line 120)
- Workers Logs redacts query parameters whose names contain `token`, and headers whose names contain `auth`, by default (fetched). — [Cloudflare: Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)
- The DIY HTTP Poll is shown with URL, interval, username and password fields, from one third-party source. — [ioBroker.lametric docs](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md) (via `mqtt_websocket.md`)
- Indicator poll apps send user options "in form of query parameters" (LaMetric forum post, about 11 years old). One public poll backend, last pushed 2021-03-21, reads credentials from `Authorization: Basic`. — `delivery-options.md`, citing the [LaMetric forum](https://help.lametric.com/support/discussions/topics/6000024134) and [lametric-robinhood Poll.ts](https://github.com/torreyleonard/lametric-robinhood/blob/master/src/routes/Poll.ts)
- Browser WebSocket clients cannot set custom headers. This comes from a search summary with no identified source page (snippet only), and it is about browsers, not the clock.
- No source shows any WebSocket setting on the clock other than the URL. — `delivery-options.md` (section "MQTT and WebSocket: TLS yes, credentials unknown")

### Inferences
| Option | Where the secret travels | Forced or chosen |
|---|---|---|
| Option 1: DIY LAN push | `Authorization: Basic dev:<device key>`, on the LAN | Forced by the device API |
| Option 2: legacy indicator LAN push | `X-Access-Token` header, on the LAN | Forced |
| Option 3: cloud push | `X-Access-Token` header, over the internet | Forced |
| Option 4: Worker poll, DIY HTTP Poll | Basic header if the username and password fields exist; otherwise the URL | Our choice once the clock check passes |
| Option 4: Worker poll, indicator poll app | Query parameter (old forum post), or Basic if the portal offers it | Probably forced to the URL |
| Option 5: Lambda poll | The same as option 4 | The same as option 4 |
| Option 6a: password broker | The MQTT CONNECT password field, if it exists | Depends on the clock |
| Option 6b: secret topic | The topic name, in SUBSCRIBE; visible to the broker and its logs | Forced when there is no password field |
| Option 7: Mosquitto on the Mac | The same as option 6, on the LAN | The same as option 6 |
| Option 8: WebSocket to a Durable Object | The URL: a path segment or `?token=` | Likely forced to the URL, because no source shows any other WebSocket setting; choose `?token=` |

- If the token must stay in a URL, the parameter name `token` is the best place for it. Cloudflare's default rules hide it, and a path segment is redacted only if it "looks like an ID".

### Gaps
- What LaMetric's own systems log about poll URLs, if they relay the poll.

## Which options keep the device API key on the LAN always?

### Takeaway
In transit, every option keeps the device key on the LAN. Options 3 to 8 never send it anywhere, and the repo's LAN client refuses to send it off the LAN with unchecked TLS. At rest, no current setup keeps it on the LAN only. The repo takes the key from the developer portal, so LaMetric's cloud has it, and saves it to the password manager as well.

### Cited Findings
- `save_key` tells the user to copy the key from developer.lametric.com and saves it to the Keychain and to the password manager. — `lametric/device.py` (lines 327 to 359)
- Only a key made in the app "is not synced to the Cloud" (fetched). — [LaMetric docs: Device authorization](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-authorization.html)
- `default_opener` skips certificate checks only for LAN hosts and refuses redirects. — `lametric/device.py` (lines 146 to 155)

### Inferences
- Options 3, 4, 5, 6, 7 and 8 never need the device key for delivery.
- Option 2 does not need it for push.
- Option 1 needs it on the Mac for every push.
- Every option keeps it on the Mac as long as hook notifications use `notify()`.
- To get "LAN only at rest" as well:
  1. Make the key in the LaMetric app (2022+ devices).
  2. Keep it only in the Mac's Keychain.
  3. Accept losing the password-manager backup, or keep it there on purpose.
  4. Check whether the portal still shows a key afterwards.

### Gaps
- Whether a key made in the app replaces or disables the key the portal shows. No source found.

## Which secrets can be scoped read-only or write-only?

### Takeaway
Only the clock-side secrets of options 4, 5, 6a and 8 are read-only by design. On the Mac side, the app tokens for options 2 and 3 and the publish-only broker credentials of 6a are write-only. The device key is neither. Today's Mac secret on the Worker is not write-only: it can also read and replace the config.

### Cited Findings
- The Mac secrets in `MAC_SECRETS` are accepted by `/v1/ingest`, `GET` and `PUT /v1/config` and `/v1/messages`. The poll token is accepted only by `/v1/frames`. — `worker/src/index.ts`
- Mosquitto access rules take `read`, `write`, `readwrite` or `deny` (fetched). — [mosquitto.conf(5)](https://mosquitto.org/man/mosquitto-conf-5.html)
- HiveMQ Cloud has publish-only and subscribe-only permissions (snippet). — [HiveMQ Cloud: Authentication and Authorization](https://docs.hivemq.com/hivemq-cloud/authn-authz.html) (snippet)
- The device key drives notifications, apps and state with one Basic header. — `security_multiuser_prior_art.md`, citing the [lametric/Documentation repo](https://github.com/lametric/Documentation/tree/master/reference-docs)

### Inferences
| Secret | Read-only | Write-only | Notes |
|---|---|---|---|
| Device API key (option 1, and `notify`) | No | No | Full device |
| Legacy indicator app token (option 2) | n/a | Yes, one app | May also work for cloud push (unconfirmed) |
| Cloud push token (option 3) | n/a | Yes, every install | Shared by all installs (inferred) |
| Worker poll token (options 4 and 5) | Yes | n/a | One token for both apps today |
| Worker Mac secret (options 4 and 5) | No | No, today | Fix: snapshot-write only, with config and messages under a separate owner token |
| Broker clock credential (option 6a) | Yes, through access rules | n/a | Only if the clock sends credentials |
| Broker Mac credential (options 6a and 6b) | n/a | Yes, through access rules | |
| Secret topic (option 6b) | It is the read right | Write depends on the broker allowing anonymous publish | |
| Durable Object socket secret (option 8) | Yes, if the object ignores incoming messages | n/a | |
| Cloudflare or AWS operator credentials | Can be scoped | Can be scoped | The keys to the whole service; use MFA and narrow API tokens |

### Gaps
- None beyond the clock checks named above.

## OWASP API Security Top 10 (2023): which items apply to the Worker's endpoints

### Takeaway
API1, API2, API3, API4, API5, API8 and API9 apply to the Worker. API6 applies once a sign-up flow exists. API7 and API10 do not apply, because the Worker calls no outside URL or API. The largest items are API1 for many users and API4 at any size.

### Cited Findings
- The ten 2023 items (fetched): API1 Broken Object Level Authorization; API2 Broken Authentication; API3 Broken Object Property Level Authorization; API4 Unrestricted Resource Consumption; API5 Broken Function Level Authorization; API6 Unrestricted Access to Sensitive Business Flows; API7 Server Side Request Forgery; API8 Security Misconfiguration; API9 Improper Inventory Management; API10 Unsafe Consumption of APIs. — [OWASP API Security Top 10 2023](https://api-security.owasp.org/editions/2023/en/0x11-t10)
- The Worker's code facts are listed in the option 4 section. — `worker/src/index.ts`, `worker/wrangler.toml`

### Inferences
| Item | Applies? | Where in the Worker | Fix |
|---|---|---|---|
| API1 Broken Object Level Authorization | Yes, for many users | `loadSnapshots` has no filter; config and messages are global; the frames cache key has no tenant | Add a tenant id to every query, taken from the token; key the cache by tenant |
| API2 Broken Authentication | Partly | Good: hashed secrets, constant-time compare, generic 401, fails closed. Weak: one poll token, so no per-clock revoke or rotation overlap; token in the URL; no shape check before hashing | Per-clock tokens; Basic header; two valid tokens during a rotation |
| API3 Broken Object Property Level Authorization | Minor | `checkConfig` stores unknown keys; `/v1/health` shows `age_seconds`, a signal of when the user was last active, to anyone | Reject unknown keys; remove `age_seconds` or require auth |
| API4 Unrestricted Resource Consumption | Yes | No rate limit on any route; messages per caller unbounded; on Paid, junk requests are billed. The 16 KB body cap and 24-hour message limit are good | Rate-limit on the token hash; cap messages; Spend Management limit |
| API5 Broken Function Level Authorization | Yes | Every Mac secret can change config and post messages, which are owner functions | Separate an owner scope from snapshot writes |
| API6 Unrestricted Access to Sensitive Business Flows | Not yet | It will apply to a future sign-up or device-code endpoint (automated token minting) | Rate-limit sign-up; expire codes (GitHub's device flow uses 15 minutes) |
| API7 Server Side Request Forgery | No | The Worker makes no outbound fetch | n/a |
| API8 Security Misconfiguration | Yes | The Access Bypass on a wildcard Access zone must name this hostname only; logging is on with heuristic redaction; an `http://` poll URL would send the token in clear | A Bypass for this one hostname; `redact_query_string` once the token leaves the URL; HTTPS-only poll URLs |
| API9 Improper Inventory Management | Low | `/v1` only, `workers_dev = false` (good); the health route is public | Retire `/v1` routes when `/v2` comes; keep `workers_dev` off |
| API10 Unsafe Consumption of APIs | No, today | The Worker consumes no outside API | It will apply if the Worker checks GitHub tokens for sign-in |

### Gaps
- None for the mapping itself. How severe each item is at 10,000 users depends on the tenant fixes landing.
