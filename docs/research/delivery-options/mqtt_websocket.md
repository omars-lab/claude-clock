# MQTT and WebSocket hosting for pushing small updates to a LaMetric TIME clock

All prices were read from the vendors' pages on 2026-12-27 unless a different date is given. Prices are USD unless marked EUR.

**Workload used in every worked cost below** (from the brief; the formulas let anyone redo them with other inputs):

- Per user: 1 clock connection plus 2 Mac publishers = 3 connections, open 24x7.
- Month = 30 days = 43,200 minutes = 2,592,000 seconds.
- Each Mac publishes once a minute, so 2 publishes a minute per user. Each publish is delivered once, to the clock.
- Connection-minutes per user = 3 x 43,200 = **129,600**.
- Publishes per user = 2 x 43,200 = **86,400**. Deliveries to the clock = **86,400**. Publishes plus deliveries = **172,800**.
- Payload at most 2 KB, so data per user (in plus out) is at most 172,800 x 2 KB = 345,600 KB = **0.35 GB** (decimal).

| Users | Connections | Connection-minutes / month | Publishes / month | Publishes + deliveries / month | Data in + out / month (2 KB) |
|---|---|---|---|---|---|
| 1 | 3 | 129,600 | 86,400 | 172,800 | 0.35 GB |
| 100 | 300 | 12.96 M | 8.64 M | 17.28 M | 34.6 GB |
| 10,000 | 30,000 | 1,296 M | 864 M | 1,728 M | 3,456 GB |

At 10,000 users the broker carries 1,728 M / 2,592,000 s = about **667 messages a second**, or about 1.3 MB/s at 2 KB each. This matters for plans that cap throughput.

## How a LaMetric MQTT or WebSocket app connects, and what each user must set up

### Takeaway
LaMetric documents MQTT and WebSocket only for its own no-code app, "My Data DIY", not as communication types in the developer portal's published docs. Its store listing says the clock itself connects straight to the broker or WebSocket server, with no server in the middle. The only confirmed MQTT fields are host, port, a "Use TLS" switch, topic and data format; username and password fields are not confirmed by any source found. So each user would type the broker host, port and their own topic into the app on their clock.

