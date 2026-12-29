# Serverless hosting for the LaMetric clock's ingest and poll endpoints (late 2026)

Research date: 2026-12-27. Every source below was fetched on that date (through a fetch tool that
summarises the page), unless it is marked "search snippet". Three fetches were partial: the Cloud Run
page was read to 100,000 of its 120,435 characters; the DynamoDB and Lambda price tables did not
render, so their figures come from the pages' worked examples. Cloudflare and Vercel pages give their
own last-changed date; the date is shown where the page had one. Prices are USD, list price, the
cheapest US region.

**Workload model used in every table** (a 30-day month):

| Item | Per Mac | Per user (2 Macs) | 100 users | 10,000 users |
|---|---|---|---|---|
| Ingest calls (1 per 60 s) | 1,440/day, 43,200/mo | 2,880/day, 86,400/mo | 288,000/day, 8.64M/mo | 28.8M/day, 864M/mo |
| Clock polls, every 30 s | n/a | 2,880/day, 86,400/mo | 8.64M/mo | 864M/mo |
| Clock polls, every 60 s | n/a | 1,440/day, 43,200/mo | 4.32M/mo | 432M/mo |
| **All calls, poll 30 s** | | **5,760/day, 172,800/mo** | 576,000/day, **17.28M/mo** | 57.6M/day, **1,728M/mo** (about 667 per second) |
| **All calls, poll 60 s** | | **4,320/day, 129,600/mo** | 432,000/day, **12.96M/mo** | 43.2M/day, **1,296M/mo** (500 per second) |
| Poll data out (2 KB each, poll 30 s) | | 173 MB/mo | 17 GB/mo | 1.73 TB/mo |

The cron (every 10 minutes) adds 144 calls a day per deployment, which changes nothing. If one clock
runs both apps the skeleton serves (`claude` and `quotes`), each app polls on its own, so the poll
rows double.

Assumptions named once, used below: a call uses **2 ms of CPU** (small JSON merge, SHA-256 of a
token); a function that waits on a database is alive for **20 ms**; a Lambda is **128 MB billed for
10 ms**; a frames poll reads **about 4 database rows** (the user's 2 Macs, the config row, the
messages). These are estimates, not measured. They move the CPU and memory lines only, which are
small next to the per-request and per-write lines in every option.

## Key question 1: Request and storage math per option, when each leaves its free tier, and monthly cost at 1, 100 and 10,000 users

### Takeaway
Cloudflare Workers is the cheapest option at every size: free up to about 17 users (poll 30 s) or 23
users (poll 60 s), then $5 to $7 a month at 100 users, and $1,256 to $1,403 a month at 10,000 users
with the skeleton's D1 design as written. Lambda with DynamoDB, Vercel and Cloud Run land in a similar
band at 10,000 users (about $750 to $1,560, with Lambda at the top); Supabase and Deno Deploy cost two
to three times as much, and API Gateway in front of Lambda doubles the AWS bill. At 10,000 users the
cost is set by the **number of ingest writes** and the **number of polls**, not by CPU or storage, so
cutting the ingest rate (a 5-minute heartbeat plus a send on change) takes Cloudflare to about $330 to
$477 and saves more than switching providers. A Durable Object holding snapshots only in memory looked
cheaper but does not work: an idle object is put to sleep after 10 s and its memory is discarded.

### Cited Findings

