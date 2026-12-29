# Privacy-law compliance (GDPR, UK GDPR, CCPA/CPRA) for each way of getting Claude Code usage onto a LaMetric TIME (as of 2026-12-27)

Scope: two scales. (a) One person shows their own usage on their own clock. (b) A service with 100 to
10,000 users, some in the EU and UK. The options are the ones in
[delivery-options.md](../../design/delivery-options.md): LAN push, LaMetric cloud push, a clock that
polls a serverless endpoint, hosted MQTT, and a WebSocket on Cloudflare Durable Objects. The snapshot
fields come from `worker/src/merge.ts`, as listed in
[security_multiuser_prior_art.md](security_multiuser_prior_art.md).

Conventions. "Fetched" means the page itself was read on 2026-12-27. "Snippet" means only a search
result summary was seen, and the claim should be checked before anyone relies on it. Each source carries
the date it shows, where it shows one. Cited Findings say what a page says. Applying the law to this
clock is under Inferences. **These notes are research, not legal advice.**

## Is the snapshot personal data, and does the household exemption cover one person using it for themselves?

### Takeaway
Yes, for a multi-user service the snapshot is personal data. It is tied to an account and a device id,
it arrives with an IP address, and its hourly tokens and state show when a person works. For one person
on their own clock, the household exemption very likely covers **that person's own** processing.
Recital 18 still keeps any provider who "provides the means" (Cloudflare, AWS, LaMetric and so on) under
the GDPR. The exemption stops covering the use when it is for work, or when one person runs it for
people outside their household.