### Cited Findings
- LaMetric's help article lists the communication methods of My Data DIY: HTTP Poll ("the app will periodically poll an exposed URL"), HTTP Push ("pushed with data using local network URL"), MQTT Channel ("the app connects to an external MQTT Broker and a particular topic to receive data"), MQTT Discovery (Home Assistant protocol) and Web Socket ("the app connects to an external system via web sockets to receive date" [sic]). All methods except HTTP Push accept any JSON or XML; keys become variables such as `{#topic}` and `{#topic.key}`; JSON keys holding arrays are ignored. The article names no connection fields and does not say whether the device or LaMetric's cloud connects. — [LaMetric help: My Data DIY (no-code capabilities)](https://help.lametric.com/support/solutions/articles/6000268373-my-data-diy-no-code-capabilities-)
- The LaMetric store listing says: "Display data with NO-CODE and without the need for an intermediary server" and "LaMetric device will retrieve data directly via HTTP Poll, MQTT or Web Socket". It does not mention TLS or authentication. — [LaMetric Market: My Data DIY](https://apps.lametric.com/apps/my_data_diy__with_no-code_possibilities_/8942)
- A 2023 walk-through set up My Data DIY with MQTT using these fields: Type "MQTT Channel", Host "mqtt.cheerlights.com", Port "1883", Use TLS "off", Topic "cheerlights", Data Format "Any (JSON or XML)". It mentions no username, password or WebSocket field. It also notes only 10 conditional icons are allowed per app. — [jtlog: No-code LaMetric CheerLights with MQTT (2023-10-21)](https://jtlog.wordpress.com/2023/10/21/no-code-lametric-cheerlights-with-mqtt/)
- The MQTT Discovery guide has the user enter only "Host and Port" under "MQTT Config", and says it works with "any edge or cloud-based MQTT Broker". — [LaMetric help: MQTT Discovery](https://help.lametric.com/support/solutions/articles/6000276820-my-data-diy-mqtt-discovery-home-assistant-protocol-)
- LaMetric support (forum, dated only "over 2 years ago"): MQTT Discovery "is available only for LaMetric TIME devices manufactored from 2022" and needs My Data DIY v2.0.9 or later. The announcement quoted there says "Supported on TIME (production 2022+) and SKY." — [LaMetric forum thread](https://lametric.freshdesk.com/support/discussions/topics/6000069654)
- LaMetric's developer tutorial for indicator apps names only two communication types, "Local Push" and "Poll"; it does not mention MQTT or Web Socket. In Poll the app "will poll for data by itself with some predefined time interval", "in local network or from the Internet"; the suggested poll frequency is "for example 30 seconds". — [LaMetric developer docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html) (fetched)
- The "MQTT Support" feature-request thread (status "Implemented", dates shown only as relative): LaMetric Support, about 7 years ago: "currently, there is no such app or integration". Over 3 years ago a user "saw on the developer page that MQTT is coming"; Support replied "Our team is working on updates for Developer Documentation. It will be available soon." Users then point to "My Data DIY" as the app that "can use MQTT natively"; one user saw "not_connected" and was told "You might forgot to configure the port (1883)". The thread never mentions username/password, TLS or WebSocket, or says whether the device or LaMetric's cloud connects. — [LaMetric forum: MQTT Support](https://help.lametric.com/support/discussions/topics/6000019648) (fetched)
- An ioBroker guide documents the My Data DIY HTTP Poll fields: URL, poll interval (example 15 s), username and password. In poll mode "the information are requested by the LaMetric Time periodically". — [ioBroker.lametric docs: My Data DIY](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md)

### Inferences
- The clock makes an outbound connection from the user's home network. No inbound port is needed at home, but the broker or WebSocket server must be reachable from the internet (unless it runs on the home LAN).
- Per-user setup with My Data DIY: install the app on the clock, choose MQTT Channel (or Web Socket), and type host, port, TLS on, and the user's own topic (or WebSocket URL). If the app has no username or password field, the only thing that keeps one user's topic private is that the topic name is secret (for example `clocks/<random 128-bit id>`), plus a broker rule that stops clients subscribing to wildcards like `#` or `clocks/+`. This is a "secret link" model, not real per-device auth.
- If the WebSocket mode only opens a URL and listens (no way to send a subscribe or join message), it cannot use services whose protocol needs the client to join a channel first (Supabase Realtime, Pusher, Ably's own protocol). It can use a server we write that starts sending as soon as the socket opens, with the user's secret in the URL (Cloudflare Durable Objects, AWS API Gateway WebSockets).
- Brokers that only accept client certificates or tokens (AWS IoT Core default modes, Azure Event Grid) cannot be used by the clock unless the app offers those fields, which no source shows.

### Gaps
- No source confirms whether the My Data DIY MQTT form has username and password fields, a client ID field, or a WebSocket path for MQTT over WebSocket. Check the app's settings screen on a real clock.
- No source says whether the clock checks the broker's TLS certificate, sends SNI, or supports TLS 1.3.
- No published doc shows MQTT or WebSocket as a communication type in the LaMetric developer portal for custom apps; the fetched developer guide lists only Local Push and Poll, and the forum's "MQTT is coming" to the developer page was never followed by docs that I found. The brief says the portal offers them; if so, the portal's own form is the only source for its fields, and it should be checked by hand.
- Source strength: the store listing, the help article, the MQTT Discovery article, the jtlog walk-through, the developer guide and both forum threads were fetched. Nothing on LaMetric's side was taken from a snippet alone.
- The WebSocket mode's behaviour is undocumented: whether it sends anything after connecting, how it reconnects, and whether it accepts `wss://`.
- Whether MQTT Channel (as opposed to MQTT Discovery) also needs a 2022-or-later TIME is not stated.

## Where does each free tier end, and what does each option cost at 1, 100 and 10,000 users?

### Takeaway
For MQTT, the cheapest brokers on paper at 100 users are Ably ($0, under 500 MAUs) and AWS IoT Core (about $18), but neither is known to work with a clock that has only host, port, TLS and topic. Among brokers that take a plain username and password (or none), EMQX Cloud Serverless is cheapest up to about 300 users (free at 1 user, about $29 at 100); its 1,000-session cap rules it out at 10,000 users, where a VPS running Mosquitto (EUR 5.49 and up) or CloudAMQP ($999) are the fixed-price choices. HiveMQ's free tier ends at about 28 users. AWS IoT Core and Azure Event Grid cost about $1,800 a month at 10,000 users, driven by about $1 per million messages. For WebSocket, Cloudflare Durable Objects with hibernation is by far the cheapest at every size: $0 up to about 680 users on the Free plan and roughly $25 a month at 10,000 users. Cloudflare Pub/Sub (its MQTT broker) was retired on 2025-08-20, and Google IoT Core shut down on 2023-08-16.

### Cited Findings

**HiveMQ Cloud**
- The current pricing page lists only Starter and Enterprise. Starter: "From $0.34/hour" plus $0.80 per million messages, 10,000 connections, 1 MB/sec throughput, 15-day trial, 99.95% SLA, TLS, basic credentials, role-based access, topic permissions, client certificates, OAuth/JWT. — [HiveMQ pricing](https://www.hivemq.com/pricing/); [HiveMQ fully managed pricing](https://www.hivemq.com/pricing/fully-managed/)
- A HiveMQ blog post dated 2026-02-27 says Serverless "allows up to 100 connections for free". — [HiveMQ blog: Serverless vs Starter](https://www.hivemq.com/blog/hivemq-cloud-serverless-vs-starter-mqtt-iot-or-iiot)
- Serverless Free: 100 connections and 10 GB of data a month, no credit card, MQTT 3.1/3.1.1/5.0, TLS and WebSocket. — [freetier.co directory](https://freetier.co/directory/products/hivemq-cloud); [HiveMQ pricing comparison sheet](https://hivemq.atlassian.net/wiki/spaces/HCSP/pages/2753232955/HiveMQ+Cloud+Pricing+and+Feature+Comparison+Sheet) (both search snippets, undated)
- No uptime SLA on Serverless (Free and pay-as-you-go); retained messages on the free cluster expire after 3 days; going over 10 GB does not fully stop the service. — [HiveMQ community FAQ](https://community.hivemq.com/t/frequently-asked-questions-hivemq-cloud/514); [HiveMQ community: retained messages](https://community.hivemq.com/t/free-pay-as-you-go-data-retention-retained-messages/2238) (search snippets)

**EMQX Cloud**
- Serverless free each month: 1 M session minutes, 1 GB traffic, 1 M rule actions. Beyond that: $2 per million session minutes, $0.15 per GB, $0.25 per million rule actions. Session capacity "Up to 1,000", and the page warns this "is not a free allowance for 1,000 continuously connected devices". Dedicated Flex from $0.32/hour, about $234 a month. — [EMQX pricing](https://www.emqx.com/en/pricing)

**AWS IoT Core**
- $0.08 per million connection-minutes (US East example: $0.042 per device per year for 24x7). $1 per million messages for the first billion, metered in 5 KB steps, max 128 KB. Rules engine $0.15 per million rules and $0.15 per million actions. — [AWS IoT Core pricing](https://aws.amazon.com/iot-core/pricing/)
- Free tier: 12 months from account creation, 2,250,000 connection-minutes, 500,000 messages, 225,000 shadow/registry operations, 250,000 rules and 250,000 actions a month. Accounts created from 2025-07-15 instead get up to $200 of credits on a 6-month free plan. — [AWS IoT Core pricing](https://aws.amazon.com/iot-core/pricing/)
- MQTT connections last at most "1–2 weeks" (not guaranteed) with certificates or custom auth; devices must reconnect on their own. — [AWS IoT: device communication protocols](https://docs.aws.amazon.com/iot/latest/developerguide/protocols.html)

**Azure Event Grid (MQTT broker in Namespaces)**
- Retail price list, East US, Event Grid Standard: Throughput Unit $0.04 per hour; MQTT Operations first 1 M free then $1.00 per million. — [Azure retail prices API](https://prices.azure.com/api/retail/prices?$filter=serviceName%20eq%20%27Event%20Grid%27%20and%20armRegionName%20eq%20%27eastus%27)
- The pricing page shows "$-" for the prices but states: 1,000,000 free MQTT operations a month; each operation is charged per 64 KB; "Each throughput unit enables 10,000 MQTT client connections"; no extra charge for client connectivity; up to 40 throughput units per namespace. — [Azure Event Grid pricing](https://azure.microsoft.com/en-us/pricing/details/event-grid/)

**Google Cloud IoT Core**
- Retired on 2023-08-16; devices could no longer connect to its MQTT and HTTP bridges. — [The Register (2022-08-19)](https://www.theregister.com/2022/08/19/google_iot_core_axed/); [InfoQ (2022-08)](https://www.infoq.com/news/2022/08/google-iot-core-discontinued/) (search snippets). `cloud.google.com/iot-core` now redirects (301) to an IoT architecture page. — [Google Cloud](https://cloud.google.com/iot-core)

**Cloudflare Pub/Sub (MQTT)**
- A Cloudflare Developers community post by "elithrar" (shown as "2y ago"): "The Pub/Sub private beta will be ending as of August 20th, 2025" and "Customers still using Pub/Sub will be contacted directly, and we'll no longer be accepting beta sign-ups." The search snippet also said it points to Durable Objects (the Actors package) for fan-out; the fetched page did not show that part. — [Answer Overflow mirror of Cloudflare Developers forum](https://www.answeroverflow.com/m/1389361809856790701) (fetched; a community mirror, not an official changelog)
- Checked directly on 2026-12-27: `https://developers.cloudflare.com/pub-sub/` returns HTTP 301 to `/` (the docs home), and the MQTT compatibility page also lands on the docs home. The docs are gone. — [Cloudflare docs](https://developers.cloudflare.com/pub-sub/) (curl -I)
- Pub/Sub was only ever a private beta (announced May 2022) with no published pricing. — [Cloudflare blog: Announcing Pub/Sub](https://blog.cloudflare.com/announcing-pubsub-programmable-mqtt-messaging) (search snippet)

**CloudAMQP (CloudMQTT's maker)**
- Free shared plans: Loyal Lemming (LavinMQ) 40 connections, 2 M messages a month; Little Lemur (RabbitMQ) 20 connections, 1 M messages a month. $19 plans: 200 or 100 connections. Dedicated LavinMQ from $49 a month (2,500 connections), Lively Lynx $199 (10,000), Wild Wolverine $499 (20,000), Remarkable Reindeer $999 (40,000). "All clusters support MQTT." The plans page does not mention CloudMQTT. — [CloudAMQP plans](https://www.cloudamqp.com/plans.html)

**Ably**
- Pricing is now per monthly active user (MAU): Free $0 with 500 MAUs (restricted beyond that); Pro $29 a month billed yearly ($35 monthly) for 1,000 MAUs; Business $349; $0.05 per extra MAU. "Every product, every protocol, one price." — [Ably pricing](https://ably.com/pricing)
- An MAU is a unique `clientId` in a calendar month; servers are not counted; "MQTT clients count as users unless their clientId starts with `server-`". — [Ably pricing docs](https://ably.com/docs/platform/pricing)

**Pusher Channels**
- Sandbox free: 100 concurrent connections, 200k messages a day. Startup $49: 500 / 1 M a day. Pro $99: 2,000 / 4 M. Business $299: 5,000 / 10 M. Premium $499: 10,000 / 20 M. Growth $699: 15,000 / 40 M. Plus $899: 20,000 / 60 M. Growth Plus $1,199: 30,000 / 90 M. — [Pusher Channels pricing](https://pusher.com/channels/pricing/)

**Supabase Realtime**
- Free: 200 concurrent peak connections, 2 M messages a month; free projects pause after 1 week of inactivity. Pro from $25 a month: 500 connections then $10 per 1,000; 5 M messages then $2.50 per million. — [Supabase pricing](https://supabase.com/pricing)

**Cloudflare Durable Objects (WebSocket hibernation)**
- Free plan: 100,000 requests a day and 13,000 GB-s a day; SQLite-backed objects only. Paid (Workers Paid, $5 a month minimum): 1 M requests a month included then $0.15 per million; 400,000 GB-s included then $12.50 per million GB-s; duration billed on 128 MB per object; usage rounded up to the next billable unit. — [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- WebSocket billing: a new connection is one request; "There is no charge for outgoing WebSocket messages"; protocol pings are free; incoming messages count 20:1 (100 messages = 5 requests); "Durable Objects that are idle and eligible for hibernation are not billed for duration"; without the Hibernation API, duration is billed for the whole time a socket is open. — [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- Cloudflare's own worked example: 100 objects with 100 hibernating connections each, one message a minute per client, 10 ms per message = 21 M billed requests ($3.15) + 1 M GB-s ($12.50) + $5 = $20.65 a month. Without hibernation, a smaller always-on example costs $142.95 to $419.30 a month. — [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)

**AWS API Gateway WebSocket**
- $1.00 per million messages sent and received, $0.25 per million connection-minutes, messages metered in 32 KB steps, ping/pong free. Free tier: 1 M messages and 750,000 connection-minutes a month for 12 months. — [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/)

**Self-hosted Mosquitto on a VPS**
- Hetzner Cloud "Regular Performance" shared vCPU from EUR 5.49 a month excluding VAT; "Cost-Optimized" EUR 5.99 is "Currently not available". — [Hetzner Cloud](https://www.hetzner.com/cloud/)

**PubNub**
- Free $0: 200 MAUs and 1 M transactions ("reaching any one means upgrading"). Intro $25: 500 MAUs, 1.5 M transactions. Growth $98: 1,000 MAUs, 3 M transactions. $0.15 per extra MAU. "Messages count as transactions; there is no separate per-message fee." Each MAU includes 3,000 transactions, pooled. Pro is custom. The page does not mention MQTT. — [PubNub pricing](https://www.pubnub.com/pricing/)

**CloudMQTT**
- The site says "CloudMQTT is now part of CloudAMQP" and hosted MQTT "now lives on CloudAMQP", with a "How to move from CloudMQTT" link. No plans or prices are shown. — [CloudMQTT](https://www.cloudmqtt.com/)

### Inferences

#### Worked monthly costs (my arithmetic on the cited prices)

Assumption for every MQTT broker: both the publish into the broker and the delivery to the clock count as a message (or an operation), and traffic counts both directions. Where a vendor counts only one leg, the message line halves.

**HiveMQ Serverless Free** (100 connections, 10 GB)
- Connection limit: 100 / 3 = 33 users. Traffic limit: 10 GB / 0.35 GB = 28 users. **Free tier ends at about 28 users.**
- 1 user: 3 connections, 0.35 GB. **$0.**
- 100 users: 300 connections, over the free limit. Pay-as-you-go price not found (see Gaps).

**HiveMQ Starter** ($0.34 an hour x 730 hours = $248.20 a month, plus $0.80 per million messages)
- 1 user: $248.20 + 0.17 M x $0.80 = $248.20 + $0.14 = **about $248**.
- 100 users: $248.20 + 17.28 x $0.80 = $248.20 + $13.82 = **about $262**.
- 10,000 users: 30,000 connections is 3 times the 10,000 limit, and 1.3 MB/s is above the 1 MB/s cap. One Starter cluster cannot carry it. Messages alone: 1,728 x $0.80 = $1,382. Three clusters: 3 x $248.20 + $1,382 = **about $2,127**, if the load could be split; otherwise an Enterprise quote.

**EMQX Cloud Serverless** (1 M session minutes and 1 GB free, then $2 per million minutes and $0.15 per GB, cap 1,000 sessions)
- Connection limit: 1,000 / 3 = 333 users. Free minutes: 1,000,000 / 129,600 = 7.7 users. Free traffic: 1 / 0.35 = 2.9 users. **Free tier ends at about 3 users.**
- 1 user: 129,600 minutes and 0.35 GB, both inside the free amounts. **$0.**
- 100 users: minutes (12.96 M - 1 M) x $2 = $23.92; traffic (34.6 - 1) GB x $0.15 = $5.04. **About $29.**
- 10,000 users: 30,000 sessions is over the 1,000 cap, so Serverless is not possible. At Serverless rates it would be (1,296 - 1) x $2 = $2,590 + (3,456 - 1) x $0.15 = $518 = $3,108, which shows the per-minute model is costly at scale. Dedicated Flex starts at about $234 a month; the size needed for 30,000 connections was not priced (see Gaps).

**AWS IoT Core** (us-east-1, $0.08 per million minutes, $1 per million messages, ignoring the free tier)
- 1 user: 0.1296 x $0.08 = $0.01; 0.1728 x $1 = $0.17. **$0.18** (inside the 12-month free tier: $0).
- 100 users: 12.96 x $0.08 = $1.04; 17.28 x $1 = $17.28. **About $18.**
- 10,000 users: 1,296 x $0.08 = $103.68; 1,728 x $1 = $1,728 (the rate after the first billion was not confirmed, so this is an upper bound). **About $1,832.** Add a Lambda custom authorizer if the clock cannot use certificates (see the next question).

**Azure Event Grid MQTT** ($0.04 per throughput-unit hour = $29.20 a month per unit of 10,000 connections; 1 M operations free then $1 per million)
- 1 user: 1 unit $29.20; 0.17 M operations, free. **About $29.**
- 100 users: $29.20 + (17.28 - 1) x $1 = $29.20 + $16.28 = **about $45**.
- 10,000 users: 30,000 connections needs 3 units = $87.60; (1,728 - 1) x $1 = $1,727. **About $1,815.**

**Ably (MQTT adapter or Ably protocol)** (per MAU)
- If each user is 3 MAUs (clock and both Macs each have their own clientId): 1 user = 3 MAUs, **$0**; 100 users = 300 MAUs, **$0** (under 500); 10,000 users = 30,000 MAUs on Pro: $29 + 29,000 x $0.05 = **about $1,479** (yearly billing).
- If the Macs connect with a `server-` clientId, only the clock counts: 10,000 users = $29 + 9,000 x $0.05 = **about $479**. Whether Macs may honestly be counted as servers is a terms question.
- Message limits on the MAU plans were not found (see Gaps).

**CloudAMQP (managed LavinMQ / RabbitMQ with MQTT)**
- 1 user: Loyal Lemming free (40 connections, 2 M messages); 172,800 messages fits. **$0.**
- 100 users: 300 connections is over the $19 plan's 200; Passionate Puffin LavinMQ (2,500 connections) **$49**.
- 10,000 users: 30,000 connections needs Remarkable Reindeer (40,000 connections) **$999**, single node.

**Self-hosted Mosquitto**
- On one of the user's Macs: **$0**, but works only for that user and only while that Mac is awake.
- On a small VPS: **EUR 5.49 a month** at 1 and 100 users. At 10,000 users, 30,000 connections and 667 messages a second on one small server is plausible but not verified; 3.5 TB a month of traffic must fit the plan's included traffic (see Gaps).

**Cloudflare Durable Objects, one object per user, all three devices on hibernating WebSockets**
- Requests per user: 86,400 incoming Mac messages / 20 = 4,320, plus a few reconnects. Outgoing messages to the clock are free.
- Duration per user, assuming 10 ms of work per message (Cloudflare's own example figure): 86,400 x 0.01 s x 0.128 GB = 110.6 GB-s.
- Free plan ends where requests run out: per user 4,320 / 30 = 144 requests a day plus about 3 reconnects = about 147; 100,000 / 147 = **about 680 users**. Duration runs out much later (13,000 GB-s a day / 3.7 GB-s per user a day = about 3,500 users).
- 1 user: 4,320 requests and 111 GB-s a month, far under the Free plan's daily 100,000 requests and 13,000 GB-s. **$0.**
- 100 users: 432,000 requests a month (14,400 a day) and 11,060 GB-s a month (369 a day). Still inside the Free plan. **$0** (or the $5 minimum on Paid, where it is inside the included amounts).
- 10,000 users: 43.2 M + about 0.9 M reconnects (30,000 sockets x 30 a month) = 44.1 M requests; (44.1 - 1) M x $0.15 = $6.47. Duration 1,105,920 GB-s; 705,920 over the included amount, rounded up to 1 M x $12.50 = $12.50. **$5 + $6.47 + $12.50 = about $24.**
- Sensitivity: at 100 ms of work per message instead of 10 ms, duration becomes 11.06 M GB-s, about $130 more at 10,000 users.

**AWS API Gateway WebSocket** (same three-socket design; Lambda and DynamoDB not priced)
- 1 user: 0.1296 x $0.25 = $0.03; 0.1728 x $1 = $0.17. **$0.20** (free tier: $0).
- 100 users: 12.96 x $0.25 = $3.24; 17.28 x $1 = $17.28. **About $21**, plus Lambda for 8.64 M invocations.
- 10,000 users: 1,296 x $0.25 = $324; 1,728 x $1 = $1,728. **About $2,052**, plus Lambda for 864 M invocations.

**Supabase Realtime** (all three devices connected; each send and each delivery counted as a message)
- 1 user: 3 connections, 172,800 messages, inside Free (200 / 2 M). **$0**, but free projects pause after a week without activity.
- 100 users: 300 connections, over Free's 200. Pro: $25 + (17.28 - 5) x $2.50 = $25 + $30.70 = **about $56**.
- 10,000 users: $25 + (30,000 - 500) / 1,000 x $10 = $295 + (1,728 - 5) x $2.50 = $4,307.50. **About $4,628.**

**Pusher Channels** (only the clock holds a socket; Macs publish over Pusher's HTTP API; per user 2,880 publishes + 2,880 deliveries = 5,760 messages a day)
- 1 user: Sandbox, **$0**.
- 100 users: 576,000 messages a day, over Sandbox's 200k. Startup **$49**.
- 10,000 users: 57.6 M messages a day and 10,000 connections. Plus **$899** (60 M a day, 20,000 connections).

**PubNub** (3 MAUs per user; each publish and each delivery counted as a transaction = 172,800 a user a month)
- 1 user: 3 MAUs and 172,800 transactions, inside Free (200 MAUs, 1 M). **$0.** Free ends at about 5 users (1 M / 172,800).
- 100 users: 300 MAUs and 17.28 M transactions. Growth includes 3 M transactions; a plan's allowance grows only with MAUs, at 3,000 per MAU. This workload needs 172,800 / 3 = 57,600 transactions per MAU, about 19 times the allowance, so no self-serve plan fits. **Custom (Pro) quote.**
- 10,000 users: same mismatch. **Custom quote.**

**Free tier ends (computed from the free amounts above)**
- AWS IoT Core: messages 500,000 / 172,800 = **about 2 users** (connection-minutes 2,250,000 / 129,600 = 17 users), for the first 12 months only.
- AWS API Gateway WebSocket: messages 1 M / 172,800 = 5.8 and minutes 750,000 / 129,600 = 5.8, so **about 5 users**, for 12 months only.

#### Summary table (monthly, USD unless EUR)

| Option | Free tier ends at | 1 user | 100 users | 10,000 users | Clock can use it directly? |
|---|---|---|---|---|---|
| HiveMQ Serverless Free / Starter | about 28 users | $0 | about $262 (Starter) | about $2,127 (3 Starter) or Enterprise quote | Yes, if TLS and username/password work on the clock |
| EMQX Serverless | about 3 users | $0 | about $29 | not possible (1,000-session cap); Dedicated Flex from $234 | Yes, if TLS and username/password work |
| AWS IoT Core | about 2 users, first 12 months only | $0 to $0.18 | about $18 | about $1,832 | Unlikely: needs client certificate, or custom auth via Lambda |
| Azure Event Grid MQTT | 1 M operations a month | about $29 | about $45 | about $1,815 | Unlikely: needs certificate, JWT or a webhook |
| Ably | 500 MAUs | $0 | $0 | about $479 to $1,479 | MQTT adapter maybe; auth details not verified |
| CloudAMQP LavinMQ | 40 connections | $0 | $49 | $999 | Yes, if TLS and username/password work |
| Mosquitto on a VPS | n/a | EUR 5.49 | EUR 5.49 | EUR 5.49 or more (capacity not verified) | Yes |
| Cloudflare Durable Objects (WebSocket) | about 680 users on the Free plan | $0 | $0 | about $24 | Yes, if the clock's WebSocket mode accepts `wss://` with a secret in the URL |
| AWS API Gateway WebSocket | about 5 users, first 12 months only | $0 to $0.20 | about $21 + Lambda | about $2,052 + Lambda | Yes, same condition |
| Supabase Realtime | 200 connections / 2 M messages | $0 | about $56 | about $4,628 | No: needs a channel-join message |
| Pusher Channels | 100 connections / 200k a day | $0 | $49 | $899 | No: needs a subscribe message |
| PubNub | about 5 users (1 M transactions) | $0 | custom quote | custom quote | No known MQTT; needs its own protocol |
| CloudMQTT | folded into CloudAMQP (see that row) | n/a | n/a | n/a | n/a |
| Cloudflare Pub/Sub | retired 2025-08-20 (community post) | n/a | n/a | n/a | n/a |
| Google IoT Core | retired 2023-08-16 | n/a | n/a | n/a | n/a |

#### Other inferences
- Messages, not connections, drive cost for every per-message vendor. 1,728 M messages a month at about $1 per million is about $1,700 at 10,000 users. Cloudflare avoids this because outgoing WebSocket messages are free and incoming ones count 20:1.
- Halving the message rate (only publish when the value changes, or one Mac per user) roughly halves every per-message bill.
- For MQTT specifically, the only cheap path to 10,000 users is a broker we run (Mosquitto or similar on a VPS) or a fixed-price dedicated plan (CloudAMQP $999, EMQX Dedicated). The managed pay-per-use MQTT brokers cost $1,800 or more a month at that size.
- MQTT keepalive pings were not counted. EMQX and HiveMQ meter traffic in GB, so pings add a little traffic; AWS and Azure do not appear to bill pings as messages, but this was not confirmed.

### Gaps
- HiveMQ Serverless pay-as-you-go price per connection or per GB was not found; the 2026 pricing page no longer lists Serverless at all. The 100-connection / 10 GB free figures come from undated third-party and wiki snippets, plus the 2026-02-27 blog for "100 connections".
- AWS IoT Core message rate after the first billion messages, and whether a publish plus its delivery count as two messages, were not confirmed on the page.
- Azure: whether MQTT keepalive pings, connects and subscribes count as billable MQTT operations was not confirmed. The pricing page shows "$-"; the figures come from the retail price API.
- EMQX Dedicated Flex price for 30,000 connections was not found.
- Ably message and connection limits on the Free and Pro MAU plans (the limits page) were not read.
- Mosquitto capacity on a EUR 5.49 VPS for 30,000 TLS connections, and Hetzner's included traffic for that plan, were not verified.
- AWS API Gateway WebSocket limits (from memory, not verified this session): a 2-hour maximum connection time and a 10-minute idle timeout. If true, the clock would need to reconnect at least every 2 hours. Lambda and DynamoDB costs were not priced.
- PubNub's pricing page does not mention MQTT; whether PubNub offers an MQTT bridge, and how it counts a publish plus a delivery as transactions, were not confirmed.
- CloudMQTT shows no notice about whether new sign-ups are still taken; the site only says it is "now part of CloudAMQP".
- Cloudflare Pub/Sub's end date comes from a community post (mirrored on Answer Overflow), not an official changelog. The docs' 301 redirect to the docs home, seen directly, supports that it is gone.

## Can per-user topic isolation be done without running our own auth service?

### Takeaway
Yes on brokers that accept a username and password and support topic rules with a username placeholder: EMQX (`${username}` in ACL topics), Mosquitto (`%u` pattern lines), and HiveMQ (one topic permission per credential on Serverless). AWS IoT Core and Azure Event Grid have good built-in per-client topic rules, but they expect client certificates or tokens, so a clock with only a password would need a Lambda or webhook authorizer, which is our own auth service. If the clock app has no username field at all, isolation falls back to a secret, unguessable topic name.

### Cited Findings
- EMQX Cloud default authorization: rules per Client ID, Username or All Users; topics support `${clientid}`, `${username}` and `${client_attrs.NAME}` (example `xx/${username}/report`); a placeholder must fill a whole topic level. Default mode is blacklist (unmatched operations allowed), so isolation needs a deny-all `#` rule; the one-click whitelist switch "is not supported on Serverless deployments". Rule cap is "twice the number of deployment connections" up to 100,000. — [EMQX Cloud default authorization](https://docs.emqx.com/en/cloud/latest/deployments/default_authz.html)
- EMQX Serverless authentication: password authentication (default) and X.509 certificates are supported; extended auth (HTTP, MySQL, PostgreSQL, Redis) and JWT are not. — [EMQX Cloud authentication overview](https://docs.emqx.com/en/cloud/latest/deployments/auth_overview.html)
- HiveMQ Serverless: basic access control, publish, subscribe, or both, on a topic filter, but each MQTT login can hold only one permission (paraphrased from the post); no limits on QoS, retained messages or shared subscriptions; multiple roles per client is a Starter feature. — [HiveMQ blog (2026-02-27)](https://www.hivemq.com/blog/hivemq-cloud-serverless-vs-starter-mqtt-iot-or-iiot)
- HiveMQ credentials are made in the cluster's Access Management tab; TLS port 8883 is the default. — [HiveMQ blog: implementing MQTT in JavaScript](https://www.hivemq.com/blog/implementing-mqtt-in-javascript/) (search snippet)
- Mosquitto: `pattern [read|write|readwrite|deny] <topic>` with `%u` (username) and `%c` (client ID); the substitution must be the whole topic level; pattern lines apply to all users. `password_file` built with `mosquitto_passwd`; `allow_anonymous false` limits connections to listed users; the file reloads on SIGHUP. TLS needs `certfile` and `keyfile`; `protocol websockets` serves MQTT over WebSocket. — [mosquitto.conf(5)](https://mosquitto.org/man/mosquitto-conf-5.html)
- AWS IoT Core: thing policy variables such as `${iot:Connection.Thing.ThingName}` let one policy apply to every device; the client ID must match the thing name. — [AWS IoT thing policy variables](https://docs.aws.amazon.com/iot/latest/developerguide/thing-policy-variables.html)
- AWS IoT Core authentication: MQTT on 8883 needs an X.509 client certificate; MQTT with custom authentication (username/password via a Lambda authorizer) is on port 443 with ALPN `mqtt` under the default endpoint, or any Secure MQTT port through configurable endpoints. All traffic uses TLS 1.2 or 1.3. — [AWS IoT device communication protocols](https://docs.aws.amazon.com/iot/latest/developerguide/protocols.html)
- Azure Event Grid: topic templates support `${client.authenticationName}` and `${client.attributes.x}`, so each client in a group can publish or subscribe only to its own topic (example `segment1/+/segment3/${client.authenticationName}`). A topic space holds up to 10 templates. — [Azure Event Grid topic spaces (updated 2026-08-27)](https://learn.microsoft.com/en-us/azure/event-grid/mqtt-topic-spaces)
- Azure Event Grid authentication: certificates (mTLS), Microsoft Entra JWT, OAuth 2.0 JWT from an OIDC provider, or a custom webhook "such as a webhook or an Azure function that you control" that can check "username and password pairs". No built-in username/password store is listed. — [Azure Event Grid MQTT client authentication (updated 2026-08-27)](https://learn.microsoft.com/en-us/azure/event-grid/mqtt-client-authentication)
- Ably counts MQTT clients as users unless their clientId starts with `server-`. — [Ably pricing docs](https://ably.com/docs/platform/pricing)

### Inferences
- Simplest isolation with no auth service: on EMQX or Mosquitto, give each user one username and password, add one rule `clocks/${username}/#` (or `pattern readwrite clocks/%u/#`), and deny everything else. The clock gets read-only rights; the Macs get write rights. On EMQX Serverless the deny-all rule must be added by hand.
- On HiveMQ Serverless, the one-permission-per-credential rule means each user needs at least two credentials (a publish credential for the Macs and a subscribe credential for the clock), and every new user needs a new credential made in the console or by API. That is provisioning work, not an auth service, but it is still a step per user.
- On AWS IoT Core and Azure Event Grid, a password-only clock needs a Lambda authorizer or a webhook. That is a small service we own, and it adds a failure point and per-connect cost.
- Without a username field on the clock, any broker works with a secret topic like `clocks/<128-bit random id>`, plus a rule that forbids subscribing to `#` and `clocks/+`. Anyone who learns the topic can read it. The Macs can still use real credentials with publish-only rights, so no one can write to another user's clock.
- Cloudflare Durable Objects: the secret goes in the WebSocket URL (`wss://.../u/<secret>`), the Worker maps it to that user's object, and each object holds only that user's sockets. Isolation comes from the routing, with no separate auth service.
- TLS: HiveMQ, EMQX, AWS and Azure all run TLS; the jtlog walk-through shows the clock app has a "Use TLS" switch. Whether the clock checks certificates is unknown.

### Gaps
- Whether HiveMQ Serverless has an API to create credentials (needed to add users without the console) was not checked.
- Whether EMQX Serverless allows the deny-all `#` rule and the `${username}` rules together, and its cap on authentication entries, was not confirmed for Serverless specifically.
- How Ably's MQTT adapter maps username/password to API keys or tokens, and whether channel rights can be set per key without a token server, was not researched.
- No source confirms the clock app can send a username and password (see the first question).

## When is push worth it compared with a plain HTTP poll every 30-60 seconds?

### Takeaway
For data that changes about once a minute, a 30-60 second poll gives almost the same freshness as push, needs no always-open connection, and works with LaMetric's documented Poll mode and with any cheap HTTP host. Push is worth it only when updates are event-driven and seconds matter (for example "a session needs your input"), or to avoid the delay of up to one poll interval. Push also brings 24x7 connections, reconnects, and broker setup per user.

### Cited Findings
- LaMetric's documented developer communication types are Local Push and Poll. In Poll the app "will poll for data by itself", locally or from the internet, at a set "Poll frequency" (the guide suggests "for example 30 seconds"); Poll suits data that "requires authentication or additional user parameters". — [LaMetric developer docs: First Indicator App](https://lametric-documentation.readthedocs.io/en/latest/guides/first-steps/first-lametric-indicator-app.html) (fetched)
- My Data DIY HTTP Poll has URL, poll interval (example 15 s) and username/password fields, and the clock requests the data itself. — [ioBroker.lametric docs](https://github.com/klein0r/ioBroker.lametric/blob/master/docs/en/my-data-diy.md)
- Long-lived MQTT connections drop for many reasons (Wi-Fi, ISP, service updates, load balancers), and clients "must implement strategies for detecting disconnections and reconnecting". — [AWS IoT device communication protocols](https://docs.aws.amazon.com/iot/latest/developerguide/protocols.html)
- Durable Objects without hibernation bill duration for the whole time a socket is open (Cloudflare examples: $142.95 to $419.30 a month); with hibernation, idle sockets cost nothing. — [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)

### Inferences

#### Arithmetic: poll versus push volume per user per month
- Poll every 30 s: 43,200 x 60 / 30 = 86,400 clock requests. Poll every 60 s: 43,200 requests. Macs still send 86,400 updates (2 a minute) in both cases.
- Push: 86,400 deliveries to the clock (one per Mac update), plus the 86,400 Mac updates, plus 3 open connections all month.
- So at 2 updates a minute, a 30 s poll and push move about the same number of messages. A 60 s poll moves half as many on the clock side.
- Staleness: a poll every 30 s adds 0-30 s of delay (15 s on average); every 60 s adds 0-60 s (30 s on average). Push adds about none.

#### Other inferences
- Push saves requests only when updates are rarer than polls. With updates every 30 s per user, push saves nothing; it pays off when the Macs send only on change and changes are rare but urgent.
- Push is worth it when: (1) a change must show within seconds (an alert); (2) updates are bursty, so a poll would mostly fetch nothing; (3) the cheapest host bills open sockets near zero (Cloudflare hibernation), so the 24x7 connection is free.
- Poll is better when: (1) the clock's MQTT or WebSocket auth fields are unknown or weak (Poll has documented username/password); (2) the setup per user must be one URL; (3) a delay of up to 30-60 s is fine, which matches a once-a-minute update.
- A hybrid is possible: poll for the routine status, and use LaMetric's notification API for urgent alerts.

### Gaps
- The minimum poll interval the LaMetric Poll mode allows was not found. The developer guide says the app polls "by itself" and does not mention LaMetric's cloud, which suggests the clock polls, but it does not say so outright.
- HTTP hosting prices for the poll endpoint (Workers, KV, Lambda) were outside this note's scope and were not fetched.
- How the clock's MQTT and WebSocket clients behave on reconnect (backoff, battery or memory limits) is undocumented.
