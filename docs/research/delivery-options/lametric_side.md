# LaMetric TIME side: every way to get custom data onto the clock (as of late 2026)

Research date: 2026-12-27. Reading only, no keys or tokens used.

How to read the source labels:
- **Fetched** means the page was opened in full.
- **Snippet** means the claim was seen only in a search summary.
- **Code** means it was read from a GitHub repository through the GitHub API.

Sources dated before 2023 are marked **(possibly stale)**.

Where the docs disagree with what developer.lametric.com shows today, the note is marked **DOCS VS SITE**. What the site shows today, as the brief describes it:
- A new Indicator app offers four types: Poll, MQTT, Local Push and Web Socket.
- Local Push only says "Please use My Data (DIY) app in order to use local push" and gives no way forward.
- Our old indicator app still shows a cloud push URL and an access token.

## My Data (DIY) app: local push, poll, MQTT, WebSocket; does it need a developer app; can one clock run several?

### Takeaway
My Data (DIY) is LaMetric's own stock app (package `com.lametric.diy.devwidget`). It is installed from the LaMetric Market and set up in the LaMetric phone app. No developer-portal app is needed.

In local push mode the clock takes `POST /api/v2/widget/update/com.lametric.diy.devwidget/<widget-id>` on port 4343 (HTTPS, self-signed) or port 8080 (HTTP). The request uses HTTP Basic auth `dev:<device API key>` and a `{"frames":[...]}` body.

LaMetric's device-discovery reference shows the general form `/api/v2/widget/update/{:id}` on both ports. LaMetric's help pages do not give the DIY package name or the auth. Those come from open-source projects that drive real hardware, three of them updated in 2026.

Poll, MQTT and WebSocket modes make the clock itself fetch or subscribe. Those modes can read any JSON or XML and map fields to frame text.

### Cited Findings

**What the app is, and its modes**
- LaMetric's help article lists five methods for My Data DIY:
  - HTTP Poll: "the app will periodically poll an exposed URL on the Internet or a local network for data."
  - HTTP Push: "the app needs to be pushed with data using local network URL."
  - MQTT Channel: "the app connects to an external MQTT Broker and a particular topic to receive data."
  - MQTT Discovery: Home Assistant protocol.
  - WebSocket: "the app connects to an external system via web sockets."

  Article last modified 2025-01-17 (fetched). — [LaMetric help: My Data DIY (no-code capabilities)](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-)
- "All communication methods, except HTTP Push, support any JSON or XML data structures from the existing data sources."
  - JSON or XML keys become variables such as `{params.temperature.tC}` and `{id[0]}`.
  - Keys whose values are arrays are ignored.
  - Maths is allowed, for example `{apower * 0.15}`.
  - `{#}` is the raw data. `{#topic}` and `{#topic.key}` read a given MQTT topic.
  - Icons can change by rule.

  (fetched, 2025-01-17) — [LaMetric help: My Data DIY (no-code capabilities)](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-)