### Cited Findings
- **Definition.** Personal data is "any information relating to an identified or identifiable natural
  person". A person is identifiable directly or indirectly by an "identifier such as a name, an
  identification number, location data, an online identifier". The list is examples, not a closed list
  (fetched). — [GDPR Art. 4](https://gdpr-info.eu/art-4-gdpr/)
- **IP addresses.** In *Breyer* (C-582/14, 2016) the CJEU held that a dynamic IP address can be personal
  data for a website operator, even if the operator cannot identify the user alone, where it has legal
  means to get the extra data held by the ISP (snippet: commentary and press summary). —
  [Inside Privacy: CJEU confirms dynamic IP addresses to be personal data](https://www.insideprivacy.com/international/cjeu-confirms-dynamic-ip-addresses-to-be-personal-data/);
  [curia page, not opened](https://curia.europa.eu/jcms/jcms/p1_236884/it)
- **Pseudonymised data after *EDPS v SRB*.** The CJEU judgment of 4 September 2025 (C-413/23 P) set
  aside the General Court's judgment on when pseudonymised data is personal data in a recipient's hands.
  Law firms read the holding differently: some say it narrows when pseudonymised data is personal data,
  others that the key parts of the EDPS appeal failed. The EDPB is reworking its pseudonymisation and
  anonymisation work in response, with a stakeholder event on 12 December 2025 (snippets only; the
  judgment itself was not fetched). — [EUR-Lex case page](https://eur-lex.europa.eu/case/EN/C_413_23_P);
  [Clifford Chance](https://www.cliffordchance.com/insights/resources/blogs/talking-tech/en/articles/2025/09/pseudonymized-data-after-edps-v-srb.html);
  [EDPB discussion paper](https://www.edpb.europa.eu/system/files/2025-12/stakeholder-event-20251212-discussion-paper_en.pdf)
- **The household exemption.** Recital 18 says the GDPR does not cover a natural person's purely personal
  or household activity with no connection to a professional or commercial activity (paraphrased; the
  fetch did not return the first sentence word for word). Its third sentence says: "However, this
  Regulation applies to controllers or processors which provide the means for processing personal data
  for such personal or household activities" (fetched). — [GDPR Recital 18](https://gdpr-info.eu/recitals/no-18/)
- **The exemption is read narrowly.** In *Ryneš* (C-212/13, 11 December 2014), under the 1995 Directive,
  the CJEU held that the household exception "must be narrowly construed". A home camera that also filmed
  a public footpath was not a purely personal activity (snippet: press release and commentary). —
  [curia press release (FR)](https://curia.europa.eu/jcms/upload/docs/application/pdf/2014-12/cp140175fr.pdf);
  [Hunton blog](https://www.hunton.com/privacy-and-cybersecurity-law-blog/cjeu-adopts-strict-approach-use-cctv)
- **What the snapshot holds.** `host`, `ts`, five-hour and seven-day percentages and reset times, today's
  tokens and estimated cost, `hourly_tokens[]`, active and waiting session counts, and `state`. The
  status-line input it is built from also carries `cwd`, `project_dir`, `transcript_path` and
  `session_id`, which are not sent. — `worker/src/merge.ts`;
  [Claude Code docs: Status line](https://code.claude.com/docs/en/statusline) (fetched by the sibling note)
- **Logs hold IPs.** Cloudflare Workers Logs record request headers and warn that "Logs can retain client
  IP addresses in headers such as `cf-connecting-ip`". Maximum retention is 7 days (fetched). —
  [Cloudflare: Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)

### Inferences
- **Why the snapshot is personal data in a service.** Each snapshot is filed under a tenant tied to a
  sign-in, for example a GitHub user id in the onboarding the sibling note suggests. That is an
  "identification number" in Art. 4(1). The device id is an online identifier. The IP address in logs is
  personal data on the *Breyer* reasoning. `hourly_tokens` and `state` together describe a person's
  working hours and whether they are at the keyboard right now. That information "relates to" the
  person by its content and its effect.
- **Removing `host` does not make the data anonymous.** Replacing the hostname (which often holds a first
  name) with a random device id is good data minimisation, but the service still links the id to an
  account. Do not lean on *EDPS v SRB* to argue otherwise: the sources disagree on its holding, and the
  service itself holds the link anyway.
- **One person, own clock, own Macs.** The person is both the controller and the only data subject. The
  purpose is personal: seeing one's own usage at home. That fits Recital 18, so the GDPR does not apply to
  what **that person** does. Three limits apply.
  - Cloudflare, AWS, LaMetric and the other hosts stay in scope as providers of "the means" (Recital 18,
    third sentence). Their own terms and DPAs apply to them, not to the person.
  - If the clock sits in an office and the usage is for work (an employer's Claude plan, or a team
    display), the "no connection to a professional ... activity" condition fails. Whoever runs it then
    has controller duties, and an employer watching staff usage is a monitoring case (see the multi-user
    question).
  - Reading data on the Mac itself is outside these three laws; see Gaps.
- **The household person who shares code.** Publishing the code on GitHub does not make the author a
  controller for other users' data, as long as each user runs their own copy against their own account.
  Running one shared endpoint for other people does.

### Gaps
- The *Breyer*, *Ryneš* and *EDPS v SRB* judgments were seen only as snippets and commentary. A checker
  should read the judgments on curia.europa.eu.
- No EDPB or UK ICO guidance specific to "self-tracking dashboards" or developer usage telemetry was
  found.
- ePrivacy Directive Art. 5(3) (reading or storing information on a user's device) may bear on a service
  that installs a sender on the Mac. It is outside the three named laws and was not researched.

## What a multi-user service must do: roles, transfers, notices, records, breach rules, DPIA, and the UK and California rules

### Takeaway
A service is the **controller** and each host is a **processor**. The work is a known list: a privacy
notice, a processor contract (DPA) with each host, a transfer basis for any EU or UK data that reaches
the US, a records-of-processing note, a 72-hour breach plan, erasure on request, and a data protection impact
assessment (DPIA): a screening note at small scale, and likely a full DPIA towards 10,000 users. An
operator outside the EU likely also needs an EU representative, because the processing is continuous,
not occasional. The CCPA very likely does not apply at 10,000 users unless revenue passes $26,625,000
(2025 and 2026) or $28,488,750 (from 1 January 2027). No ruling against the EU-US Data Privacy Framework
was found on 2026-12-27, and Cloudflare's April 2026 DPA still relies on it, but its appeal is pending, so
EU storage plus SCCs is the safer footing.

### Cited Findings
- **Territorial scope.** The GDPR reaches a controller or processor outside the EU when it processes
  data of "data subjects who are in the Union" in connection with "the offering of goods or services,
  irrespective of whether a payment of the data subject is required", or "the monitoring of their
  behaviour as far as their behaviour takes place within the Union" (fetched). —
  [GDPR Art. 3](https://gdpr-info.eu/art-3-gdpr/)
- **EU representative.** "Where Article 3(2) applies, the controller or the processor shall designate in
  writing a representative in the Union". The exception needs all three: processing that is
  "occasional", no large-scale special-category or criminal data, and "unlikely to result in a risk"
  (fetched). — [GDPR Art. 27](https://gdpr-info.eu/art-27-gdpr/)
- **Records of processing.** Organisations with fewer than 250 employees are exempt from Art. 30 records,
  unless the processing is likely to result in a risk, "the processing is not occasional", or it covers
  special categories or criminal data (fetched). — [GDPR Art. 30](https://gdpr-info.eu/art-30-gdpr/)
- **Breach notification.** The controller notifies the supervisory authority "without undue delay and,
  where feasible, not later than 72 hours after having become aware of it", unless the breach is
  "unlikely to result in a risk". "The processor shall notify the controller without undue delay after
  becoming aware of a personal data breach" (fetched). — [GDPR Art. 33](https://gdpr-info.eu/art-33-gdpr/)
- **DPIA.** Required where processing "is likely to result in a high risk". Art. 35(3) names three cases:
  systematic and extensive evaluation (profiling) with legal or similarly significant effects;
  large-scale special-category data; and large-scale systematic monitoring of a publicly accessible area
  (fetched). — [GDPR Art. 35](https://gdpr-info.eu/art-35-gdpr/)
- **DPIA screening criteria.** WP248 (endorsed by the EDPB) lists nine criteria, including systematic
  monitoring, large-scale processing, vulnerable data subjects (employees, given the power imbalance) and
  innovative use of technology. Meeting two criteria usually means a DPIA is needed (snippet: secondary
  summaries; WP248 itself not fetched). The EDPB published a DPIA template and explainer in April 2026
  (snippet). — [SCL: When to conduct DPIAs?](https://www.scl.org/10311-when-to-conduct-dpias/);
  [EDPB DPIA template explainer 2026](https://www.edpb.europa.eu/system/files/2026-04/edpb_dpia_template_explainer_2026_v1_en.pdf)
- **Employee monitoring.** The UK ICO has guidance on monitoring workers, and commentary says employee
  monitoring will often need a DPIA because of the vulnerable-subjects and systematic-monitoring criteria
  (snippet). — [ICO: Data protection and monitoring workers](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/employment/monitoring-workers/data-protection-and-monitoring-workers/)
- **EU-US Data Privacy Framework (DPF) status.** The Commission adopted the DPF adequacy decision on
  10 July 2023. The General Court dismissed the *Latombe* challenge on 3 September 2025 (T-553/23). An
  appeal, C-703/25 P, was lodged on 31 October 2025 on four grounds (snippets: EUR-Lex notice and law-firm
  posts). A targeted search on 2026-12-27 found no hearing, Advocate General opinion or judgment in
  C-703/25 P. That only means none was found, not that none exists. —
  [EUR-Lex: appeal notice C/2025/6610](https://eur-lex.europa.eu/eli/C/2025/6610/oj/eng);
  [WilmerHale, 2025-12-01](https://www.wilmerhale.com/en/insights/blogs/wilmerhale-privacy-and-cybersecurity-law-blog/20251201-european-court-of-justice-to-review-challenge-to-eu-us-data-privacy-framework);
  [Baker McKenzie: DPF still business as usual](https://connectontech.bakermckenzie.com/eu-us-data-privacy-framework-still-business-as-usual/)
- **UK.** The Commission renewed both UK adequacy decisions on 19 December 2025 (Official Journal,
  23 December 2025), after reviewing the Data (Use and Access) Act 2025. Reports put the new expiry around
  2031, with a review after four years (snippets). —
  [EUR-Lex: Decision (EU) 2025/2571, not opened; whether it is the GDPR or the law-enforcement decision is unverified](https://eur-lex.europa.eu/eli/dec_impl/2025/2571/oj/eng);
  [The Register, 2025-12-22](https://www.theregister.com/2025/12/22/eu_uk_data_adequacy/)
- **UK to US transfers in provider contracts.** Cloudflare, Supabase and HiveMQ use the ICO's UK Addendum
  to the EU SCCs (version B1.0), and Vercel uses the UK IDTA (fetched; see the provider question).
- **CCPA applicability.** The revenue threshold is $26,625,000 for 2025 and 2026, and $28,488,750 from
  1 January 2027. The CPPA posted the change on 8 December 2026 (fetched). The other two tests (buying,
  selling or sharing the data of 100,000 or more consumers or households, or earning 50% or more of
  revenue from selling or sharing) were not changed (snippet). —
  [CPPA: Updated monetary thresholds](https://www.cppa.ca.gov/regulations/cpi_adjustment.html);
  [Stinson](https://www.stinson.com/newsroom-publications-ccpa-raises-revenue-thresholds-and-penalties)
- **Provider contracts already carry CCPA service-provider terms.** HiveMQ's DPA makes it a "Service
  Provider" under the CCPA and bars "Sale" or "Share" (fetched). Cloudflare's Self-Serve Agreement §6.1
  brings in its DPA for CCPA "personal information" as well as European data (fetched). —
  [HiveMQ DPA 2026.v1](https://www.hivemq.com/static/legal/pa07nmYds1/hivemq-data-processing-agreement.pdf);
  [Cloudflare Self-Serve Subscription Agreement](https://www.cloudflare.com/terms/)

### Inferences
- **Roles.** The operator decides why and how the snapshot is processed, so it is the controller. Each
  host (Cloudflare, AWS, Supabase, a broker) processes only on its instructions, so each is a processor
  (Art. 28 needs a written contract; every DPA found states that role). LaMetric is not our processor in
  the poll design. See the LaMetric question for cloud push.
- **Lawful basis.** The user asks for the service and sets it up, so "performance of a contract" is the
  natural basis. No consent banner is needed for the core function. That is an inference; the
  lawful-basis articles were not fetched.
- **EU representative.** If the operator is not established in the EU, Art. 3(2) applies because the
  service is offered to people in the EU. The exception in Art. 27(2) needs processing that is
  "occasional". A clock that polls every minute is continuous, so the exception likely fails and a
  representative is likely needed. Commercial representative services exist; none was priced. The UK has
  its own representative rule under UK GDPR, which was not fetched.
- **Records of processing.** A small operator would normally be exempt, but "not occasional" processing
  removes the exemption. One page listing purposes, data fields, processors, locations and retention
  covers it, and the same page can feed the privacy notice.
- **DPIA.** None of the three Art. 35(3) cases fits a self-tracking display: there is no decision with a
  legal effect, no special-category data, and no public-space monitoring. On the WP248 criteria, the
  service touches "systematic monitoring" (minute-by-minute activity), and "large scale" becomes
  arguable towards 10,000 users. Two criteria usually mean a DPIA is needed. So: at 100 users a one-page
  screening note kept on file is enough; towards 10,000 users plan a full DPIA (the EDPB's 2026 template
  is the starting point). It is a document, not an approval step. Selling the service to **employers to
  watch staff** adds the vulnerable-subjects criterion and makes a full DPIA needed at any size.
- **Erasure and retention.** The Worker design keeps one row per device (upsert), so retention is already
  "latest value only". Erasure means deleting the tenant's rows, its device tokens, and anything in logs
  or backups. Cloudflare Workers Logs keep up to 7 days, and D1 has its own point-in-time restore window
  (not researched). The privacy notice should state both.
- **Breach plan.** The controller has 72 hours to notify the authority. Processor promises vary (see the
  provider question): Cloudflare and Vercel say "without undue delay", Supabase and HiveMQ say 48 hours.
  The plan should name who decides whether the breach is "unlikely to result in a risk". A leaked
  read-only poll token exposes one person's working hours, which is low risk but still a breach to log.
- **Transfers.** EU storage (D1 or Durable Object `eu` jurisdiction, an AWS EU region, a Supabase EU
  region) reduces how much rests on the DPF, but does not remove transfers: US-based provider staff and
  logs can still be involved, which is why each DPA also carries SCCs. Every provider found has SCCs as
  the fallback, so a DPF ruling against the framework would change paperwork, not architecture.
- **UK users.** UK GDPR mirrors the GDPR on these points. EU to UK flows are covered by the renewed
  adequacy decision. UK to US flows need the UK Extension to the DPF or the UK Addendum in each DPA.
- **California.** A free or cheap service with 10,000 users meets none of the three CCPA tests: revenue is
  far below $26.6 million, it does not sell or share data, and it handles under 100,000 consumers. So the
  CCPA does not apply as a law to the operator. Writing the privacy notice to also cover "no sale, no
  sharing" costs nothing and keeps the door open.

### Gaps
- Art. 6 (lawful basis), Arts. 13 and 14 (privacy notice), Art. 17 (erasure), Art. 28 (processor
  contract contents) and the UK GDPR's own Art. 27 were not fetched in this pass. The inferences above rely on their well-known text.
- The CJEU's timetable for C-703/25 P is unknown. Check curia.europa.eu before launch.
- WP248 itself and the EDPB 2026 DPIA template were not read; the criteria come from summaries.
- The cost and form of an EU and UK representative service were not researched.
- D1 and Durable Object backup and point-in-time-restore windows, which bear on erasure, were not
  researched.

## Each provider: DPA, sub-processors, data location, transfers, certifications and free-tier limits

### Takeaway
Cloudflare and Supabase bring their DPA in through the standard online terms, so a self-serve account
has one without signing anything (fetched). AWS (including IoT Core) and Netlify appear to do the same,
and Microsoft's DPA applies under its Product Terms, but those rest on snippets or a partial read. Vercel's DPA covers
**only Pro and Enterprise**, so a service on Hobby has none. HiveMQ's self-serve agreement points to its
DPA, but the DPA text says it is for Enterprise customers and is signed, so this needs a check. EMQX
publishes no DPA at all; one has to be asked for. Only Cloudflare (D1, Durable Objects) and Supabase
publish a hard data-location control that this research could read; AWS lets the customer pick the
region. Cloudflare's EU jurisdiction is a constraint on where the database or object runs and stores
data. It is not an "EU-only" promise for the whole request path.

### Cited Findings

**Cloudflare (Workers, D1, Durable Objects)**
- **DPA in the self-serve terms.** "If Customer Content includes the personal data of European data
  subjects" (or CCPA personal information), "Cloudflare is a data processor or sub-processor", and the DPA
  "is hereby incorporated by reference into this Agreement" (§6.1). The agreement does not say whether
  this covers Free plans. For personal data inside Network Data (§2.5.5), Cloudflare commits only to
  "applicable data protection laws", not to the DPA. It notes a new version takes effect 15 January 2027
  (fetched 2026-12-27). —
  [Cloudflare Self-Serve Subscription Agreement](https://www.cloudflare.com/terms/)
- **DPA terms.** Version 6.4, effective 3 April 2026. Cloudflare is a processor. Transfers under the DPF
  "shall not be a Restricted Transfer". If certification lapses, the EU SCCs (Modules Two and Three) apply,
  plus the UK Addendum B1.0 and Swiss changes. Breach notice is "without undue delay", with no hour count.
  New sub-processors are announced "at least thirty (30) days" ahead, with 10 days to object. Deletion or
  return on termination is at the customer's choice, with no deadline. Sub-processor list:
  cloudflare.com/gdpr/subprocessors (fetched). —
  [Cloudflare Customer DPA](https://www.cloudflare.com/cloudflare-customer-dpa/)
- **DPF.** Cloudflare's GDPR page says it has certified to the EU-US DPF, the Swiss-US DPF "and/or" the UK
  Extension (snippet). The official DPF list page did not render for the fetch tool, so the listing
  itself was not confirmed. — [Cloudflare Trust Hub: GDPR](https://www.cloudflare.com/trust-hub/gdpr/);
  [DPF list](https://www.dataprivacyframework.gov/list)
- **D1 location.** Jurisdictions `eu`, `us` and `fedramp`. "The jurisdiction constraint only controls
  where the database itself runs and persists data". Workers can still reach it from anywhere.
  "Jurisdictions can only be set on database creation and cannot be added or updated after the database
  exists." With a jurisdiction set, read replicas stay inside it. Location hints are "best effort". No
  plan limit is mentioned (fetched). —
  [Cloudflare D1: Data location](https://developers.cloudflare.com/d1/configuration/data-location/)
- **Durable Object location.** Jurisdictions `eu`, `us`, `fedramp` make objects "only run and store data
  within a region". The jurisdiction "only controls where the Durable Object itself runs and persists
  data". Exception: the object's id "is logged outside the specified jurisdiction for billing and
  debugging". Location hints are "a best effort and not a guarantee". No plan limit is mentioned. Page
  modified 2026-06-26 (fetched). —
  [Durable Objects: Data location](https://developers.cloudflare.com/durable-objects/reference/data-location/)
- **Logs.** Workers Logs are on by default for new Workers. They record "the request URL, including any
  query string, after redaction". Query values are redacted when the parameter name contains `auth`,
  `token` or `secret`, and `redact_query_string` removes query strings entirely (default `false`). Header
  values with `auth`, `key`, `secret` or `token` in the name are redacted. Client IPs can remain in
  `cf-connecting-ip`. Retention is up to 7 days. Sampling via `head_sampling_rate` (default 1, all
  requests). `invocation_logs = false` turns off invocation logs (fetched). —
  [Cloudflare: Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)
- **Certifications.** SOC 2 Type II, ISO 27001:2022, ISO 27701:2019, ISO 27018:2025, the EU Cloud Code of
  Conduct ("officially approved GDPR Article 40 Code of Conduct"), C5:2020 and PCI DSS 4.0. The page does
  not say which products each covers (fetched). —
  [Cloudflare: Compliance resources](https://www.cloudflare.com/trust-hub/compliance-resources/)

**AWS (Lambda, DynamoDB, API Gateway, IoT Core)**
- **SCCs and region.** "The AWS Service Terms include the SCCs adopted by the European Commission (EC) in
  June 2021", applying automatically for transfers to countries without adequacy. The UK GDPR Addendum
  "applies automatically for all customers who require a data processing agreement". Customers
  "Determine where their customer data will be stored, including ... geographic region". The page does not
  mention the DPF or the free tier (fetched). —
  [AWS GDPR Center](https://aws.amazon.com/compliance/gdpr-center/)
- **DPA.** AWS's 2018 blog says the GDPR DPA "is now part of our online Service Terms" and applies
  automatically. The current Service Terms (updated 11 May 2026) incorporate the DPA in §1.14.1 and a
  Supplementary Addendum (snippets only; the Service Terms page was not fetched). —
  [AWS Security Blog: GDPR DPA](https://aws.amazon.com/blogs/security/aws-gdpr-data-processing-addendum);
  [AWS Service Terms](https://aws.amazon.com/service-terms/)
- **DPF.** AWS says "AWS has certified to the EU-U.S. Data Privacy Framework (DPF)" and to the Swiss-US DPF
  (snippet). — [AWS: Privacy Shield / DPF FAQ](https://aws.amazon.com/compliance/eu-us-privacy-shield-faq/)
- **Certification.** "AWS complies with ISO 27018, a code of practice that focuses on protection of
  personal data in the cloud" (fetched). No other AWS certification was read in this pass. —
  [AWS Data Privacy FAQ](https://aws.amazon.com/compliance/data-privacy-faq/)

**Microsoft Azure (Event Grid MQTT)**
- The data processing and security terms "are defined in Microsoft Online Services Data Protection
  Addendum (DPA)", which applies under the Product Terms. The latest English version is dated
  1 November 2026. The index page does not cover transfers, breach timing or the EU Data Boundary
  (fetched, first 100,000 characters). —
  [Microsoft Products and Services DPA](https://www.microsoft.com/licensing/docs/view/Microsoft-Products-and-Services-Data-Protection-Addendum-DPA)

**Vercel**
- "This Addendum applies to Vercel's Processing of Personal Data as a Processor under the Agreement for
  Customers who are on Enterprise and Pro plans." Hobby is not mentioned. Transfers use the 2021 SCCs
  (Modules One to Three, Irish law) and the UK IDTA; the DPF is not mentioned. Breach notice "without
  undue delay" after a confirmed incident. Sub-processors at security.vercel.com; notice of new ones only
  if the customer emails privacy@vercel.com; 5 calendar days to object. Effective 2026-03-31 (fetched). —
  [Vercel DPA](https://vercel.com/legal/dpa)

**Netlify**
- The DPA "forms part of the Enterprise Master Subscription Agreement and the Self-Serve Subscription
  Agreement, as applicable", last updated 1 November 2023. Netlify's 2023 post says it is incorporated by
  reference in both (snippets; the DPA and agreement were not fetched, and the `/legal/dpa/` page
  returned 404). — [Netlify DPA (PDF)](https://www.netlify.com/pdf/netlify-dpa.pdf);
  [Netlify blog: 2023 terms](https://www.netlify.com/blog/2023-terms-conditions)

**Supabase (Edge Functions, Postgres, Realtime)**
- **DPA.** It "supplements and forms part of the Supabase Terms of Service"; "acceptance of the Agreement
  shall have the same effect as signing the SCCs" (§12.2). The free plan is not mentioned; third-party
  audit reports depend on the plan (§9.2(d)). Transfers use the EU SCCs (Modules Two and Three) plus UK,
  Swiss and Turkish addenda; the DPF is not mentioned. Breach notice "without undue delay, and where
  feasible, within forty-eight (48) hours" of confirming an incident. Customers must subscribe for
  sub-processor change notices (30 days' notice, 5 days to object). Where a region is chosen, Supabase
  stores "the primary database for that project, and the backups of that database, in that region";
  metadata, logs and telemetry may be processed elsewhere. No date shown (fetched). —
  [Supabase DPA](https://supabase.com/legal/dpa)
- **Regions.** EU choices include Frankfurt (eu-central-1), Ireland, Paris and Stockholm; London and
  Zurich are also offered but are not in the EU, and the general "Europe" region can land in either. "Once
  you select a region for your project, you cannot change it." "Region selection is a data-location
  control, not proof of regulatory compliance." Free-plan availability is not stated (fetched). —
  [Supabase: Regions](https://supabase.com/docs/guides/platform/regions)
- **Certifications.** SOC 2 Type 2, assessed yearly; the report is available to Team and Enterprise
  customers (snippet). Supabase announced ISO 27001 (snippet). —
  [Supabase: SOC 2 compliance](https://supabase.com/docs/guides/security/soc-2-compliance);
  [Supabase blog: ISO 27001](https://supabase.com/blog/supabase-is-now-iso-27001-certified)

**HiveMQ Cloud**
- **Self-serve agreement.** "Use of Free Services is subject to the terms and conditions of this
  Agreement." Processing as processor is governed "by the Data Processing Agreement available on
  hivemq.com/legal/"; sub-processors "are managed under the DPA". Contracting entity for EEA, UK and Swiss
  customers: "HiveMQ GmbH (Berlin, Germany)", German law. No data-location commitment. Free Services are
  "AS IS", may end "at any time, with or without notice", and the SLA may not apply. Last updated
  9 August 2026 (fetched). — [HiveMQ Subscription Agreement](https://www.hivemq.com/legal/subscription-agreement)
- **DPA text.** Version 2026.v1, effective February 2026. It says it is "entered into as of the last date
  signed below" and "forms part of the Enterprise Subscription Agreement", covering the Cloud Service only.
  Its Annex I says "Signature and date: Accepted via online Order". Processor role; CCPA service provider.
  Breach notice "without undue delay (and in no event later than 48 hours)". Data subject requests passed
  on within 48 hours. EU SCCs Modules Two and Three (Irish law, German courts), UK Addendum, Swiss
  Addendum; the DPF is not mentioned. New sub-processors: 15 days to object, notice only for customers who
  opt in on the Trust Center. Delete or return on termination. Hosting on "Microsoft Azure, Google Cloud
  Platform, and AWS"; "SOC 2 Type II audits and/or ISO 27001 certifications" at least yearly (fetched, PDF).
  — [HiveMQ DPA 2026.v1 (PDF)](https://www.hivemq.com/static/legal/pa07nmYds1/hivemq-data-processing-agreement.pdf)
- **Legal index.** The DPA is listed under the Enterprise documents, not the self-checkout list (fetched).
  — [HiveMQ Legal](https://www.hivemq.com/legal/)
- **Certifications and region.** HiveMQ's blog claims ISO 27001:2022 and SOC 2 Type 2; the Cloud landing
  page still says SOC 2 Type 1 (snippets, conflicting). An undated launch post says HiveMQ Cloud ran on
  AWS Frankfurt; nothing found ties the Serverless tier to a region (snippet). —
  [HiveMQ blog: ISO 27001 and SOC 2](https://www.hivemq.com/blog/how-hivemq-iso-27001-soc-2-certifications-support-gxp-compliance/);
  [HiveMQ Cloud launch](https://www.hivemq.com/news/hivemq-cloud-launch/)

**EMQX Cloud**
- "EMQ currently offers SOC 2 Type 1 reports for EMQX Cloud and EMQX Enterprise." "EMQ adopts ISO/IEC
  27001:2022", without naming EMQX Cloud. GDPR is "readiness": "EMQ is committed to supporting customers'
  GDPR compliance efforts." No DPA, sub-processor list, Serverless region or operating entity on the page
  beyond the copyright line "EMQ Technologies Inc." (fetched). —
  [EMQX Security and Trust Center](https://www.emqx.com/en/security-and-trust-center)
- A May 2024 press release announces SOC 2 Type II for the "EMQX Platform Services System" (snippet;
  conflicts with the trust center's Type 1 wording). —
  [EMQ news: SOC 2 Type II](https://emqx.com/en/news/emq-received-soc-2-type-ii-certification)
- The guessed DPA address `emqx.com/en/policy/dpa` returned 404, and two searches found no EMQX DPA
  (fetched 404; searches 2026-12-27).

### Inferences
- **Cloudflare is the lightest contract path.** The DPA comes with the self-serve agreement, the
  sub-processor list is public, and the EU jurisdiction is a real constraint for D1 and Durable Objects.
  Three cautions apply.
  - The D1 jurisdiction must be set **when the database is created**. The current single-tenant database
    would need to be recreated with `eu` before a service launches.
  - The Worker in front still runs at the edge nearest the caller, logs sit in Workers Logs for up to
    7 days with IP headers, and Durable Object ids are logged outside the jurisdiction. So "EU storage",
    not "EU-only".
  - Whether Free-plan accounts get the DPA is unstated. A public service belongs on Workers Paid anyway
    (see the delivery-options report).
- **The existing `?token=` poll parameter is redacted by default** in Workers Logs, because its name
  contains `token`. Setting `redact_query_string = true` and a low `head_sampling_rate`, or turning off
  invocation logs, cuts what logs hold further.
- **AWS is equally complete on paper** (DPA in the Service Terms, SCCs automatic, region choice, DPF), but
  part of that rests on snippets. Pinning the region (for example eu-central-1) is a setup choice for
  Lambda, DynamoDB and IoT Core alike.
- **Vercel Hobby is not usable for a service with EU users**, because no DPA covers it. Pro is the
  minimum.
- **Supabase gives a clean EU region and a 48-hour breach promise**, but the region is fixed at project
  creation, logs and metadata may sit elsewhere, and the SOC 2 report is plan-gated.
- **HiveMQ is unclear, not missing.** The self-serve agreement brings the DPA in, and the DPA's annex says
  "Accepted via online Order", which suggests self-serve customers are covered. Its opening lines say
  Enterprise and signature. Ask HiveMQ in writing before relying on it. Its EU contracting entity is a
  plus.
- **EMQX needs the most compliance work** of the hosted brokers: no public DPA, no sub-processor list, no
  stated Serverless region, and a SOC 2 status that conflicts between pages.

### Gaps
- Whether each provider's DPA covers free tiers is stated for none except HiveMQ (whose free use falls
  under the self-serve agreement). Cloudflare, Supabase, Netlify and AWS are silent.
- DPF listings were not confirmed on the official list for any provider, because the list page did not
  render. Cloudflare and AWS rest on their own pages (snippets).
- Which Cloudflare certifications cover Workers, D1 and Durable Objects is not on the public page; the
  dashboard documents were not read.
- Microsoft's DPA text (transfers, breach timing, EU Data Boundary) and Azure Event Grid regions were not
  read.
- AWS IoT Core, Azure Event Grid, Ably, Pusher and other providers' DPAs were not read individually.
- The Netlify DPA and AWS Service Terms were seen only as snippets.
- Certifications for AWS (beyond ISO 27018), Azure Event Grid, Vercel and Netlify were not looked up.
- Vercel and Netlify region controls for functions and storage were not researched.
- Cloudflare's Network Data clause (§2.5.5) may mean IP addresses in request logs fall under "applicable
  data protection laws" rather than the DPA. How Cloudflare classifies Workers Logs was not confirmed.

## What LaMetric does with data

### Takeaway
LaMetric's privacy notice names **Smart Atoms Limited, a UK company**, as controller, with an EU
representative in Hamburg (not a Latvian entity, as the task guessed). The clock sends home analytics,
crash reports, IP addresses and the Wi-Fi network name, and users can turn analytics and crash reports
off. For apps in its Market, LaMetric says it has no access to users' personal data. The notice says
nothing about poll requests, where data is hosted, how it is transferred, or how long it is kept.

### Cited Findings
- **Controller.** Smart Atoms Limited, a UK company. Its EU representative under Art. 27 is Lemberg
  Solutions GmbH in Hamburg. Policy version 1.6, effective 22 November 2023 (fetched). —
  [LaMetric Privacy Policy](https://lametric.com/en-US/legal/privacy-policy)
- **What the device sends.** Hardware and OS details, performance statistics, and how the device and apps
  are used ("None of the collected information identifies you personally"), with a Share Analytics
  switch in the app. Technical data: the login phone's IP address, internal and external IP addresses,
  the Wi-Fi network name (SSID), browser type, time zone and location, and OS details. Crash reports,
  with a Share Crash Reports switch (fetched; paraphrased by the fetch tool). —
  [LaMetric Privacy Policy](https://lametric.com/en-US/legal/privacy-policy)
- **Market apps.** For apps on LaMetric MARKET, Smart Atoms "act[s] only as an open source development
  platform without the access to any of your personal data"; users should contact the developer. Poll
  and indicator apps are not mentioned (fetched). —
  [LaMetric Privacy Policy](https://lametric.com/en-US/legal/privacy-policy)
- **Hosting, transfers, retention.** No hosting provider or region is named, no transfer mechanism is
  stated, and retention is "as long as necessary"; anonymised data may be kept indefinitely (fetched). —
  [LaMetric Privacy Policy](https://lametric.com/en-US/legal/privacy-policy)
- **Who polls.** Unresolved. The evidence leans to the clock polling directly: LaMetric's guide allows poll
  URLs "in local network", and a third-party doc says the DIY app polls from the device. —
  [delivery-options.md](../../design/delivery-options.md), section "Who sends the poll, and what it
  carries"
- **Cloud push path.** Cloud push goes through `developer.lametric.com` with an app token; a 2021 user saw
  up to 3-minute delays. — [delivery-options.md](../../design/delivery-options.md), section "Cloud push
  is alive but not per user"

### Inferences
- **LAN push and clock-side polling:** LaMetric's cloud does not carry the snapshot. LaMetric still gets
  its normal device telemetry (IPs, SSID, usage), as it does for any owner. That is LaMetric's own
  controller processing under its own notice, not something the service must cover.
- **The poll URL and token are probably stored in LaMetric's systems** when the user types them into the
  LaMetric phone app (an inference; not confirmed). That puts the read-only token, not the usage data,
  with LaMetric.
- **If LaMetric's cloud does the polling, or for cloud push,** LaMetric would carry each user's usage
  frames. No DPA from LaMetric to app developers was found, and its notice claims no access to Market app
  data. For a multi-user service that is a gap the operator cannot close alone. It is one more reason to
  avoid cloud push and to confirm on the real clock who makes the poll request (check 1 in the
  delivery-options report).
- **UK base.** LaMetric's controller is in the UK, which has EU adequacy until about 2031, so EU owners'
  device data going to LaMetric is not a third-country transfer problem for us. LaMetric's own onward
  transfers are not disclosed.

### Gaps
- Whether a poll request goes from the clock or from LaMetric's cloud, and what headers and IP it carries.
  Only a test on the real clock settles it.
- Whether LaMetric offers a DPA or developer data terms for Market or private apps. The developer terms
  were not fetched.
- Where LaMetric hosts device data and app settings, and for how long it keeps the poll URL and token.
- The policy is dated November 2023; no later version was found.

## Anthropic's terms: may a user read and forward their own Claude Code usage to a third-party service?

### Takeaway
Nothing found forbids it. The Consumer Terms (which cover Free, Pro, Max and Ultra users of Claude Code)
have no clause against a user sharing their own usage figures, and they let users share materials "at
your direction". The status line is a documented feature that hands this JSON to a script the user
chooses. The firm limits are elsewhere: never touch, collect or relay Claude.ai credentials or session
tokens, never call undocumented endpoints with them, and do not put "Claude Code" or "Anthropic" in the
product's own name or logo.

### Cited Findings
- **Which terms apply.** Claude Code use is under the Commercial Terms "for Team, Enterprise, and Claude API
  users" and the Consumer Terms "for Free, Pro, Max, and Ultra users" (fetched 2026-12-27). —
  [Claude Code docs: Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
- **Credentials.** "Anthropic does not permit third-party developers to offer Claude.ai login into their
  own applications, or to route requests through Free, Pro, Max, or Ultra plan credentials on behalf of
  their users. Moreover, developers may not collect, store, or intermediate Claude.ai credentials or
  session tokens — sign-in to a Claude account must complete through Anthropic's own flow." "Anthropic
  reserves the right to take measures to enforce these restrictions and may do so without prior notice"
  (fetched). — [Claude Code docs: Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
- **Names and logos.** Under "Can customers offer Claude Code in their products?", the page says: "you
  can't use the Claude Code or Anthropic names or logos as part of your own product, feature, or company
  name, in your own logo, or in a way that suggests Anthropic built, endorses, or is partnered with your
  product". Other uses fall under the Trademark Guidelines and need written permission (fetched). —
  [Claude Code docs: Legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
- **Consumer Terms, effective 8 October 2025.** Users may not access the Services "through automated or
  non-human means, whether through a bot, script, or otherwise", except "via an Anthropic API Key" or
  where Anthropic explicitly permits. No crawling or scraping "other than as permitted". Users "may not
  share your Account login information, Anthropic API key, or Account credentials with anyone else" or
  "make your Account available to anyone else". The terms have no clause restricting a user from sharing
  their usage information; users may share materials "with others at your direction" (fetched). —
  [Anthropic Consumer Terms](https://www.anthropic.com/legal/consumer-terms)
- **The documented source.** The status line JSON carries `rate_limits.five_hour` and `seven_day`
  (`used_percentage`, `resets_at`) for Pro, Max and Ultra subscribers, and `cost.total_cost_usd` as a
  client-side estimate (fetched by the sibling note). —
  [Claude Code docs: Status line](https://code.claude.com/docs/en/statusline);
  [security_multiuser_prior_art.md](security_multiuser_prior_art.md)
- **The undocumented route.** Some prior-art projects read usage from `/api/oauth/usage` by reusing Claude
  Code's OAuth token from the Keychain. — [security_multiuser_prior_art.md](security_multiuser_prior_art.md),
  prior-art section

### Inferences
- **The status-line design stays inside the terms.** Claude Code itself passes the JSON to the user's own
  status-line script on the user's Mac. The script sends a few derived numbers to a place the user
  chose. No Anthropic service is called by a bot, no credential is read, and the user directs the
  sharing. Nothing found treats that as "automated access to the Services".
- **The service must never ask for or hold a Claude token.** A design that reads the OAuth token to call
  `/api/oauth/usage` on the user's behalf would "collect, store, or intermediate" a session token. That is
  expressly barred, and Anthropic may enforce without notice. The repo rule (status line, hooks and
  `ccusage --offline` only) already avoids this.
- **Naming.** The quoted name rule sits in the section about products that preinstall or run Claude Code,
  so it may not strictly apply to a display add-on. The same page says any other use of Anthropic's names
  falls under the Trademark Guidelines. The safe reading is a product name without "Claude" or
  "Anthropic", with plain descriptive text such as "shows your Claude Code usage".
- **Team and Enterprise users.** Their Claude Code use is under the Commercial Terms and their employer's
  policies. An employer may object to staff sending work-pattern data to an outside service. The privacy
  notice can tell such users to check with their organisation.

### Gaps
- The Commercial Terms and the Trademark Guidelines were not fetched.
- Anthropic's Usage Policy was not checked for anything on usage-data sharing.
- No Anthropic statement was found that speaks directly to forwarding status-line data. The conclusion
  above rests on the absence of a prohibition plus the documented feature.

## Which option needs the least compliance work, and which design choices cut it

### Takeaway
For one person, every option except cloud push needs no compliance work beyond what the person already
accepted with each provider. LAN push needs none at all. For a service, **the Cloudflare Worker poll (D1
or one Durable Object per user, created in the `eu` jurisdiction)** needs the least work among the
cloud options: the DPA comes with the self-serve terms, the location control is a real constraint, and
logs are redacted and short-lived. AWS is a close second. LaMetric cloud push and EMQX need the most,
because no DPA is published. The design choices that cut the most work are: send no hostname, keep only
the latest snapshot, store in the EU, keep tokens out of URLs and logs, and never touch Claude
credentials.

### Cited Findings
- All findings this table rests on are cited in the sections above: Recital 18 and Arts. 3, 27, 30, 33,
  35 ([gdpr-info.eu](https://gdpr-info.eu/)); provider DPAs and location pages
  ([Cloudflare DPA](https://www.cloudflare.com/cloudflare-customer-dpa/),
  [Cloudflare terms §6.1](https://www.cloudflare.com/terms/),
  [D1 data location](https://developers.cloudflare.com/d1/configuration/data-location/),
  [Durable Objects data location](https://developers.cloudflare.com/durable-objects/reference/data-location/),
  [Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/),
  [AWS GDPR Center](https://aws.amazon.com/compliance/gdpr-center/),
  [Vercel DPA](https://vercel.com/legal/dpa),
  [Supabase DPA](https://supabase.com/legal/dpa),
  [Supabase regions](https://supabase.com/docs/guides/platform/regions),
  [HiveMQ agreement](https://www.hivemq.com/legal/subscription-agreement),
  [HiveMQ DPA](https://www.hivemq.com/static/legal/pa07nmYds1/hivemq-data-processing-agreement.pdf),
  [EMQX trust center](https://www.emqx.com/en/security-and-trust-center),
  [Microsoft DPA](https://www.microsoft.com/licensing/docs/view/Microsoft-Products-and-Services-Data-Protection-Addendum-DPA));
  [LaMetric Privacy Policy](https://lametric.com/en-US/legal/privacy-policy);
  [Claude Code legal page](https://code.claude.com/docs/en/legal-and-compliance).

### Inferences

**Compliance work per option and provider.** "Household" means the GDPR does not apply to the person's
own use (Recital 18). The provider's own terms still apply to the provider. The service column assumes
the service-wide duties from the multi-user question (privacy notice, records note, breach plan, erasure,
DPIA (a screening note at 100 users, likely a full DPIA towards 10,000), EU representative if outside
the EU) and lists only what each option adds on top.

| Option and provider | (a) One person | (b) 100 to 10,000 users: extra work beyond the service-wide duties | EU location control | DPA route | Compliance work at scale |
|---|---|---|---|---|---|
| LAN push, Mac to clock | None (household; no third party sees the snapshot) | If each user runs their own copy and nothing passes through the operator, the operator is not a controller for usage data. Only a notice for any telemetry the software sends | Data stays in the home | Not needed | **Lowest** (but no away-from-home or multi-Mac support) |
| LaMetric cloud push | Household, but frames pass through LaMetric's cloud | No DPA from LaMetric found; LaMetric says it has no access to Market app data; one app token for all users | None stated | None found | **High**, and not per-user anyway: rule out |
| Clock polls Cloudflare Worker + D1 | Household; Cloudflare DPA applies to Cloudflare | Recreate D1 with `eu` jurisdiction (cannot be added later); set log redaction and sampling; list Cloudflare in the notice; track sub-processor notices (30 days, 10 to object) | D1 `eu` jurisdiction (constraint); Worker runs at the edge; logs up to 7 days | Incorporated in self-serve terms §6.1 (Free plan unstated) | **Low** |
| Clock polls Cloudflare Worker + Durable Object per user | Same | As above, with the namespace created via `jurisdiction("eu")`; object ids are logged outside the EU | DO `eu` jurisdiction (constraint) | Same | **Low** |
| WebSocket on Cloudflare Durable Objects | Same | Same as the Durable Object row. The secret sits in the URL path, so check it is not logged | DO `eu` jurisdiction | Same | **Low** (rests on an untested clock feature) |
| AWS Lambda + DynamoDB (or API Gateway) | Household | Pick an EU region for every resource; confirm the DPA in Service Terms (snippet) | Customer picks the region | Service Terms, automatic (snippet); SCCs automatic (fetched) | **Low to medium** |
| Vercel Functions | Household (the Hobby plan has no DPA, which does not matter for the person's own use) | Must be on **Pro or Enterprise** for the DPA; email to get sub-processor notices; 5 days to object | Not researched | Pro and Enterprise only | **Medium** |
| Netlify Functions | Household | Confirm the DPA covers the plan (snippet says self-serve is covered) | Not researched | Self-serve agreement (snippet) | **Medium** (unverified) |
| Supabase | Household; free projects pause after a week idle ([Supabase pricing](https://supabase.com/pricing), via the delivery-options report) | Pick an EU region at creation (fixed for life); subscribe to sub-processor notices (5 days to object); logs and metadata may sit outside the region; SOC 2 report only on Team+ (snippet) | Region choice for database and backups | Part of the Terms of Service | **Low to medium** |
| HiveMQ Cloud (MQTT) | Household | Get written confirmation that the DPA covers the self-serve plan; opt in to Trust Center notices (15 days to object); no stated region for Serverless | Not stated | Self-serve agreement points to a DPA whose text says Enterprise and signed: **conflict** | **Medium** |
| EMQX Cloud (MQTT) | Household | Request a DPA and a sub-processor list from sales; confirm the Serverless region and contracting entity | Not stated | None published | **High** |
| AWS IoT Core (MQTT) | Household | As AWS above; pick an EU region | Region choice | As AWS | **Low to medium** |
| Azure Event Grid (MQTT) | Household | Read the Microsoft DPA (Nov 2026) for transfers and breach terms; pick an EU region | Not researched | Microsoft DPA via Product Terms | **Medium** (unverified) |

**Design choices that cut the work, in order of effect.**
1. **Run a shared endpoint only when needed.** LAN push, or each user deploying their own Worker under
   their own account, keeps the operator out of the controller role entirely. A shared multi-user service
   is what brings in every duty in the multi-user question.
2. **Send no names.** Replace `host` with a random device id and stop logging hostnames. Hostnames often
   hold a first name, and they add nothing to the display.
3. **Aggregate on the Mac, send the minimum.** Limit percentages, reset times, today's totals, coarse
   hourly buckets for today only, and a state. Never send paths, project names, session ids or prompts.
   Consider making `hourly_tokens` and `state` opt-in, since together they show working hours.
4. **Keep only the latest value.** One row per device by upsert (already the design), no history table,
   and delete everything for a tenant on request or after a set time with no activity.
5. **Store in the EU from day one.** Create D1 or the Durable Object namespace with the `eu`
   jurisdiction, because D1 cannot change later. This cuts reliance on the DPF while the *Latombe* appeal
   is pending.
6. **Keep secrets and IPs out of logs.** Move the poll token to a Basic auth header if the clock supports
   it; until then, the `token` name is redacted by default. Set `redact_query_string`, sample logs, and
   avoid long-term log export (Logpush) unless needed.
7. **Never touch Claude credentials.** Status line and hooks only. This keeps the service inside
   Anthropic's terms and avoids holding a high-value secret.
8. **Publish a one-page notice** listing the exact fields, the processors (for example Cloudflare), the
   location, the retention, and the "no sale, no sharing" line. It serves the GDPR, the UK GDPR and the
   CCPA at once.
9. **Do not sell it as staff monitoring.** An employer-facing version turns a DPIA screening into a
   likely full DPIA and brings in employment-law questions.

### Gaps
- The ranking assumes the DPAs read here are the ones a self-serve account gets. For Cloudflare (Free
  plan), HiveMQ (Serverless) and Netlify this is not confirmed.
- No provider was asked directly. A short written question to HiveMQ and EMQX would settle their DPA
  status.
- The "each user deploys their own Worker" model was not researched for setup effort or for whether the
  author of a deploy button has any controller role.
