# Architecture and standalone migration

Status: 2026-11-26, inspected repository main at [950caa7](https://github.com/farhaven-holdings/farhaven-core/commit/950caa7de495d9564d0ff520471c24107272da6f), canonical watchlist and live scheduled automation configuration. This is a design and migration document, **not a claim that the proposed worker, provider credentials or remote MCP are deployed**. It covers Farhaven's acquisitions system; Hemlane/Quo/Asana operations integrations and any separate decision service are outside this repository's implemented pipeline.

## Design principles

1. One deterministic core, one canonical editable watchlist, stable property IDs.
2. An agent supplies evidence and research, not the financial truth, approval rules or uncontrolled database writes.
3. Separate retrieval, source normalization, computation, publication and UI. Each can be replaced without changing the other layers.
4. Uncertain input stays uncertain. Status, price, rehab, legal capacity, rent, lender eligibility and owner decisions require their own evidence.
5. Minimize fixed costs and infrastructure. Reuse Google Sheets and the private dashboard until a concrete operational need justifies a replacement.
6. Make runs reproducible and observable: pin revision/config, store source timestamps, coverage, calculations, plans and verification results.

## Current deployment and trust boundaries

See the [current diagram in README](README.md#2-current-architecture).

| Layer | Implementation today | Status and authority |
| --- | --- | --- |
| Human | Private Deal Watchlist and ChatGPT | Owner chooses favorites, statuses, notes, acquisition decisions |
| Scheduling | ChatGPT Deal Scout automation | Enabled at 08:00 America/New_York daily, first run Nov 27, 2026; no recorded prior unattended run when inspected |
| Agent | Farhaven Deal Scout and Deal Evaluation skills, ChatGPT | Collects evidence, invokes tools and actual Python runtime; skills and automation prompt are not yet portable versioned repo artifacts |
| Data retrieval | ChatGPT Zillow, Gmail, Google Drive/Sheets, permitted media sources, TinyFish as needed | Only data accessible through authorized account; structured search does not prove complete MLS coverage or current status |
| Compute | Tested GitHub source archive / Python | Executes deterministic logic independently of model API; exact tested revision required |
| Publication | Python plan, independent validator, owner permission gate | No master scout writes; only authorized factual Scan Log through current connector; neither plans nor regression success imply approval |
| Persistence | Canonical Google workbook | Live source of truth; historical preview and owner controls; direct Sheets read transport exists, but native writer hard-locked |
| Presentation | Private Apps Script web app | Live version 8 verified by release API; owner-only Google session, direct native spreadsheet service; no ChatGPT dependency |
| Deployment | GitHub Actions + Apps Script REST API | Tested main revision, existing deployment ID, owner OAuth secret; independent of agent; synthetic UI tests and actual API readback |

### Scheduled run in detail

The current automation explicitly selects latest successfully tested main, materializes the CI archive in an actual Python-capable runtime, verifies tests, refreshes unresolved and Best properties before a broad market scan, captures observed evidence timestamps and a complete native snapshot, runs prepare_run.py, saves the report, extracts validator_input, runs the independent validator, and logs exact coverage and blockers. It requires matching scenario/price, canonical IDs, status evidence and execution-adjusted ranking. It may append a factual Scan Log entry only; no paid calls, production candidate/Best writes or outbound email. Failure to access the artifact, provider, media, Python runtime or workbook is a partial/failed run, not a successful simulated scan.

This is an instruction-level orchestration contract, not proof that all steps ran unattended. The scheduler is configured; the first unattended result and separate disposable write acceptance remain pending. The old replay plans were retained as test evidence after the former test workbook became the master. They must not be applied to that master.

### Independent execution versus connectors

The engine is intentionally standard-library Python. It does not invoke a ChatGPT model to calculate rent, debt, CoC, repair pricing, rank or validate. Input evidence and a complete snapshot are its boundary. The CLI `end_to_end.py` supports:
- checkpoint replay with already captured authorized results;
- an explicitly configured authorized endpoint with the expected search-response shape;
- optional RentCast REST collection with a persistent verified quota ledger;
- direct Google Sheets REST read using caller OAuth/ADC;
- candidate/finance plans, independent validator and readback helpers.

It does **not** currently provide a writable test target: --write exits before processing, and GoogleSheets.apply always raises during shadow. It accepts only the canonical master for its native read client. Its historical docstring and test-era names do not override these runtime guards. Introduce an explicit isolated disposable target policy and test it before enabling any writer.

The local stdio `mcp_server.py` wraps six pure functions. It is not a data-provider proxy, does not run paid scans, cannot publish, and does not expose the owner ChatGPT app connections. A separate remote endpoint, authentication, tool allowlist, deployment and connection test would be required for network clients. Do not expose the entire filesystem or shell as a public MCP tool.

## Connector inventory and portability

**Connector** means a tool invoked through the current ChatGPT account. **Native integration** means the code/runtime calls a vendor API or built-in service directly. **MCP** is a protocol: the same vendor may offer an independently authorized MCP service, but the current account's tool schema and OAuth grant do not automatically become available to another process.

| Function | Today | Standalone replacement / work remaining |
| --- | --- | --- |
| Zillow discovery | ChatGPT Zillow structured search; zillow_adapter.py normalizes payload | Largest open dependency. Confirm a licensed broker/MLS/RESO feed or separately authorized provider endpoint. No assumed public Zillow search API, credentials or right to scrape. Compare coverage, freshness, photos, costs and terms. |
| Optional RentCast | Native HTTP adapters already implemented; no scheduled live usage enabled | Use account API key, explicit budget and durable billing ledger. Official sale endpoint paginates; reconcile reported counts, recheck exact addresses. Repo notes a prior Warren test, not current quota or guaranteed coverage. Avoid full daily exact-tier query plan on a 50-call monthly budget; current baseline can require up to 38 first-page requests plus pagination. Confirm actual plan before using. |
| Listing verification | Agent uses authorized listing/MLS/broker/seller evidence and records dated event + observation | Provider-specific exact-ID/address lookup; authorized listing or broker data; human exception queue. Search presence, generic timestamp or photo is insufficient. A missing result never archives automatically. |
| Inbox leads / rent and lender correspondence | ChatGPT Gmail (when accessible); research only | Gmail API with separately authorized delegated mailbox identity and minimum scopes, or provider-owned MCP server. Restrict to configured inbox/label and allowlisted fields. Outbound messaging stays separate, approval-gated. No assume current connector can access every mailbox. |
| Workbook snapshot and factual log | ChatGPT Sheets connector for agent; native Python REST read implemented | Use direct Sheets API with dedicated authorized identity, preferably read-only initially. Confirm file/shared-drive access; use protected ranges and separate credentials/capabilities for publication. API scope alone is not a per-tab write boundary. Reconcile status/notes/favorites and fresh snapshot. |
| Drive / Dropbox evidence | ChatGPT file connectors, uploads and permitted materialization | Google Drive API and Dropbox API or authorized vendor MCP. Read only approved property folders; store source ID, revision, digest and evidence link. Distinguish attachments and accessible bytes from search snippets. |
| Photos | Provider fields, supplied HTML parser; TinyFish connector used manually for exception backfill | Prefer provider image fields or licensed feed; exact-address JSON-LD on normally accessible authorized pages. TinyFish vendor API/MCP with separate auth for selective misses, strict budgets/concurrency, source validation. No generic OG image, guessed URL, bypass or bulk browser dependency. Missing image is a valid outcome. |
| Vision / qualitative research | ChatGPT examines actual available media, operator terms and context | Model API or a DeerFlow / other agent that consumes authorized materialized bytes, returns structured observations with source IDs/digests, quantities, confidence and missing evidence. Never accept an agent's self-assertion as independent proof. |
| GitHub / CI artifact | ChatGPT GitHub connector finds verified artifact and can author PRs | Native checkout of verified tagged/committed release, GitHub App or restricted token for artifact download if needed. CI stays native. Build image from tested revision rather than re-fetch unpinned code every run. |
| Scheduler / execution | ChatGPT automation and runtime | Private scheduled container/job with explicit timeout, durable state, lock, run ID, failure log and alerts; no interactive chat required. |
| Dashboard + map | Google Apps Script + Sheets + Maps native services | Keep unchanged initially. If a multi-user standalone UI becomes necessary, use authenticated web frontend, private backend and server-side roles; no spreadsheet access leakage or public proxy. |
| Releases | Native Actions + official Apps Script REST | Keep current tested release workflow. Deployment secret is restricted to trusted main job; do not reuse broad owner credential for worker. |
| Other business connectors | Hemlane, Quo, Asana, Calendar etc. may exist elsewhere in Farhaven | Not implemented as live acquisitions dependencies in this repo. If later unified, evaluate official API/MCP/auth individually. Do not claim they work from a standalone service until tested. |

### Can standalone apps use these same connections?

They can use **equivalent capabilities**, not necessarily the same ChatGPT-installed app instance.

- Direct vendor REST APIs and SDKs are normally the most predictable option for structured workflows. Credentials belong to the worker and are independently scoped.
- Use provider-native remote MCP endpoints when the vendor actually documents one, supports the required actions, and permits the intended use. Alternatively build a thin Farhaven-owned MCP adapter over its approved API. A DeerFlow client can connect to local stdio or documented remote transports with its own credentials.
- OpenAI's Responses API supports remote MCP with app-supplied authorization, and the Agents SDK can launch local stdio MCP servers. This can preserve OpenAI reasoning without requiring ChatGPT to be open or an account automation to run. The API's legacy connector_id list is limited and the official docs mark it deprecated for models released after September 1, 2026; don't design around that interface or assume Zillow/TinyFish are included. The app must handle OAuth separately.
- Never export session cookies, retrieve ChatGPT's private OAuth tokens, or impersonate the owner's browser to bypass licensing/access. If a necessary source is not independently accessible, retain it as a disclosed human/ChatGPT-assisted input until an authorized substitute is validated.

## Recommended target architecture

~~~mermaid
flowchart TD
    Schedule["Railway cron / Cloud Run job<br/>or workflow scheduler"] --> Runner["Private Python run controller<br/>pinned release + lock + run ID"]
    Manual["Owner manual run"] --> Runner
    Runner --> Adapters["Provider adapters<br/>owned credentials"]
    Adapters --> Feed["Licensed listing feed / RentCast"]
    Adapters --> Mail["Gmail / broker inputs"]
    Adapters --> Evidence["Drive / permitted media"]
    Adapters --> Fallback["Bounded TinyFish / human exceptions"]
    Adapters --> Norm["Normalize + dedupe + status recheck"]
    Norm --> Artifact[("Private run artifacts<br/>checkpoint, coverage, sources, digests")]
    Norm --> Research["Optional research agent<br/>DeerFlow / model API / human"]
    Research -->|"structured cited observations"| Norm
    Norm --> Core["Existing Farhaven Python core"]
    Snapshot["Google Sheets snapshot / owner state"] --> Core
    Core --> Verify["Independent validator<br/>IDs, freshness, math, risk, owner rules"]
    Core --> Artifact
    Verify --> Gate{"Explicit approval + publication gate"}
    Gate -->|"Shadow / blocked"| Review["Research queue + run log"]
    Gate -.->|"Approved after acceptance"| Writer["Restricted idempotent writer<br/>precondition + readback"]
    Writer --> Master[("Canonical master Sheet")]
    Review --> Master
    Master --> Snapshot
    Master <-->|"native Google services"| UI["Existing Deal Watchlist"]
    Git["GitHub CI / pinned image + config"] --> Runner
    Git --> UI
    AgentAPI["Optional Farhaven MCP<br/>read-only calculations / evidence"] --> Core
    Research --> AgentAPI
~~~

All components above are **target design** except the existing core, canonical Sheet, dashboard and CI. The dotted approved writer remains disabled until cutover. The research agent should not be the scheduler's sole owner, the only durable memory, or a privileged publisher. The feedback loop must be bounded: a record can be enriched only within run budget and explicit source scope, not indefinitely.

### Proposed interfaces and durable state

Keep the first implementation modest. Add a small transport/orchestration package around current public functions, not a second underwriting engine. Proposed names are design guidance, not existing files.

| Interface | Contract |
| --- | --- |
| ListingProvider.search(query, cursor) | Structured properties, reported total/cursor, source and observation time, coverage/limits; distinct error versus empty result |
| ListingProvider.recheck(identity) | Address/ID-matched status and ask, listing event date, observed_at and source link; conflict/unknown explicit |
| EvidenceProvider.fetch(ref) | Authorized source ID, actual bytes/HTML or structured response, date, content digest; no blind browser scraping |
| ResearchAgent.enrich(property, evidence) | Typed media observations, condition and rehab scope, comp candidates and rent/loan evidence, gaps; source-linked; schema validation outside model |
| WorkbookStore.snapshot() | Fresh master ID, headers, stable IDs, all owner fields including BS and BR notes, formula grids, current availability, coverage, version/hash |
| Core.evaluate(scan) | Existing prepare_run / run / validator inputs and outputs, config and catalog versions, calculation IDs, full ledger and proposals |
| Publisher.preview(plan) | Diff + protected field assertions + source/evidence gates; no mutation |
| Publisher.apply(approved_plan) | Separate narrowly authorized service; idempotency key, exclusive run coordination, fresh precondition, exact readback and conflict handling; not implemented |
| RunStore / notifier | Store run ID, commit, config/catalog hash, source and call counters, partial failures, artifacts and readback; actionable summary after approval |

Start with a private persistent volume or object storage for checkpoint, verified quota ledger and immutable run artifacts. Use atomic file replacement, one runner and explicit retention; do not commit raw listing payloads, credentials or personal records. Introduce a small transactional job/lease store (SQLite with a single durable worker, or Postgres if multiple workers are actually needed) only when concurrency or durability requires it. Keep the canonical business dataset in Sheets until migration is intentionally scoped. A later database must not create two writable sources of truth. Partition service identities, audit access, back up state and define deletion/retention.

## Orchestrator options

| Option | What it solves | Tradeoffs | Recommendation |
| --- | --- | --- | --- |
| Railway scheduled Python job or Cloud Run Job + scheduler | Independent deterministic daily runs, existing CLI reuse, explicit config and logs | Must implement checkpoint/lock/budget/alerts, provision secrets and listing feed; Railway schedule UTC and skips overlapping job | **First choice for the small core** |
| GitHub Actions scheduled workflow | Very low infrastructure for early shadow proof; reuses CI and source archive | Schedule delays/dropped runs possible; ephemeral runners require durable external state, secrets and checkpointing | Useful bridge/testing, not best durable primary runner |
| Prefect | Python-native task states, schedules, retries, caching, observability | Additional server/cloud and execution worker; still need provider auth and publication safeguards | Good if multiple jobs or recovery complexity grows |
| DeerFlow 2.x | Self-hostable agent harness, skills, MCP, sandbox, memory, subagents and scheduled tasks | More deployment surface, model credentials/cost, sandbox/network isolation, database and authentication; does not solve missing licensed data or deterministic gates | **Good research sidecar or broader assistant UI**, not required for every daily scan |
| OpenAI Agents SDK / Responses API or LangGraph | Programmable agent with typed tools and optional remote MCP, more control over evidence schema | Implement job controller, state/retries, provider adapters, permissions; model API usage separate from ChatGPT subscription | Good if a thin custom evidence agent is enough |
| Make / n8n | Quick integration workflows or inbox/webhook events | Avoid spreadsheet formula chains and duplicated numeric policy; state, approvals and error recovery require design | Peripheral triggers/notifications, not canonical underwriting |

DeerFlow's [official repository](https://github.com/bytedance/deer-flow), [architecture](https://github.com/bytedance/deer-flow/blob/main/docs/ARCHITECTURE.md) and [MCP integration guide](https://github.com/bytedance/deer-flow/blob/main/docs/guide/mcp.md) describe the newer 2.x harness and local/remote tool integration. Its scheduler may be useful after a pilot, but keep the deterministic job contract and publisher separate. Deploy only privately authenticated, isolate agent sandboxes, pin dependencies and expose only scoped tools. No unrestricted shell with production credentials.

A practical sequence is **deterministic job first, DeerFlow optional**. Replacing the agent without replacing data access will simply move the same bottleneck to a new platform. A single daily process often needs no always-on LLM orchestration. If visual research is expensive, invoke a model only on novel or decision-changing evidence, keep the model response schema stable, and cache evidence by content digest. Preserve an approved manual review queue. Do not make one model vendor a hard dependency of numerical calculation.

## Migration milestones and acceptance

### Phase 0 — establish current baseline (now)
- Keep scheduled ChatGPT task in shadow. Confirm two consecutive actual unattended runs with exact main SHA, tests, complete coverage where possible, actual Python report and independent validator outputs.
- Track connector/provider gaps, latency, calls, missed photos and uncertain evidence. Retain actual artifacts privately. Dashboard and its releases remain stable.
- A docs change, an offline replay or a green deployment does not satisfy this acceptance.

### Phase 1 — move scheduling and computation out of ChatGPT
- Add a pinned private container image/entrypoint around existing core; no new underwriting logic. Add config schema, secret loading, run ID and structured step logs, bounded timeouts, lock and durable quota/checkpoints.
- Provision a dedicated Google read identity for the canonical workbook and approved evidence folders. Validate OAuth/ADC in the actual runtime and compare native read against current connector snapshot, including owner BS state and BR notes. Fix the current A:BR-only writer snapshot contract before any future mutation.
- Pilot offline fixtures then one real read-only scheduled run. Use the exact current tested commit and preserve the existing agent for gaps. No paid calls without explicit budget approval.

### Phase 2 — replace source adapters, largest risk
- Compare licensed listing feed/provider API access against current search market by market. Measure reported/retrieved/unique counts, status conflicts, freshness, exact-address matches, asking-price matches and gallery availability. Do not infer complete MLS coverage.
- Pilot the direct RentCast adapter on a verified quota; decide feed economics before daily scanning. If the authorized Zillow equivalent is unavailable, do not pretend its search has been replicated.
- Implement targeted inbox/evidence adapters and explicit photo fallback. Fetch once; cache and refresh by source change; reject ambiguous identity. Collect actual media for high-value decisions only.
- Keep an exception queue if any provider remains unavailable. Do not publish on stale evidence.

### Phase 3 — optional agent portability
- Extract the useful current skills/automation instructions into versioned prompts and JSON schemas in this repository (sanitized; no account secrets). Separate business config, data contracts and model prompts.
- Test a private DeerFlow or lighter Agents SDK sidecar against the same evidence cases and local stdio Farhaven MCP; do not fork finance calculations. Restrict tool list and credentials, validate outputs, use human escalation for legal capacity, conflicting source or lender evidence.
- Evaluate on decision quality, citations, complete media review, cost, retries and failure modes, not agent verbosity. Require reproducible equivalent results and known gaps.

### Phase 4 — safe persistence and cutover
- Implement explicit isolated test-workbook policy, not a flag that bypasses the master lock. Provision a separate approved disposable native file and write-capable identity only there.
- Exercise full candidate/finance plan, fresh source and snapshot comparison, exact native readback, retry after interrupted write, changed formula/header, duplicate ID, row reorder, stale source, protected manual term, and concurrent owner edits. Protect BS favorites, BR notes/status, Best B, user formulas and manual terms. Script locks are not shared with external clients: use coordinated single writer/maintenance window plus fresh preconditions and post-write detection, and do not claim distributed compare-and-swap Sheets lacks.
- Validate exact shortlist intersection and independent validator; publication is an explicit separate approval. No Best replacement on incomplete backlog/status coverage and no alert without material-change dedupe.
- Obtain owner authorization for production scope after two successful unattended runs and non-production write/readback acceptance. Stage limited write first, verify and monitor. Keep a rollback plan, no duplicate schedules or writers; disable old ChatGPT schedule only after verified cutover.
- Owner-initiated dashboard state and automatic CI releases remain available. Alerts start as run failure/status reporting; sending emails, offers or vendor requests requires its own explicitly authorized workflow.

### Phase 5 — optional standalone product UI
- Only after a real multi-user/workflow need, add a private authenticated app API and role-scoped frontend. Reuse all core logic and current card/table/map/plan design. Authorize each operation server-side; no investor access to entire workbook or raw financial evidence. Move persistence to a transactional store only with a deliberate single-authority migration.
- Add company-wide operations connectors as separate bounded domains; do not turn the scout into a mega-agent with broad write access.

## Definition of independent operation

A successful migration means:
- Running the scheduled acquisition workflow from an authorized infrastructure identity, without a ChatGPT conversation, account connector, or user clicking Run.
- The current source, config version and all evidence artifacts are retrievable and reproducible.
- Source coverage, quotas, failures, alert dedupe, owner decisions and financial arithmetic can be independently verified.
- The dashboard works regardless of model provider or whether ChatGPT/DeerFlow is running.
- Permission and write gates are enforced by code and service identity, not just an agent prompt. Unknown data never becomes verified by formatting, and the owner retains control.

## External technical references (checked 2026-11-26)

These describe possible capabilities, not configured Farhaven access.

- [DeerFlow](https://github.com/bytedance/deer-flow) · [architecture](https://github.com/bytedance/deer-flow/blob/main/docs/ARCHITECTURE.md) · [MCP guide](https://github.com/bytedance/deer-flow/blob/main/docs/guide/mcp.md).
- [OpenAI API remote MCP and legacy connectors](https://developers.openai.com/api/docs/guides/tools-connectors-mcp) · [Agents SDK MCP transports](https://openai.github.io/openai-agents-python/mcp/).
- [Railway cron jobs](https://docs.railway.com/cron-jobs) · [GitHub scheduled workflow limitations](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows) · [Prefect](https://github.com/PrefectHQ/prefect).
- [Google Sheets OAuth scopes](https://developers.google.com/workspace/sheets/api/scopes) · [Sheets platform](https://developers.google.com/workspace/sheets).
- [RentCast sale listings](https://developers.rentcast.io/reference/sale-listings) · [pagination](https://developers.rentcast.io/reference/pagination).
- [TinyFish vendor integrations/API/MCP](https://github.com/tinyfish-io/tinyfish-web-agent-integrations).

## Explicit open issues

The historical Best preview still needs current listing evidence. Live gallery/ARV comp acquisition and autonomous BRRR scenario selection remain incomplete. The current saved-plan totals are based on stored upfront cash and stabilized net, not modeled peak liquidity or post-refi remaining equity. The daily agent has not yet proven unattended execution; direct native writer is disabled; no verified standalone listing credential or alternative orchestrator deployment is documented. Live signed-in browser/map verification is distinct from mocked CI and API version verification. These are blockers to a fully independent production scout, not blockers to the existing private dashboard.