- The Market listing (publisher LaMetric) offers three ways in:
  - No-code: the device pulls over HTTP Poll, MQTT or WebSocket "without the need for an intermediary server". Data and Goal frames only.
  - Predefined JSON: "requires a server and coding". It uses Poll, MQTT, WebSocket, or push "within the local network". Data, Goal and Spike-chart frames.
  - MQTT Discovery.

  (fetched; the page shows no app version or date) — [LaMetric Market: My Data DIY](https://apps.lametric.com/apps/my_data_diy__with_no-code_possibilities_/8942)
- LaMetric's blog launched the four no-code methods (HTTP Poll, HTTP Push, MQTT Channel, WebSocket) on 2023-09-07, for TIME and SKY. It gives no settings detail. (fetched) — [LaMetric blog: data visualization no code](https://lametric.com/en-US/blog/data-visualization-no-code)

**Predefined (LaMetric) payload format**
- The top level is `{"frames":[...]}` with 1 to 20 frames.
- Each frame fills the screen, and frames show one after another.
- There are three frame types: simple, goal and spike-chart.
- Frame fields:
  - `icon` (optional): an id from developer.lametric.com/icons, or a base64 8x8 PNG or animated GIF.
  - `text` (optional): scrolls if too long.
  - `duration` (optional): integer ms, capped at 10 s, only for frames that do not scroll.
  - `goalData`: start, current, end. The examples also use `unit`.
  - `chartData`: an array of integers, scaled automatically.
- The examples also use `index`.
- A poll URL must answer HTTP 200 with JSON.

Article last modified 2024-11-01 (fetched). — [LaMetric help: My Data DIY](https://help.lametric.com/support/solutions/articles/6000225467-my-data-di)

**Local push: path, port and auth**

LaMetric documents only the general form of the path. Four outside sources give the DIY path in full, and they agree:

- **LaMetric device-discovery reference (API 2.3.0, undated, fetched).** The discovery response includes `"widget_update_url": "http://192.168.88.153:8080/api/v2/widget/update/{:id}"` and `"https://192.168.88.153:4343/api/v2/widget/update/{:id}"`. "LaMetric device public API is located on ports 8080 and 4343." Port 4343 is recommended as more secure. This is the only LaMetric page with the v2 widget-update path. It does not give the DIY package name or the auth. — [LaMetric docs: Device discovery](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-discovery.html)
- **lametric-relay (code; file last changed 2026-09-18; hardware: LaMetric Time LM 37X8, firmware 2.3.9).**
  - Request: `POST https://<device>:4343/api/v2/widget/update/com.lametric.diy.devwidget/<widget-id>` with `Authorization: Basic dev:<key>`. Body: `{"frames":[{"text":...,"icon":"data:image/png;base64,..."}]}`.
  - "The widget ID differs per device". The tool finds it through `GET /api/v2/device/apps`.
  - "The endpoint can answer HTTP 200 while discarding an invalid payload."

  — [nichtlegacy/lametric-relay docs/device-notes.md](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)
- **dxos plugin-lametric (code; README and design doc dated 2026-08-19, verified on real hardware).**
  - Local push uses: host `https://<device>:4343` or `http://<device>:8080`; path `/api/v2/widget/update/com.lametric.diy.devwidget/<widget>`; header `Authorization: Basic dev:<device api key>`; app "LaMetric's stock DIY app, a fixed package".
  - Setup "needs no app of your own".
  - "the widget's UUID identifies one installation of the app and is not shown anywhere in LaMetric's apps or portal". It is found through `GET /api/v2/device/apps`.
  - The app "must be set to Push mode in the LaMetric mobile app (unset, it answers ok and ignores the update)". In that state it returns `{"success":{"message":"ok"}}` and keeps showing its placeholder.
  - "every frame needs an explicit `index` (without it the device renders only the first)".
  - "the device does NOT validate the widget id, so a 2xx is not evidence anything rendered".

  — [dxos plugin-lametric README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md); [dxos LaMetric design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md); [dxos registry.yml](https://github.com/dxos/dxos/blob/main/.agents/projects/registry.yml)
- **spacebabies/lametric-power-bridge, hilli/go-lametric and dragosboca/claude-lametric (code).** All three use `http://<ip>:8080/api/v2/widget/update/com.lametric.diy.devwidget/<id>`.
  - claude-lametric's README was last changed 2026-06-30. The dates of the other two were not checked.

  — [spacebabies/lametric-power-bridge sinks/lametric.py](https://github.com/spacebabies/lametric-power-bridge/blob/main/sinks/lametric.py); [hilli/go-lametric .env.sample](https://github.com/hilli/go-lametric/blob/main/.env.sample); [dragosboca/claude-lametric config.example.toml](https://github.com/dragosboca/claude-lametric/blob/main/config.example.toml)
- **ioBroker adapter (code; docs file last changed 2024-09-06).**
  - The source defines `MY_DATA_DIY_PACKAGE = 'com.lametric.diy.devwidget'`.
  - Its docs call push "recommended". Push needs My Data DIY >= 2.0.0 and firmware >= 3.0.16, or >= 2.3.7 on models made before 2022.

  — [klein0r/ioBroker.lametric docs/en/my-data-diy.md](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md)

**DISAGREEMENT: what the push password is**
- dragosboca/claude-lametric (a Claude Code status app for LaMetric, close prior art for us; README last changed 2026-06-30) says:
  - The DIY app "shows a push URL + access token".
  - The endpoint uses Basic auth "user `dev`, password = the token".
  - "the custom Indicator App builder redirects you to it".

  — [dragosboca/claude-lametric README](https://github.com/dragosboca/claude-lametric/blob/main/README.md)
- dxos and lametric-relay use the device API key as the password.

Both may be true if the "token" the app shows is the device API key. No primary LaMetric source settles this.

**Poll mode**
- The setup has three steps: expose the data at a URL (Internet or local network), install the app, then set the URL and an update interval. (fetched, 2024-11-01) — [LaMetric help: My Data DIY](https://help.lametric.com/support/solutions/articles/6000225467-my-data-di)
- ioBroker's poll setup uses:
  - Type "HTTP Poll", Poll Interval "15 seconds" (an example value), Data Format "Predefined (LaMetric Format)".
  - For the REST API adapter it lists a "Username: `lametric`" and a password next to the URL. It also shows `?user=..&pass=..` query strings with SimpleAPI.

  (docs file last changed 2024-09-06) — [ioBroker my-data-diy.md](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md)

**MQTT mode**
- MQTT fields seen in the app (2023-10-21): Host `mqtt.cheerlights.com`, Port `1883`, a "Use TLS" toggle (off in the example), Topic `cheerlights`, and Data Format "Any (JSON or XML)".
  - At most 10 conditional icons plus one default icon.
  - "it doesn't appear possible to export, import, or share My Data DIY configuration".

  — [jtlog: No-code LaMetric CheerLights with MQTT (2023-10-21)](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/)
- MQTT Discovery (Home Assistant protocol): you enter Host and Port under "MQTT Config". It works with the TIME and SKY. (fetched, 2025-01-24) — [LaMetric help: MQTT Discovery](https://help.lametric.com/support/solutions/articles/6000276820-my-data-diy-mqtt-discovery-home-assistant-protocol-)
- MQTT Discovery needs My Data DIY v2.0.9 and works only on TIME devices made from 2022 onward. (snippet; the exact page is not confirmed, probably one of the LaMetric forum threads in the search results) — [LaMetric help forum, URL not confirmed](https://help.lametric.com/support/discussions/topics/6000019648)
- A forum user's connection stayed "not_connected" until port 1883 was set. (snippet; URL not confirmed) — [LaMetric help forum, URL not confirmed](https://lametric.freshdesk.com/support/discussions/topics/6000069654)
- LaMetric Support said hiding the app when no data arrives is "Currently, this is not supported" (about 3 years ago, so about 2023). (fetched) — [LaMetric forum: New DIY app - MQTT problem](https://help.lametric.com/support/discussions/topics/6000068612)

**WebSocket mode**
- The only detail found is "connects to an external system via web sockets to receive data". — [LaMetric help](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-)

**Per-frame behaviour seen on real hardware (lametric-relay, firmware 2.3.9)**
- These work: several frames, base64 icons, `goalData`, `chartData`, text that scrolls, and a display that stays on.
- "Per-frame `duration` is ignored by the DIY widget."
- Text formatting keys have no effect.

— [lametric-relay device-notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)

### Inferences
- For one user on one LAN, DIY local push matches what our LAN client already sends. Our client sends to `https://<ip>:4343` with Basic `dev:<device API key>`. If it posts to `/api/v2/widget/update/com.lametric.diy.devwidget/<widget-id>`, it is on the supported path. It needs no developer app and nothing published.
- DIY poll mode is the serverless, many-user path that needs no store app. Each user installs LaMetric's stock DIY app and pastes in a URL. That URL can be a per-user one, with the user's token in the query string, on a cheap edge function.
- ioBroker's setup lists a username and password next to the poll URL. This suggests the DIY poll mode has credential fields, probably HTTP Basic, but no source says how they are sent.
- Several DIY widgets on one clock is likely but not proven. The device API keys each widget under its package (`/api/v2/device/apps/:package/widgets/:id`), and the DIY widget id is per installation (dxos, lametric-relay). Both fit a design where one package holds several widgets.
- DIY MQTT mode lets each user point the clock at a public broker and a per-user topic. The clock subscribes, so no server polls. The TLS toggle exists. We found no source for username or password fields, or for QoS.
- A 2xx answer from DIY push does not prove anything was drawn. A test must also check that the app is in Push mode, that every frame has an index, and that the widget id is right.

### Gaps
- LaMetric's docs give only the general path `/api/v2/widget/update/{:id}`, in the discovery reference. They do not give the DIY package name, the auth, or which "token" the app shows. Those come from third-party code.
- No source found on the poll interval range (shortest or longest), or on the HTTP headers the DIY app sends when it polls.
- No source found on MQTT username and password, client id, QoS, or retained-message handling. No source found on the WebSocket URL form, subprotocol or auth.
- No source says whether one clock can hold several DIY widgets. A hands-on test settles it: install a second copy and look at `GET /api/v2/device/apps`.

## Indicator app local push and cloud push: still supported, deprecated, or rate limited?

### Takeaway
- **Local push for custom indicator apps is closed to new apps.** The site now sends you to My Data DIY. LaMetric's docs (v2.3.0) still show local push to a custom app at `https://<ip>:4343/api/v1/dev/widget/update/com.lametric.<id>/<ver>` with `X-Access-Token`. **DOCS VS SITE.**
- **Cloud push** is `https://developer.lametric.com/api/v1/dev/widget/update/com.lametric.<id>/<ver>` with `X-Access-Token`. The endpoint still answered HTTP requests in August 2026. We found no official deprecation notice. One third-party wiki says cloud mode was "dropped" (undated). We found no source on rate limits.

### Cited Findings
- **LaMetric's "First Indicator App" guide (API v2.3.0, undated).**
  - Push is described as "Local Push", and the example URL is `https://192.168.88.248:4343/api/v1/dev/widget/update/com.lametric.22e45a6407da88c0c938a8aaf8f7406f/1`.
  - The request is POST with `Accept: application/json`, `Cache-Control: no-cache` and `X-Access-Token: <token>`. The curl example uses `-k`.
  - Values come from the "Published V1" tab. Body: `{"frames":[{"text":"1","icon":3219}]}`.
  - Push "works best when data is not changing too often".

  (fetched) — [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- **DOCS VS SITE.** The guide above shows local push to your own indicator app. Today the portal blocks new Local Push indicator apps with "Please use My Data (DIY) app". (The brief's observation.)
- dxos tested this on hardware in 2026-08 and corrected its design: "LaMetric does not permit a custom indicator app to be pushed to locally; local push goes through their stock My Data (DIY) app, on a different API version, a different path, and a different authentication scheme." — [dxos design doc, correction 2026-08-19](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md)
  - Caveat: dxos does not say whether a local push app made years ago (like ours) still takes the v1 local path.
- **LaMetric B2B Support Team, "almost 11 years ago" (possibly stale).** "we just released new firmware 1.5.0 and we have local push feature there". "Local API mimics the one that you use to push data to cloud." (fetched) — [LaMetric forum topic 6000017564](https://help.lametric.com/support/discussions/topics/6000017564)
  - The local URL pattern `http://<lametric_ip_address>:8080/api/v1/dev/widget/update/<app_package_name>/<app_version>` was seen only in a search snippet. The page it came from is not identified, and the fetched page above does not show it.
- **Cloud push URL form (possibly stale, about 11 years old).** It is a POST to `developer.lametric.com/api/V1/dev/widget/update/<app>/<n>`, with `X-Access-Token`, `Accept: application/json` and `Cache-Control: no-cache`, and a frames body with `index`/`text`/`icon` and icons such as `i555` and `a230`. (fetched) — [LaMetric forum: Push server](https://help.lametric.com/support/discussions/topics/6000021073)
- **Is cloud push still alive?**
  - In 2026-08 dxos probed `OPTIONS https://developer.lametric.com/api/v1/dev/widget/update/<app>/<widget>`. The answer was `HTTP/2 405`, `allow: GET,PUT,POST,DELETE`, with no `Access-Control-*` header. So the endpoint is alive, but no browser can call it, because `X-Access-Token` forces a CORS preflight and the preflight is refused.
  - dxos kept a CloudTransport. It does not record a successful cloud POST.

  — [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md); [dxos README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md)
- **DISAGREEMENT: the last segment of the cloud path.** dxos writes the cloud path as `/api/v1/dev/widget/update/<app>/<widget>`. LaMetric's guide, Apprise and the old forum treat the last segment as the app version. — [dxos README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md) vs [Apprise wiki](https://github.com/caronc/apprise/wiki/Notify_lametric)
- **Apprise wiki (archived; last edited 2026-01-10; no date given for the change).** "It appears that at some point in time Lametric dropped support and usage of their cloud mode." "None of this seems to be available for the end user anymore."
  - Its cloud template is `https://developer.lametric.com/api/v1/dev/widget/update/com.lametric.{app_id}/{app_ver}`. The access token is about 86 characters and ends in `==`.

  (fetched) — [Apprise wiki: Notify_lametric](https://github.com/caronc/apprise/wiki/Notify_lametric)
- **Cloud latency (2021-02-28, possibly stale).** A Home Assistant user said a cloud push "can take 3 minutes" to reach the device. Local was "within 1 or 2 seconds" (2021-04-08). (fetched) — [HA community: local push instead of cloud push](https://community.home-assistant.io/t/lametric-time-local-push-instead-of-cloud-push/285226)

### Inferences
- Old apps seem to keep their cloud push URL and token. Our old app still shows them, and the endpoint still answers. New apps cannot get Local Push. Cloud push is a legacy path with no stated commitment from LaMetric. Do not build a many-user design on it.
- **Assumption, not sourced:** the cloud push URL seems to update one app for everyone who installed it (one app, one token, no user id in the path). If that holds, cloud push cannot send each user their own numbers unless each user publishes their own app. No source read here confirms or denies it.

### Gaps
- No official LaMetric notice of deprecation, sunset, or rate limits for cloud push.
- No test recorded in 2025 or 2026 of a successful cloud POST.
- No source on whether a legacy indicator app's local push (`/api/v1/dev/widget/update/...` on the device) still works on firmware 3.x.
- No source on whether a cloud push reaches every install of a public app the same way, or whether it can target one user.

## Poll mode (indicator app): interval, response format, headers, per-user settings, HTTPS, timeouts, caching; device or cloud?

### Takeaway
- Poll apps fetch a URL on a set interval and expect `{"frames":[...]}` JSON.
- User options in a poll app are sent as query parameters on each GET (old forum sources). OAuth2 apps get an `Authorization` header passed through.
- No official source gives the interval limits, the timeout, caching, an HTTPS requirement, or whether the request comes from the clock or from LaMetric's cloud. The hints point to the clock making the request.

### Cited Findings
- "Poll" is for data that "changes often, requires authentication or additional user parameters". The app "will poll for data by itself with some predefined time interval in local network or from the Internet".
  - The example interval is 30 s, "some reasonable amount of time".
  - The example source is a Dropbox file with `?dl=1`.
  - Poll apps are changed with "UPDATE", then a confirmation email, then a reinstall on the device.

  (fetched, v2.3.0, undated) — [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- The poll frequency field is filled in only for Poll. No options or limits are listed. Communication types listed: Poll, and "Local Push" ("Works in local network only"). (fetched, last modified 2020-09-11, possibly stale) — [LaMetric help: Indicator App](https://help.lametric.com/support/solutions/articles/6000011972-indicator-app)
- **GitHub Followers tutorial (last modified 2020-03-27, possibly stale).**
  - It uses a 1-minute poll frequency.
  - "It will start increasing polling interval exponentially on errors" (the app's backoff).
  - The OAuth2 fields are Client ID, Client Secret, Redirect URI and Scope. The server passes on the `Authorization` header it receives.
  - The URL is plain `http://...:1337`.

  (fetched) — [LaMetric help: Creating GitHub Followers App](https://help.lametric.com/support/solutions/articles/6000105072-creating-github-followers-app-for-lametric)
- **User options (forum, "almost 11 years ago", possibly stale).**
  - The LaMetric B2B Support Team, in the post marked Best Answer, said: "These options are sent with each GET request to your server in form of query parameters". The pattern given is `http://<url>?option1=value1&option2=value2`. (fetched)
  - Another thread marked "Implemented" shows user values added as query parameters (`order`, `shop`). (fetched)

  — [LaMetric forum: New options in Indicator APP](https://help.lametric.com/support/discussions/topics/6000024134); [LaMetric forum: User-definable parameters](https://help.lametric.com/support/discussions/topics/6000017562)
- **Device or cloud origin.** A forum thread says a developer must make sure the request comes from the device itself. Otherwise an IP lookup finds LaMetric's datacenter. This is a user's assumption, not an official statement. (snippet) — [LaMetric forum: Get the current location](https://help.lametric.com/support/discussions/topics/6000018568)

### Inferences
- The docs say a poll URL may be "in local network". That fits the clock doing the fetch, since a cloud fetcher could not reach a private address.
- With a per-user option (a text field), each user can give their own token. Our endpoint would get it as a query parameter, so one public poll app can serve many users with their own data. The design must allow for the token appearing in server access logs.
- If the clock does the polling, the requests come from each user's home IP. An IP allowlist will not work, and load grows with users times the poll rate (for example 10k users every 30 s is about 333 requests per second). A test that logs the source IP settles this cheaply.

### Gaps
- No source found on the shortest or longest poll interval, the request timeout, caching or ETag support, whether HTTPS is required (the examples use plain HTTP), or the User-Agent and other headers sent.
- No current (2023 or later) official page on user options or OAuth for indicator apps.

## MQTT and Web Socket for indicator apps

### Takeaway
LaMetric documents MQTT and WebSocket only for My Data DIY. No source documents the MQTT or Web Socket communication types the developer portal now offers for Indicator apps. **DOCS VS SITE.**

### Cited Findings
- LaMetric's docs list only Poll and Local Push for indicator apps. — [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html); [LaMetric help: Indicator App (2020)](https://help.lametric.com/support/solutions/articles/6000011972-indicator-app)
- LaMetric's roadmap marks My Data DIY MQTT and WebSocket support, and HA MQTT Discovery, as implemented. (snippet) — [LaMetric forum: Development Roadmap](https://help.lametric.com/support/discussions/topics/6000021790)
- MQTT in the DIY app has Host, Port, Use TLS and Topic fields, set by each user. — [jtlog 2023-10-21](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/)

### Inferences
- The indicator app's MQTT and Web Socket types probably reuse the DIY app's client. That is a guess. It is unknown whether the broker, topic and credentials are fixed by the developer or set per user. The quickest way to know is to make a test indicator app with the MQTT type on developer.lametric.com and read its form.

### Gaps
- No documentation, forum post or code found for the indicator app MQTT or Web Socket types: their fields, payload format, TLS, QoS or per-user settings.

## Publishing: private vs public, review, many users each with their own token

### Takeaway
- "Private app" shows the app only to its author. To share it, you pick a Market category.
- Publishing is confirmed by email within minutes, according to the docs and guides.
- No source describes a content review or approval time for public Market apps, or the store rules.

### Cited Findings
- "Enabling 'Private app' makes the app visible only to you; choosing 'Market Categories' distributes it to the LaMetric community." Apps can be used privately or "Shared with a limited number of users" (no number given). (fetched, 2020-09-11, possibly stale) — [LaMetric help: Indicator App](https://help.lametric.com/support/solutions/articles/6000011972-indicator-app)
- After Publish, a confirmation email arrives "no longer than two minutes" later. The app name and description show on the LaMetric Market (apps.lametric.com) and in the phone app. Custom icons you upload become available to everyone. (fetched) — [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- Private apps are found in the phone app by switching the store filter to private apps. Guides report a confirmation email within about a minute. (snippet from old community guides; which repo says which is not confirmed) — [jrubes/LaMetric README](https://github.com/jrubes/LaMetric/blob/master/README.md); [MMore/jira2lametric](https://github.com/MMore/jira2lametric)
- dxos postponed publishing a Market app until it had designed a hosted poll endpoint. — [dxos registry.yml](https://github.com/dxos/dxos/blob/main/.agents/projects/registry.yml)

### Inferences
- For 100 to 10k users there are two routes:
  - A public Market poll app with a per-user text option holding the user's token.
  - No store app at all: users install LaMetric's DIY app and paste in a per-user URL or MQTT topic.
- The DIY route avoids any store review, but each user must set it up by hand, and the setup cannot be exported or shared.

### Gaps
- No source on Market review criteria, how long approval takes, or the developer terms of use.
- No source on the user limit for "Shared with a limited number of users".

## Rate limits and fair use on LaMetric cloud; where poll requests come from

### Takeaway
No published rate limits or fair-use limits were found for any LaMetric cloud service. On where polls come from, the evidence (polls can reach LAN URLs, a forum assumption) points to the clock itself. Nothing official confirms it.

### Cited Findings
- Poll apps back off exponentially on errors. — [LaMetric help: GitHub Followers](https://help.lametric.com/support/solutions/articles/6000105072-creating-github-followers-app-for-lametric)
- Poll URLs may be "in local network or from the Internet". — [LaMetric docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html)
- Cloud push was slow (up to 3 minutes) in 2021. — [HA community](https://community.home-assistant.io/t/lametric-time-local-push-instead-of-cloud-push/285226)
- The cloud API listed in the docs covers OAuth2, Users and Icons only. It has no data-delivery endpoint and states no limits. (fetched TOC) — [LaMetric docs index](https://lametric-documentation.readthedocs.io/en/latest/)

### Inferences
- If polls come from the clock, LaMetric's cloud is not involved in delivery, and our server takes every user's polls directly. Plan for caching and a cheap 304 or short-TTL reply.

### Gaps
- No source on rate limits for cloud push, poll, or the cloud API.
- No official source on where poll requests come from.

## Device API limits: notifications vs widget updates, frame types, icon ids

### Takeaway
- **Notifications** (`POST /api/v2/device/notifications`, Basic `dev:<API key>`, port 4343 or 8080) are short-lived and can carry sound. They go in a queue by priority.
- **DIY widget updates** stay on screen in an app the user rotates to.
- The frame types are simple (`icon` + `text`), goal (`goalData`) and spike chart (`chartData`). Icons are `i<n>` (static) or `a<n>` (animated), or base64 PNG or GIF data URIs.
- Apps cannot be installed through the API on firmware 2.1.0 and later.

### Cited Findings
- **Notifications (fetched; Device API v2.x docs, undated).**
  - Endpoints: `POST`, `GET` and `DELETE /api/v2/device/notifications[/:id]` on `https://<ip>:4343`, Basic `dev:<device API key>`.
  - Fields:
    - `priority`: info, warning or critical. Critical shows even during the screensaver.
    - `icon_type`: none, info or alert.
    - `lifetime`: default 2 minutes. The example spells it `lifeTime`, which disagrees with the field table.
    - `model.frames`, `model.sound`, and `model.cycles` (default 1; 0 keeps it until dismissed).
  - Sounds: built-in ids, plus an MP3 by URL since API 2.3.0.
  - Icons: `i298` or `a120`, or `data:image/png;base64,...` or `data:image/gif;base64,...`.
  - The page states no limits on the number of frames, the queue size, or chart length.

  — [LaMetric docs: Device notifications](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-notifications.html)
- **Device Apps API (fetched).**
  - `GET /api/v2/device/apps` (API 2.1.0) lists installed apps and their widgets. This is how DIY widget ids are found.
  - Also: `PUT /api/v2/device/apps/next|prev`, `POST .../widgets/:id/actions`, and `PUT .../widgets/:id/activate` (shows a widget).
  - No widget-update endpoint is documented there.

  — [LaMetric docs: Device apps](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-apps.html)
- **Streaming API (API 2.3.0).** It starts and stops a stream, then sends LMSP frames over UDP port 9999, up to about 30 fps. The docs cover the LaMetric SKY. lametric-relay reports it works on `model=sa8` devices, while the LM 37X8 TIME returns "Resource not found". — [LaMetric docs: Streaming API](https://lametric-documentation.readthedocs.io/en/latest/reference-docs/device-stream.html); [lametric-relay device-notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)
- **Hardware notes (lametric-relay, firmware 2.3.9).**
  - The display is 37x8. The left 8x8 is full colour; text is white.
  - Usable text width is 28 px. There is no lowercase.
  - "Store icon IDs are unreliable. Some render and others show a placeholder", so the tool uses base64 icons.
  - "Apps cannot be installed through the API on firmware 2.1.0 and newer."
  - With the ambient-light screensaver on, only `critical` notifications are accepted. Others return HTTP 400.

  — [lametric-relay device-notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)
- The device answers on 8080 and 4343. It returns `401` with `WWW-Authenticate: Basic realm="global"`, `Server: Lighttpd` and `Access-Control-Allow-Origin: *`. Port 4343 has a self-signed certificate. (code/doc, 2026-08-19) — [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md)
- The device API key is under Devices on developer.lametric.com. The username is always `dev`. — [dxos README](https://github.com/dxos/dxos/blob/main/packages/plugins/plugin-lametric/README.md); [HA community 2022-08-19](https://community.home-assistant.io/t/lametric-time-local-push-instead-of-cloud-push/285226)
- A goal frame shows no text (dxos rendering note). lametric-relay reports `text` plus `goalData` works "with an empty `unit`". These two disagree. — [dxos design doc](https://github.com/dxos/dxos/blob/main/.agents/superpowers/specs/2026-08-19-lametric-design.md) vs [lametric-relay device-notes](https://github.com/nichtlegacy/lametric-relay/blob/main/docs/device-notes.md)

### Inferences
- For our display: use a DIY widget (push or poll) for the always-on usage numbers, and notifications only for events ("limit nearly reached", "session done").
- Prefer base64 icons over store ids. Give every frame an `index`. Keep to 20 frames or fewer.

### Gaps
- No official limits on text length, `chartData` length, payload size, or how fast you may push to a widget.