**Cloudflare Workers, D1, KV, Durable Objects, Cache API** (pricing page dated 2026-12-21)
- Workers Free: 100,000 requests per day, 10 ms CPU per call. Workers Paid: $5.00 a month minimum,
  10 million requests a month included then $0.30 per million, 30 million CPU ms included then $0.02
  per million CPU ms, no charge for duration — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- A Free account over its daily limit gets Error 1027 until the reset at midnight UTC; a route can be
  set to fail open or fail closed. Free has 5 cron triggers per account — [Cloudflare Workers limits, dated 2026-12-22](https://developers.cloudflare.com/workers/platform/limits/)
- D1 Free: 5 million rows read and 100,000 rows written per day, 5 GB storage. D1 Paid: 25 billion
  rows read and 50 million rows written a month included, then $0.001 per million rows read and $1.00
  per million rows written; storage 5 GB included, then $0.75 per GB-month — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- KV Free: 100,000 reads and 1,000 writes per day, 1 GB stored. KV Paid: 10 million reads and 1 million
  writes a month included, then $0.50 per million reads and $5.00 per million writes — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- KV allows 1 write per second to the same key on both plans; the minimum `cacheTtl` is 30 seconds — [Cloudflare KV limits, dated 2026-10-30](https://developers.cloudflare.com/kv/platform/limits/)
- Durable Objects run on the Free plan, but only the SQLite-backed kind. Free: 100,000 requests per day,
  13,000 GB-s duration per day, 5 million SQLite rows read and 100,000 written per day, 5 GB. Paid: 1
  million requests a month then $0.15 per million; 400,000 GB-s then $12.50 per million GB-s; SQLite
  rows priced like D1; stored data $0.20 per GB-month. Duration is charged for 128 MB per object
  whether used or not. Requests include HTTP requests, RPC sessions, WebSocket messages (20 incoming
  messages bill as 1 request) and alarms; each `setAlarm()` is one row written — [Durable Objects pricing, dated 2026-12-23](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- Durable Objects' own example "1.5M requests and 1,000,000 seconds active" costs $5.15 a month, which
  shows duration is counted on active seconds, not wall-clock time for the month — [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- An idle Durable Object that meets the hibernation criteria is hibernated after 10 seconds of
  inactivity, and "the in-memory state is discarded"; one that cannot hibernate is evicted after 70 to
  140 seconds. An object "incurs charges only when it is actively running in-memory"; idle,
  non-hibernateable time is billed; hibernated time is not listed as billed. The page advises writing
  state to storage as you go — [Durable Object lifecycle, dated 2026-12-22](https://developers.cloudflare.com/durable-objects/concepts/durable-object-lifecycle/)
- Cloudflare Pages Free: 500 builds a month, 1 build at a time, 20,000 files per site. Requests to Pages
  Functions count toward the Workers request quota and CPU limits — [Cloudflare Pages limits, dated 2026-11-28](https://developers.cloudflare.com/pages/platform/limits/)
- Cache API has no price of its own. A cache hit served by a Worker is still billed as a Worker
  request; only the CPU is saved. "Workers run before the Cloudflare cache," so caching a request
  still costs — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- Cron triggers are billed as ordinary requests and CPU — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)

**Cloudflare R2** (dated 2026-12-15)
- Free: 10 GB-month, 1 million Class A (writes) and 10 million Class B (reads) a month, egress free.
  Paid: $4.50 per million Class A, $0.36 per million Class B; storage $0.0185 per GB-month from
  2027-01-01 (was $0.015) — [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)
- The R2 pricing page does not say whether reads served from the Cloudflare cache on a custom domain
  skip the Class B charge — [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/)

**AWS Lambda (function URL) and DynamoDB on-demand** (no date on either page; footer says 2026)
- Lambda: 1 million requests and 400,000 GB-s a month free; $0.20 per million requests; $0.0000166667
  per GB-s (x86). The page lists no separate charge for function URLs. Data out to the internet is
  billed at EC2 transfer rates — [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/)
- The Lambda page does not say whether the free tier is "always free" or 12 months — [AWS Lambda pricing](https://aws.amazon.com/lambda/pricing/)
- DynamoDB on-demand (us-east-1): $0.625 per million write request units and $0.125 per million read
  request units. 1 write unit covers 1 KB (rounded up); 1 read unit covers a 4 KB strongly consistent
  read, an eventually consistent read is half. Storage $0.25 per GB-month, first 25 GB free. The free
  tier's 25 WCU and 25 RCU are for provisioned capacity; on-demand requests have no free allowance — [DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/)
- API Gateway HTTP APIs: $1.00 per million for the first 300 million a month, then $0.90 per million;
  REST APIs from $3.50 per million. The free tier of 1 million HTTP API calls a month lasts "up to 12
  months" and is "only available to new AWS customers" (figures from the page's worked examples) — [API Gateway pricing](https://aws.amazon.com/api-gateway/pricing/)

**Vercel Functions** (fair-use page dated 2026-12-15)
- Hobby: 1 million invocations, 4 hours Active CPU, 360 GB-hours provisioned memory, 10 GB Fast Origin
  Transfer, 100 GB Fast Data Transfer a month. Pro: $20 a month with $20 of usage credit; $0.60 per
  million invocations, Active CPU from $0.128 per hour, provisioned memory from $0.0106 per GB-hour — [Vercel pricing](https://vercel.com/pricing); [Vercel fair use guidelines](https://vercel.com/docs/limits/fair-use-guidelines)
- Vercel's listed key-value store is "Global Config": Hobby 50,000 reads and 250 writes a month; Pro $3
  per million reads and $1 per 100 writes — [Vercel pricing](https://vercel.com/pricing)

**Netlify Functions**
- Free plan: 300 credits. Web requests cost 2 credits per 10,000 ($0.01 per 10,000); function compute
  10 credits per GB-hour ($0.07 per GB-hour); bandwidth 20 credits per GB; a production deploy 15
  credits. Personal $9 a month for 1,000 credits; Pro $20 a month for 3,000 credits — [Netlify pricing](https://www.netlify.com/pricing/)
- The page does not price Netlify Blobs or say what happens when credits run out — [Netlify pricing](https://www.netlify.com/pricing/)

**Deno Deploy and Deno KV**
- Free: 1 million requests, 10 hours Active CPU, 20 GiB egress a month; KV 1 GiB, 1 million read units
  (4 KiB) and 500,000 write units (1 KiB) a month. Pro $20 a month with 5 million requests, then $2 per
  million — [Deno Deploy pricing](https://deno.com/deploy/pricing)
- The same page carries a banner: "Deno Deploy will be sunset in April 2027" — [Deno Deploy pricing](https://deno.com/deploy/pricing)

**Supabase Edge Functions and Postgres**
- Free: 500,000 Edge Function invocations, 500 MB database, 5 GB egress, 2 active projects, 2 million
  Realtime messages a month. Pro from $25 a month with 2 million invocations, then $2 per million, and
  $10 a month of compute credit (one Micro instance) — [Supabase pricing](https://supabase.com/pricing)

**Google Cloud Run and Firebase**
- Cloud Run (request-based billing) free each month: 2 million requests, 180,000 vCPU-seconds, 360,000
  GiB-seconds. Then $0.40 per million requests, $0.000024 per active vCPU-second, $0.0000025 per active
  GiB-second. Billing counts instance time while starting, shutting down or handling at least one
  request, rounded up to 100 ms — [Cloud Run pricing](https://cloud.google.com/run/pricing)
- Firebase: Cloud Functions show "Not applicable" on the free Spark plan; on Blaze, 2 million
  invocations a month are free, then $0.40 per million. Firestore free: 1 GiB, 20,000 writes, 50,000
  reads, 20,000 deletes per day. Realtime Database free: 100 simultaneous connections, 1 GB stored, 10
  GB a month downloaded. The page sends paid Firestore prices to Google Cloud pricing — [Firebase pricing](https://firebase.google.com/pricing)

**Always-on small servers**
- Fly.io: every new account starts on the Free plan, with $1 one-time credit for 7 days, then $5 of
  usage a month once a card is added; at most 3 Machines. The smallest Machine (shared-cpu-1x, 256 MB)
  is $2.19 a month running all month — [Fly.io pricing](https://docs.fly.io/about/pricing)
- Render free web services: 750 instance hours a month, spin down after 15 minutes without inbound
  traffic, about one minute to spin up. Free Postgres expires 30 days after creation; free Key Value
  does not persist to disk — [Render free tier](https://render.com/docs/free)

**Static hosting (GitHub)**
- GitHub REST API: 5,000 requests per hour per user; secondary limits of 80 content-generating
  requests per minute and 500 per hour; writes cost 5 points of a 900-point-per-minute budget — [GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)
- GitHub Pages: soft limit of 10 builds per hour (not applied when a custom GitHub Actions workflow
  publishes), 100 GB a month soft bandwidth, 1 GB site, HTTP 429 when rate-limited — [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)

### Inferences

All figures below are worked from the cited prices and the workload model above. "M" is million.

**Where each free tier runs out** (the first limit that bites; poll 30 s / poll 60 s):

| Option | Limit that bites first | Users that fit, poll 30 s | Users that fit, poll 60 s |
|---|---|---|---|
| Cloudflare Workers Free + D1 | 100,000 requests/day: 100,000 / 5,760 = 17.4; / 4,320 = 23.1 | **17** | **23** |
| (D1 free writes alone) | 100,000 rows/day / 2,880 = 34.7 | 34 | 34 |
| Cloudflare Workers Free + KV for snapshots | 1,000 KV writes/day / 2,880 = 0.35 | **0** (not even 1 user) | 0 |
| Cloudflare Workers Paid $5, nothing over the included amounts | 10M requests/mo / 172,800 = 57.9; / 129,600 = 77.2 | 57 at $5 flat | 77 at $5 flat |
| R2 public object, Mac writes it | 1M Class A/mo / 86,400 = 11.6 | 11 | 11 |
| AWS Lambda + DynamoDB on-demand | No free on-demand requests; Lambda's 1M requests / 172,800 = 5.8 | about $0.12 for 1 user | about $0.11 |
| AWS Lambda + DynamoDB provisioned free tier (25 WCU, 25 RCU) | 2 KB writes = 2 WCU each; a user writes 2 per 60 s = 0.067 WCU/s; 25 / 0.067 = 375 users; but Lambda's 1M requests runs out first | 5 | 7 |
| Vercel Hobby | 1M invocations / 172,800 = 5.8; / 129,600 = 7.7 | 5 | 7 |
| Netlify Free | about 44 credits per user (34.6 for requests + 9.6 for compute at 1 GB x 20 ms); 300 / 44 = 6.8 | 6 | 9 |
| Deno Deploy Free | KV write units: 2 KB = 2 units, 172,800 per user; 500,000 / 172,800 = 2.9 | 2 | 2 |
| Supabase Free | 500,000 invocations / 172,800 = 2.9; / 129,600 = 3.9 | 2 | 3 |
| Cloud Run free | 2M requests / 172,800 = 11.6; / 129,600 = 15.4 | 11 (but needs a database) | 15 |
| Firestore free (behind Cloud Run or Functions) | 50,000 reads/day / (2,880 polls x 3 docs) = 5.8; 20,000 writes/day / 2,880 = 6.9 | 5 | 6 |
| Fly.io Free (card added, $5 usage/mo) | One always-on $2.19 Machine fits; limit is the 256 MB box, not a request count | likely 100+ (not measured) | same |

**Monthly cost table** (each line shows its arithmetic):

| Option | 1 user | 100 users, poll 30 s | 100 users, poll 60 s | 10,000 users, poll 30 s | 10,000 users, poll 60 s |
|---|---|---|---|---|---|
| Cloudflare Workers + D1 (the skeleton) | $0 (Free) | **$7.28** | **$5.89** | **$1,402.92** | **$1,256.04** |
| Cloudflare Workers + one SQLite Durable Object per user, each snapshot written to SQLite | $0 (Free) | $9.72 | $7.68 | about $1,670 | about $1,455 |
| Cloudflare Workers + D1, ingest cut to a 5-minute heartbeat plus on change | $0 | $5.11 | $5.00 | about $477 (+ the on-change writes) | about $330 |
| Cloudflare KV for every snapshot write | cannot fit on Free (writes) | about $49 | about $44 | about $5,760 | about $5,180 |
| R2 public object, Mac writes, clock reads | $0 | $34.38 | $34.38 | $4,190.94 | $4,035.42 |
| AWS Lambda URL + DynamoDB on-demand | about $0.12 | **$15.14** | **$13.73** | **$1,562.73** + data out | **$1,413.33** + data out |
| AWS API Gateway HTTP API + Lambda + DynamoDB | about $0.30 | $32.42 | $26.69 | $3,147.93 + data out | $2,609.73 + data out |
| Vercel Pro (functions only; store extra) | $0 (Hobby) | $20 (usage $12.62 inside the $20 credit) | $20 (usage $9.46) | **about $1,261** | about $946 |
| Netlify (rates from the table; store extra) | $0 | about $24 | about $18 | about $2,400 | about $1,800 |
| Supabase Pro (Edge Functions; compute upgrade extra at 10k) | $0 | $55.56 | $46.92 | $3,477 | $2,613 |
| Deno Deploy Pro (KV overage extra; sunset April 2027) | $0 | $44.56 | $35.92 | $3,466 | $2,602 |
| Cloud Run (estimate; store extra) | $0 | about $10 to $45 | about $6 to $29 | about $755 to $950 | about $583 to $780 |
| Cloudflare Pages + Functions | same as Workers (Functions are Workers requests) | same | same | same | same |

Arithmetic, Cloudflare Workers + D1 (Paid):
- 100 users, poll 30 s: requests 17.28M - 10M included = 7.28M x $0.30 = $2.18. CPU 17.28M x 2 ms =
  34.56M ms - 30M = 4.56M x $0.02 = $0.09. D1 writes 8.64M (under 50M); D1 reads 8.64M x 4 = 34.56M
  (under 25B). Total $5 + $2.18 + $0.09 = **$7.28**.
- 100 users, poll 60 s: requests 12.96M - 10M = 2.96M x $0.30 = $0.89; CPU 25.92M ms (under 30M).
  Total **$5.89**.
- 10,000 users, poll 30 s: requests 1,728M - 10M = 1,718M x $0.30 = $515.40. CPU 3,456M ms - 30M =
  3,426M x $0.02 = $68.52. D1 writes 864M - 50M = 814M x $1.00 = $814.00. D1 reads 3,456M (under 25B):
  $0. Storage 20,000 rows x 2 KB = 40 MB: $0. Total $5 + $515.40 + $68.52 + $814.00 = **$1,402.92**.
- 10,000 users, poll 60 s: requests 1,286M x $0.30 = $385.80; CPU 2,592M - 30M = 2,562M x $0.02 =
  $51.24; D1 writes $814.00. Total **$1,256.04**.
- D1 writes are 58% of the 10,000-user bill. One write per ingest is the cost driver.

Arithmetic, Durable Object per user (the Worker forwards each call to the user's object). First worked
with the snapshots held only in memory, which turned out not to be safe:
- 10,000 users, poll 30 s, memory only: Worker as above $5 + $515.40 + $68.52; DO requests 1,728M - 1M = 1,727M x
  $0.15 = $259.05; DO duration 1,728M x 5 ms (estimate) x 0.125 GB = 1.08M GB-s - 0.4M = 0.68M x $12.50
  = $8.50. Total about **$856.47**. Poll 60 s: Worker $5 + $385.80 + $51.24; DO 1,295M x $0.15 =
  $194.25; duration 0.81M - 0.4M = 0.41M x $12.50 = $5.13. Total about **$641.42**. Config and message
  writes are a few rows and change nothing.
- 100 users, poll 30 s: Worker $7.28 + DO requests (17.28M - 1M) x $0.15 = $2.44; duration 10,800 GB-s
  (under 400,000). Total **$9.72**. Poll 60 s: $5.89 + 11.96M x $0.15 = $1.79, total **$7.68**.
- Memory only does not work. A user's calls arrive about 15 s apart (4 a minute), and an idle object
  hibernates after 10 s and discards its memory (Durable Object lifecycle page), so a poll would often
  find no snapshots. Each snapshot must be written to SQLite: add 814M rows x $1.00 = $814, giving
  about **$1,670** (poll 30 s) and **$1,455** (poll 60 s), more than D1 because of the $0.15 per
  million DO requests. At 100 users the writes stay inside the included 50 million, so $9.72 and $7.68
  stand.
- The 5 ms duration per call is an estimate. If an object cannot hibernate, idle time in memory is
  billed too, which would add far more.
- On the Free plan each call costs a Worker request and a DO request, so the free ceiling is still 17
  or 23 users.

Arithmetic, ingest cut to a heartbeat every 5 minutes (each Mac 8,640 calls/mo, a user 17,280):
10,000 users, poll 30 s: requests 864M + 172.8M = 1,036.8M - 10M = 1,026.8M x $0.30 = $308.04; CPU
2,073.6M - 30M = 2,043.6M x $0.02 = $40.87; D1 writes 172.8M - 50M = 122.8M x $1.00 = $122.80. Total
**about $477**, plus whatever "on change" adds. The polls then carry 65% of the bill. Poll 60 s:
604.8M - 10M = 594.8M x $0.30 = $178.44; CPU 1,179.6M x $0.02 = $23.59; D1 $122.80; total **about $330**.
100 users, poll 30 s: 1.728M + 8.64M = 10.37M requests, 0.37M over x $0.30 = $0.11; total **$5.11**.

Arithmetic, KV for snapshot writes (Paid; a poll reads the user's 2 Mac keys): 100 users, poll 30 s:
writes 8.64M - 1M = 7.64M x $5 = $38.20; reads 17.28M - 10M = 7.28M x $0.50 = $3.64; Worker $7.28;
about **$49**. Poll 60 s: $38.20 + reads 8.64M (free) + Worker $5.89 = about **$44**. 10,000 users, poll
30 s: writes 863M x $5 = $4,315; reads 1,728M - 10M = 1,718M x $0.50 = $859; Worker $588.92; about
**$5,763**. Poll 60 s: $4,315 + 854M x $0.50 = $427 + Worker $442.04 = about **$5,184**. KV is the most expensive
Cloudflare store for this write-heavy load.

Arithmetic, R2 written straight from the Mac: 100 users: Class A 8.64M - 1M = 7.64M x $4.50 = $34.38;
Class B 8.64M (under 10M): $0. 10,000 users: Class A 863M x $4.50 = $3,883.50; Class B 854M x $0.36 =
$307.44 if no read is served from cache, total $4,190.94; poll 60 s Class B 422M x $0.36 = $151.92,
total $4,035.42. The "write-less" design costs more, not less, because R2 and
KV price a write at $4.50 to $5.00 per million, against $1.00 per million rows in D1. Each Mac would
also hold a Cloudflare write credential for the store.

Arithmetic, AWS (ingest is 2 KB, so 2 write units; a poll is a Query of 2 items plus a config get, about
1 read unit eventually consistent):
- 1 user: Lambda 172,800 requests and 216 GB-s, both free. DynamoDB 172,800 WRU x $0.625/M = $0.108;
  86,400 RRU x $0.125/M = $0.011. Total **about $0.12**.
- 100 users, poll 30 s: Lambda (17.28M - 1M) x $0.20 = $3.26; duration 21,600 GB-s (free). DynamoDB
  17.28M WRU x $0.625 = $10.80; 8.64M RRU x $0.125 = $1.08. Total **$15.14**. Poll 60 s: $2.39 + $10.80
  + $0.54 = **$13.73**.
- 10,000 users, poll 30 s: Lambda 1,727M x $0.20 = $345.40; duration 1,728M x 0.01 s x 0.125 GB =
  2.16M GB-s - 0.4M = 1.76M x $0.0000166667 = $29.33. DynamoDB 1,728M WRU x $0.625 = $1,080.00; 864M
  RRU x $0.125 = $108.00. Total **$1,562.73**, plus about 1.73 TB of data out (not priced here).
- 10,000 users, poll 60 s: $259.00 + $20.33 + $1,080.00 + $54.00 = **$1,413.33**.
- Trimming the snapshot under 1 KB halves the DynamoDB write line ($540 saved at 10,000 users).
- With API Gateway HTTP API in front (instead of a function URL): 1 user 172,800 x $1.00/M = $0.17 (or
  $0 in a new account's first 12 months). 100 users: + 17.28M x $1.00 = $17.28, total **$32.42**; poll
  60 s + $12.96, total **$26.69**. 10,000 users: 300M x $1.00 + 1,428M x $0.90 = $1,585.20, total
  **$3,147.93**; poll 60 s 300M x $1.00 + 996M x $0.90 = $1,196.40, total **$2,609.73**. A function URL
  does the same job here for no extra charge.

Arithmetic, Vercel Pro (CPU 2 ms, memory 1 GB for 20 ms with no sharing, both estimates):
- 100 users, poll 30 s: 17.28M x $0.60 = $10.37; CPU 9.6 h x $0.128 = $1.23; memory 96 GB-h x $0.0106 =
  $1.02; usage $12.62, inside the $20 credit, so $20. Poll 60 s: $7.78 + $0.92 + $0.76 = $9.46, so $20.
- 10,000 users, poll 30 s: $1,036.80 + 960 h x $0.128 = $122.88 + 9,600 GB-h x $0.0106 = $101.76 =
  **$1,261.44** (the $20 fee is paid back by the $20 credit). Poll 60 s: $777.60 + $92.16 + $76.32 =
  **$946.08**. A database (marketplace Redis or Postgres) comes on top.

Arithmetic, Netlify (table rates $1 per million requests, $0.07 per GB-hour): 100 users, poll 30 s:
$17.28 + 96 GB-h x $0.07 = $6.72, about $24 (4,416 credits, more than Pro's 3,000). Poll 60 s: $12.96 +
$5.04 = $18. 10,000 users: $1,728 + $672 = $2,400; poll 60 s $1,296 + $504 = $1,800.

Arithmetic, Supabase Pro: 100 users: $25 + (17.28M - 2M) x $2 = $25 + $30.56 = $55.56; poll 60 s $25 +
$21.92 = $46.92. 10,000 users: $25 + 1,726M x $2 = $3,477; poll 60 s $25 + $2,588 = $2,613.

Arithmetic, Deno Deploy Pro: 100 users: $20 + (17.28M - 5M) x $2 = $44.56; poll 60 s $20 + $15.92 =
$35.92. 10,000 users: $20 + 1,723M x $2 = $3,466; poll 60 s $20 + $2,582 = $2,602.

Arithmetic, Cloud Run (1 vCPU, 0.5 GiB instances; billing counts instance time while at least one
request is in flight, rounded up to 100 ms, so at a few requests per second an instance is billable
most of the time):
- 100 users, poll 30 s (6.7 requests per second): requests (17.28M - 2M) x $0.40 = $6.11. Instance
  time between 345,600 s (20 ms per request, no rounding) and about 1.74M s (67% of the month busy):
  CPU $3.97 to (1.74M - 0.18M) x $0.000024 = $37.44; memory $0 to $1.27. About **$10 to $45**. Poll 60
  s (4.5 per second): $4.38 + $1.90 to about $24.30, about **$6 to $29**.
- 10,000 users, poll 30 s (667 per second, about 13 in flight at 20 ms each, so 1 to 4 instances busy
  all month): requests 1,726M x $0.40 = $690.40; each always-busy instance 2.592M vCPU-s x $0.000024 =
  $62.21 plus 1.296M GiB-s x $0.0000025 = $3.24. About **$755 (1 instance) to $950 (4)**. Poll 60 s:
  $517.60 + the same, about **$583 to $780**. Not including the database (Firestore or Cloud SQL).

A 10,000-user service averages 500 to 667 requests per second. At that size a small always-on server
(Fly.io, a VPS) with SQLite would cost tens of dollars a month, not hundreds; per-request serverless
pricing is a poor fit for a steady, predictable load this large. This is an inference: Fly.io prices
above the 256 MB Machine were not fetched.

### Gaps
- Whether a D1 upsert on an indexed table counts as 1 or 2 rows written: not checked. If 2, the D1
  write line doubles ($1,628 at 10,000 users).
- D1's per-database write throughput limit (10,000 users means about 333 writes per second into one
  database): the D1 limits page was not fetched.
- AWS: whether accounts opened after mid-2025 still get the 12-month free tier or a credit scheme
  instead; the price of data out to the internet. Neither was on the fetched pages.
- Netlify Blobs prices, Netlify overage credit price, Vercel's marketplace Redis or Postgres prices,
  Firestore paid prices, Deno KV overage prices: not on the fetched pages.
- Cloudflare: whether a cache hit on a plain proxied zone (Cache Rules, no Worker) is free, and whether
  a cached R2 custom-domain read skips the Class B charge: not confirmed by a fetched page.
- The real CPU and wall time per call were not measured; the 2 ms and 20 ms figures are estimates.

## Key question 2: Free-tier terms that forbid this use or pause idle projects

### Takeaway
No fetched page forbids this use outright on Cloudflare, AWS, Netlify or Cloud Run. GitHub Pages
forbids running a SaaS or online business on it. Deno Deploy is being shut down in April 2027, which
rules it out. Vercel's Hobby page does not say non-commercial, but Vercel pauses a Hobby team that
goes over its limits for up to 30 days. Supabase pauses
free projects after a week of inactivity, which constant ingest should prevent. Render's free Postgres
is deleted after 30 days plus 14 days' grace.

### Cited Findings
- Deno Deploy's pricing page says "Deno Deploy will be sunset in April 2027" — [Deno Deploy pricing](https://deno.com/deploy/pricing)
- News coverage ties the sunset to the 2026-10-09 announcement that the Deno team is joining
  Cloudflare, with Deploy running six months then shutting down; no calendar date was published
  (search snippets only) — [beri.net](https://www.beri.net/article/cloudflare-deno-acquisition-deno-deploy-shutdown-six-months-runtime-one-year-workers-migration); [tech-insider.org](https://tech-insider.org/deno-team-joins-cloudflare-deploy-shutdown-2026/)
- Vercel "can pause a Hobby team that exceeds its included usage limits"; it usually must wait 30 days,
  and a paused Hobby team "doesn't resume on its own." "Functions that query DBs or APIs" are listed
  as fair use — [Vercel fair use guidelines, dated 2026-12-15](https://vercel.com/docs/limits/fair-use-guidelines)
- Vercel's Hobby plan page (dated 2026-11-12), its pricing page and its fair-use page do not say Hobby
  is personal or non-commercial only. The Hobby page lists 100 deployments a day and 1 million function
  invocations — [Vercel Hobby plan](https://vercel.com/docs/plans/hobby); [Vercel pricing](https://vercel.com/pricing); [Vercel fair use guidelines](https://vercel.com/docs/limits/fair-use-guidelines)
- Supabase: "Free projects are paused after 1 week of inactivity"; limit of 2 active projects — [Supabase pricing](https://supabase.com/pricing)
- GitHub Pages "is not intended for or allowed to be used as a free web-hosting service to run your
  online business," nor for sites "primarily directed at ... providing commercial software as a
  service (SaaS)," nor for "sensitive transactions like sending passwords" — [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)
- Netlify's Free plan is labelled "Individual"; the page states no commercial-use ban and does not say
  what happens when credits run out — [Netlify pricing](https://www.netlify.com/pricing/)
- Cloudflare Free: over 100,000 requests a day returns Error 1027 until midnight UTC (fail closed), or
  bypasses the Worker (fail open) — [Cloudflare Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
- Render: free web services spin down after 15 minutes without traffic; free Postgres expires after 30
  days, with 14 days' grace before deletion; free Key Value loses data on restart — [Render free tier](https://render.com/docs/free)
- Fly.io's free allowance needs a card on file for the $5 a month; without one there is $1 for 7 days — [Fly.io pricing](https://docs.fly.io/about/pricing)
- Firebase Cloud Functions are "Not applicable" on Spark, so functions need the paid Blaze plan
  (which has its own free allowance) — [Firebase pricing](https://firebase.google.com/pricing)

### Inferences
- Cloudflare Free fails the whole service for the rest of the UTC day once 17 to 23 users exist. A
  public multi-user service should start on Workers Paid ($5) so it never hits Error 1027.
- A Supabase project that receives an ingest every minute is unlikely to count as inactive, but the
  page does not define "inactivity."
- Vercel Hobby's pause (up to 30 days, manual restore) is a worse failure than Cloudflare's daily reset.
- GitHub Pages and gists are acceptable only for one person's own clock, not for a service for others.

### Gaps
- Vercel's Terms of Service were not read; a non-commercial rule, if any, would live there, since the
  plan pages do not state one.
- How Supabase measures "inactivity" (dashboard use, API calls, database queries) was not found.
- The terms of service of Cloudflare, AWS and Netlify were not read beyond the pricing and limits pages.

## Key question 3: Latency from a Mac's change to the clock showing it, and cold starts

### Takeaway
With ingest every 60 s, a 30-second server cache and a poll every 30 s, a change reaches the clock in
about 60 s on average and up to about 120 s in the worst case. KV adds up to 60 s or more on top, and a
static GitHub or CDN file adds its own cache time. Cloudflare Workers has no cold start worth counting
for this; Render's free tier has a one-minute cold start after 15 idle minutes.

### Cited Findings
- KV: "Changes may take up to 60 seconds or more to be visible in other global network locations";
  in the same location they are "usually immediately" visible, but "this is not guaranteed" — [How KV works, dated 2026-04-21](https://developers.cloudflare.com/kv/concepts/how-kv-works/)
- KV's minimum `cacheTtl` is 30 seconds — [Cloudflare KV limits](https://developers.cloudflare.com/kv/platform/limits/)
- Render free web services take "about one minute" to spin up after 15 idle minutes — [Render free tier](https://render.com/docs/free)
- Cloud Run bills instance start-up time under request-based billing, so a cold start is paid for — [Cloud Run pricing](https://cloud.google.com/run/pricing)
- GitHub Pages: a 10-builds-per-hour soft limit unless a custom Actions workflow publishes, and
  deployments time out after 10 minutes — [GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)

### Inferences
- Delay budget for the skeleton's design: up to 60 s for the next ingest (average 30 s) + up to 30 s
  of frames cache (average about 15 s) + up to 30 s until the next poll (average 15 s). Average about
  60 s, worst about 120 s. With a 60-second poll, the worst case is about 150 s.
- The 30-second frames cache saves almost nothing when one clock polls every 30 s: each poll arrives
  as the cached copy expires, and the hit still costs a Worker request. It saves only D1 reads, which
  cost $0.001 per million rows. Dropping the cache cuts the worst-case delay by 30 s at no real cost;
  keep it only if several clients poll the same user's frames.
- D1 and a Durable Object are strongly consistent for a single reader, so they add no delay. KV could
  show the clock a snapshot up to a minute older than the latest ingest.
- Messages (`POST /v1/messages`) show at the next poll that misses the cache: up to 30 s plus the cache
  time.
- GitHub per-minute commits cannot publish through Pages' build path (10 per hour); a gist or raw file
  read adds GitHub's CDN cache time (not measured here). Cloudflare Pages allows 500 builds a month,
  so a deploy per minute (43,200 a month per Mac) is impossible there too; a Pages site would need a
  Pages Function, which is just a Worker.
- Every option with an always-busy endpoint (more than a few users) stays warm: an ingest arrives
  every few seconds, so cold starts matter mainly for a 1-user deployment on Lambda, Cloud Run or
  Render.

### Gaps
- Lambda, Vercel, Netlify and Supabase cold-start times were not on the fetched pages.
- How often LaMetric's cloud really polls a custom app, and whether it polls from the clock or from
  LaMetric's servers, is outside this note (it sets the poll rows of every table).
- The cache time for gist raw URLs and GitHub Pages' CDN was not found on a fetched page.

## Key question 4: Storage choice and the limits that bite

### Takeaway
For this load (one tiny write per Mac per minute, data worthless after 15 minutes) the best store is
the one with the cheapest write: D1 or Durable Object SQLite ($1.00 per million rows), then DynamoDB
($0.625 per million 1 KB units, so $1.25 per million 2 KB snapshots). Keeping snapshots only in a
Durable Object's memory is not safe, because an idle object hibernates after 10 s and drops its
memory. KV ($5.00 per million) and R2 ($4.50 per million) are the worst; KV's free tier cannot hold
even one user. The static "Mac writes a public file" designs also cannot merge two Macs or drop a
silent Mac without code running somewhere.

### Cited Findings
- KV free writes: 1,000 per day; 1 write per second to the same key on every plan — [Cloudflare KV limits](https://developers.cloudflare.com/kv/platform/limits/)
- D1 and Durable Object SQLite: $1.00 per million rows written past the included 50 million a month — [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/); [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- R2 Class A: $4.50 per million; KV writes $5.00 per million — [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/); [Cloudflare Workers pricing](https://developers.cloudflare.com/workers/platform/pricing/)
- DynamoDB: a write unit covers 1 KB, rounded up — [DynamoDB on-demand pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/)
- Deno KV write units are 1 KiB — [Deno Deploy pricing](https://deno.com/deploy/pricing)
- Firestore free writes: 20,000 per day; Realtime Database free downloads: 10 GB a month, 100
  simultaneous connections — [Firebase pricing](https://firebase.google.com/pricing)
- GitHub: 500 content-generating requests per hour per user — [GitHub REST API rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)

### Inferences
- **Limits that bite, by option:**
  - Cloudflare Free: the 100,000 requests per day (17 to 23 users). Then nothing until about 57 to 77
    users on Paid, when request overage starts. D1 writes pass the included 50 million at 50M / 86,400
    = 578 users.
  - Cloudflare KV: the 1,000 free writes per day (2 Macs write 2,880). KV is fine for config, which
    changes rarely.
  - Vercel, Deno, Supabase: their 0.5 to 1 million invocations a month (2 to 7 users).
  - Firestore free: 20,000 writes and 50,000 reads a day (5 to 6 users).
  - GitHub: 2 Macs commit 120 times an hour; under one shared account the 500-per-hour limit is hit at
    4 users (500 / 120 = 4.2). Each user would need their own token and repository.
  - Realtime Database REST (Mac writes the frames JSON, clock reads `/path.json`): 10 GB / 173 MB =
    57 users (poll 30 s) or 115 users (poll 60 s) by download volume. The 100-connection limit may
    or may not count REST reads (not confirmed).
- **Why the static designs fall short:** LaMetric polls one URL per app, so the two Macs' snapshots
  must be merged before the clock reads them. With no server, one Mac must read the other's file and
  write the merged one, which races. A Mac that goes to sleep leaves its last "busy" state in the file
  forever, because nothing applies the 15-minute stale rule. The poll token can only be an unguessable
  path, and the object is public to anyone who has it.
- **The write-less designs do not save money.** Writing straight to KV or R2 trades a $1.00-per-million
  D1 row for a $4.50 to $5.00-per-million write, and gives each Mac a Cloudflare write credential. A
  Durable Object that keeps snapshots only in memory would remove the $814 D1 write line at 10,000
  users, but its memory is dropped when it hibernates 10 s after the last call, and a user's calls are
  about 15 s apart. The lever that works is fewer writes: send ingests on change plus a 5-minute
  heartbeat, which cuts writes by up to 80% (about $330 to $477 a month at 10,000 users).
- **Multi-tenant D1 must filter by user.** The skeleton's frames query, `SELECT host, ts, body FROM
  snapshots`, reads every row in the table. At 10,000 users that is 20,000 rows per poll x 864M polls =
  17.3 trillion rows a month, about $17,000 in D1 reads. The query must become `WHERE user_id = ?` on
  an index. The health query `SELECT MAX(ts) FROM snapshots` has the same problem.

### Gaps
- Whether a Mac holding an open hibernatable WebSocket to its Durable Object could keep snapshot state
  across hibernation (and get the 20-to-1 message billing) was not researched. It could make the
  in-memory design work, but it is untested.
- Whether a Cloudflare API token or R2 key can be scoped to one user's KV key or R2 object, so a Mac
  writing straight to the store could not overwrite another user's data, was not checked.
- Whether Firebase Realtime Database REST reads count toward the 100 simultaneous connections.

## Key question 5: How much of the Worker skeleton carries over to each option

### Takeaway
The pure merge and frames code (about 11 KB of the 26 KB in `worker/src`) runs unchanged on any
JavaScript or TypeScript host. The router, auth and D1 calls in `index.ts` (about 15 KB) carry over
nearly whole to a Durable Object design on Cloudflare, and need a new storage layer anywhere else. The
skeleton is single-tenant today (one secrets map, one poll token), so every option needs the same
multi-user work first.

### Cited Findings
- The skeleton keeps the latest snapshot per Mac in D1, merges them, serves frames cached for 30 s, and
  runs a cron every 10 minutes to delete expired messages; secrets are a `MAC_SECRETS` JSON map and one
  `POLL_TOKEN_SHA256` — [worker/README.md](../../../worker/README.md)
- `src/merge.ts` (6.2 KB) and `src/frames.ts` (4.6 KB) are pure functions; `src/index.ts` (15.1 KB)
  holds the router, auth, the D1 calls (`env.DB.prepare`), `caches.default` and the `scheduled` cron
  handler — [worker/src/index.ts](../../../worker/src/index.ts)
- The `Env` interface holds `DB: D1Database`, `MAC_SECRETS` and `POLL_TOKEN_SHA256`, one of each per
  deployment — [worker/src/index.ts](../../../worker/src/index.ts)

### Inferences
| Option | What carries over | What is rewritten |
|---|---|---|
| Cloudflare Workers + D1 | All of it | Multi-tenant work only: a `users` table, per-user poll tokens and Mac secret hashes in D1 (not one env secret), `WHERE user_id` on every query |
| Cloudflare Workers + Durable Object per user | merge.ts, frames.ts, auth, router; the SQL from the D1 migration runs on the object's SQLite | The D1 calls move into a DO class (snapshots, config and messages in the object's SQLite); the cron becomes a per-object alarm or stays for message clean-up |
| AWS Lambda + DynamoDB | merge.ts, frames.ts, auth helpers (Web Crypto exists in Node 20+) | Handler signature, all storage calls, cron (EventBridge), the cache (drop it) |
| Vercel or Netlify Functions | merge.ts, frames.ts, most of the router (both take a Web `Request`) | Storage (a marketplace database or Blobs), cron config, cache |
| Supabase Edge Functions | merge.ts, frames.ts, router (Deno runs TypeScript and Web APIs) | D1 calls become Postgres queries; cron via the database's scheduler |
| Cloud Run | merge.ts, frames.ts; the router under a small Node server | Storage (Firestore or Postgres), cron (Cloud Scheduler) |
| Static (R2, gist, Pages, Realtime Database) | frames.ts and merge.ts, but on the Mac | Everything server-side goes; the stale rule and the two-Mac merge have no home |
| Fly.io or a VPS | merge.ts, frames.ts; the router under a Node server; D1's SQL works on local SQLite | Deploy, process supervision, backups |

- The unit tests use a fake D1 over Node's SQLite, so they keep working on any host that keeps the
  SQL, and the pure-function tests keep working everywhere.

### Gaps
- No port was attempted; the share of code that carries over is judged from file sizes and the calls
  each file makes, not from a working build.
