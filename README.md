# Farhaven Core

Private, reproducible acquisition intelligence for Farhaven Holdings. The system finds Detroit-area rental opportunities, evaluates legal paying capacity and property-level economics, preserves evidence, and presents a private investment watchlist. It separates **retrieval, evidence judgment, deterministic calculations, publication and presentation** so an agent or data provider can be replaced without rewriting the business.

**Architecture baseline:** 2026-11-26, main revision [950caa7](https://github.com/farhaven-holdings/farhaven-core/commit/950caa7de495d9564d0ff520471c24107272da6f), rules `2026-11-26.v17`, verified Apps Script release version 8. This describes the acquisitions/watchlist system, not a completed company-wide operations platform.

- [Deal Watchlist](http://deals.farhavenholdings.com) — private, Google-authenticated application.
- [Canonical master workbook](https://docs.google.com/spreadsheets/d/1TWkwM9AneI_1ueeb6y4EbbbkWyQb9m6itDNV60c5Sjw/edit) — the single operational source of deal records.
- [Architecture, connector inventory and standalone migration](ARCHITECTURE.md) — current and future diagrams, interfaces, risks and acceptance criteria.
- [Runbook](END_TO_END.md) · [Watchlist authority](WATCHLIST.md) · [Dashboard setup and releases](dashboard/README.md) · [Photo ingestion](LISTING_PHOTOS.md) · [Media review](MEDIA_REVIEW.md).

## 1. What is running today

| Component | State at baseline | ChatGPT required? |
| --- | --- | --- |
| Python underwriting / discovery / risk / validation | Implemented; passing regression and historical replay in CI | No, given inputs |
| Local read-only Farhaven MCP server | Six tools, stdio, CI smoke tested; no deployed remote endpoint evidenced | No; any compatible local client can use it |
| Deal Watchlist UI | Deployed Apps Script v8; Cards, Table, optional Map, favorites, notes, details and My deal plan | No |
| Google Sheets master | Live; seven tabs; owner actions write directly from Apps Script | No for dashboard; scout snapshots currently use ChatGPT tools |
| GitHub CI and release | Native GitHub Actions; latest [release verification](https://github.com/farhaven-holdings/farhaven-core/actions/runs/45913653848) passed | No for runs/deployment; ChatGPT connector is currently used to author PRs and inspect CI |
| Daily Deal Scout | ChatGPT automation enabled, daily 08:00 America/New_York; first scheduled run Nov 27, 2026; no recorded unattended completion at baseline | Yes |
| Live production scout publishing | **LOCKED: shadow read-only**. Only factual Scan Log writes authorized for the scheduled agent | Not enabled on any runtime |
| Independent provider / scheduler | Direct RentCast and authorized endpoint transport code exists; no standalone recurring acquisition job or authorized replacement feed established | Not yet operational independently |
| Agent vision and research | ChatGPT gathers current evidence, reviews accessible media, prepares structured inputs | Yes today; replaceable |

The five displayed Best records are historical research priorities, not a freshly validated publish set. Discovery or a listing thumbnail is not proof of availability, legal room count, rent, rehab or loan eligibility. An `Unverified` listing can be retained in Pipeline while being blocked from publication; do not suppress that distinction to improve presentation.

## 2. Current architecture

~~~mermaid
flowchart TD
    Owner["Owner in ChatGPT"] --> Agent["ChatGPT Deal Scout / Deal Evaluation"]
    Clock["ChatGPT automation<br/>08:00 ET daily · shadow"] --> Agent
    subgraph Connectors["ChatGPT-managed integrations (today)"]
        Zillow["Zillow structured search"]
        Gmail["Gmail leads / correspondence"]
        Drive["Google Drive / Sheets / Dropbox evidence"]
        Tiny["TinyFish exceptional retrieval"]
        GitTool["GitHub repo / tested artifact"]
    end
    Agent <-->|"authorized calls"| Connectors
    Agent --> Vision["Evidence reconciliation + actual media review"]
    Vision --> Payload["Timestamped scan JSON + sheet snapshot"]
    GitTool --> Payload
    Payload --> Engine["Deterministic Python<br/>prepare_run.py / run.py"]
    Engine --> Plan["Candidate and finance plans<br/>audit IDs + independent validator"]
    Plan --> Gate{"Fresh proof, matching math,<br/>owner approval and acceptance?"}
    Gate -->|"Current: shadow lock"| Report["Research report / factual Scan Log only"]
    Gate -.->|"Future: approved writer"| Master
    Agent -->|"Read snapshot; Scan Log only"| Master[("Canonical Google Sheets")]
    Report --> Master
    OwnerUI["Owner in browser"] <-->|"status / notes / favorites"| App["Private Apps Script Deal Watchlist"]
    App <-->|"native Sheets service"| Master
    App -->|"on-demand address geocode / map"| Maps["Google Maps native service"]
    Git["GitHub main"] --> CI["Native CI + dashboard deploy"]
    CI -->|"verified immutable release"| App
    Git --> GitTool
~~~

Solid paths represent current components or permitted actions; the dotted write path is not enabled. The engine and the browser UI are separate consumers of the same source of truth. The dashboard refreshes the workbook, not listing websites; its native Google calls do not pass through ChatGPT. See [ARCHITECTURE.md](ARCHITECTURE.md) for deployment boundaries and the replacement architecture.

## 3. Canonical data, ownership and lifecycle

The workbook ID in [config.json](config.json) and [WATCHLIST.md](WATCHLIST.md) is authoritative. The previous master is retired. Never create a parallel production tracker or treat the captured replay workbook as a writable test target.

| Tab | Purpose |
| --- | --- |
| BEST OPPORTUNITIES | Ranked selected view; owner status dropdown in B; stable property ID in P |
| Candidates | Discovery / research queue |
| Deals | Canonical property ledger: source, condition, assumptions, selected economics, evidence, owner state |
| Archive | Historical/rejected lead view; preserve reasons and source history |
| Operator Models | Operator assumptions and actual terms when available |
| Financing Options | Separate modeled alternatives; explicit recommendation, feasibility and evidence |
| Scan Log | Run audit, coverage, blockers and material outcomes |

Deals A is stable property ID, B:E identity, L availability, M review stage, N ask, P rehab, AQ listing URL, AR photo/media, AZ:BB recommended cash/net CF/CoC, BF:BG selected price/rent, BN buy-ready gate, BQ live owner status, BR persisted owner status and note metadata, BS independent favorite override. Owner notes are BR cell notes. Dashboard status edits touch BR and matching Best B; notes only BR metadata; favorites only BS. Blank BS preserves the old saved-membership convention until an explicit boolean is set.

The dashboard's My deal plan sums non-archived favorites across all views and filters:
- Monthly estimated net = sum of selected property net CF.
- Total cash needed = sum of selected scenario upfront cash.
- Blended annual CoC = 12 × summed monthly net / summed cash, **not** mean of individual returns.
- Missing required values hide the affected total and return; zero/negative total capital does not produce an infinite return.

These figures are hypothetical stabilized projections, not current portfolio income or a guarantee of available financing. Never mix post-refi retained capital and acquisition cash under the same unlabeled denominator.

## 4. End-to-end pipeline

1. **Discover:** `discovery_queries.py`, `zillow_adapter.py`, `rentcast.py`, `rentcast_discovery.py`, `scan_market.py`, `filter_deals.py`. Search the configured broad buy box, not only the top five. Track query limits, pagination, coverage and source timestamps. An empty result is not proof a house sold.
2. **Normalize and reconcile:** `reconcile_sources.py`, `enrich_listings.py`, `recheck_backlog.py`. Match street/city/state/ZIP and canonical ID; reject stale, duplicate or conflicting facts. Do not overwrite current prices or owner decisions with a separate media observation.
3. **Price and underwrite:** `preliminary_screen.py`, `scenarios.py`, `expense_model.py`, `analyze_deal.py`, `funding_research.py`, `refinance.py`, `optimize_deal.py`. Compute the real owner share, property expenses, cash in, debt service and cash flow. Retain near-target or financing-research leads.
4. **Assess execution:** `execution_risk.py`, `core_rankings.py`. Check full-gut, condition, legal capacity and funding constraints. Rank financially qualifying research cases by execution-adjusted first-year CoC, not arbitrary rehab tiers.
5. **Optional research:** `listing_photos.py`, `photo_backfill.py`, `media_intake.py`, `media_review.py`, `estimate_rehab.py`, `analyze_layout.py`, `layout_geometry.py`, `layout_tasks.py`, `layout_artifact.py`, `annotate_floorplan.py`. Actual image retrieval and model judgment are external; the code validates manifests, costs and proposals. This work cannot silently replace the core ledger.
6. **Package and validate:** `run.py`, `prepare_run.py`, `audit_trail.py`, `publication.py`, `scripts/validate_watchlist.py`. Calculate scenario IDs, exact math, freshness, owner decisions and independent gating. Produce auditable plans rather than unapproved writes.
7. **Plan persistence:** `candidate_sync.py`, `watchlist_plan.py`, `watchlist_sync.py`, `end_to_end.py`. Check headers, existing IDs, formulas, owner controls and snapshot hash; separately plan candidate/finance updates and Best. Apply/readback remains disabled on master.

Outputs include the complete candidate ledger, discovery counts and coverage, as-listed and screening shortlists, conditional improvement and funding research, capacity and layout research, media report, execution sensitivity, calculation records and publication/readback plans. A shortlist is a view, not the dataset. See [END_TO_END.md](END_TO_END.md) for reproducible commands and current restrictions.

## 5. Business rules and finance

The current source of truth is `config.json`; validate it and `rehab_rates.json` with `validate_config.py`. Do not copy stale prompts into application code.

| Rule | Current configuration |
| --- | --- |
| Owner revenue share (default operator model) | 40%; verified fixed owner rent overrides where supported |
| Resident rate planning assumptions | Detroit $1,000; Warren/Center Line $1,500; Southfield/downriver $2,000; inspect configured market groups and adjacent-market assumptions |
| Paying rooms | Explicit capacity; no automatic caretaker deduction and no unverified extra bedroom |
| Reserve | 10% of Farhaven owner rent |
| Financial qualification | $1,000/month net CF and 30% stabilized CoC; 35% preferred |
| Negotiation | Ask and bounded discount steps ($500, up to $10,000), unaccepted discounts conditional |
| Preliminary financing | 80% LTV, 7.5%, 30 years, $75k modeled lender minimum; **illustrative, not an actual approval** |
| Full gut/reconstruction | Hard PASS; other rehab levels evaluated through economics and execution risk |
| Investor pre-debt hurdle | Separate investor-specific calculation, not a universal scout gate |

Cash needed includes down payment, rehab, closing, holding and other supplied upfront costs. Net CF = owner rent less taxes, insurance, other owner costs, owner reserve and debt service. CoC = annualized net / actual cash invested. The engine separately models first-year setup delay and extra rehab contingency/incremental carrying costs, crediting already budgeted hold costs. These are conservative planning sensitivities, not measured probabilities.

**Funding opportunities:** a lender minimum is a constraint on that lender, not a property-level rejection. `funding_research.py` can retain a smaller-balance financing sensitivity; `refinance.py` calculates bridge-to-permanent cash recovery from explicit acquisition/exit terms, ARV and source, payoff, qualifying rent, LTV, DSCR and fees. A zero or negative retained capital balance is not infinite CoC. It does not yet autonomously acquire ARV comps, verify lender terms, generate all plausible BRRR exits, model rehab reimbursements/peak liquidity, or choose a refi as the canonical dashboard scenario. Those are explicit improvement items, not assumed live features.

Sober living is separate from independent living. For the configured Detroit high-capacity research ZIPs, require legal capacity and sourced operator terms; no automatic higher resident density or rent.

## Expense and owner-income model
One deterministic expense estimator is used by preliminary screening. Priority: documented prospective annual taxes -> sourced SEV times non-homestead district millage -> sourced market value or asking price times 50% assessment proxy and non-homestead mills. Use the highest district rate within the city if unknown, a 1% administration allowance, and separately sourced flat assessments. The official statewide published rates are 2025, not a claim of current parcel taxes. Negotiating price does not automatically change assessed value. Historical seller bills and one-off tax payments do not establish annual post-transfer taxes.
Insurance: use a current property/use-specific annual premium when available. Otherwise use the median of paired historical premium/coverage-dollar or premium/above-grade-sqft observations, multiplied by the target's exposure, rounded upward to the next $50 with a $1,350 screening floor. Prefer sourced dwelling coverage, then sourced above-grade sqft, then provider living area (basement definition uncertain), then a provisional 350 sqft per listed bedroom if size is unavailable. Require three paired local observations or use the Detroit reference. Five Detroit and one Wyandotte observations include historic and prospective quotes, not uniformly active policies. Detroit size-normalized rate is $1.65/sqft; coverage-normalized median is approximately $6.51 per $1,000 of coverage (four observations). Flag extrapolation outside sample size range, lack of local observations, and intended-use verification. A 5-bedroom property with the same measured size as a 3-bedroom property is not automatically more costly to insure; obtain a quote for its actual occupancy and use. This is a screening heuristic, not an insurer rating model. Do not treat insurance as a percentage of purchase price. Include use, coverage, deductible and replacement value verification before purchase. Downside insurance allowance is 125% of base.
Owner rent = verified paying residents × gross per resident × owner share, or explicit sourced fixed owner rent. Existing owner reserve policy remains 10% of Farhaven rent (5% routine maintenance and 5% capital reserve as provisional components). The investor pre-debt yield uses stabilized NOI after routine maintenance, before CapEx and debt. Cash flow deducts both reserves and all owner operating expenses and P&I. CoC = 12 × net monthly cash flow / actual acquisition cash. Legacy pre-reserve NOI output is retained for compatibility, not used for investor approval. Conventional rent guidance (5% vacancy, 8% management, 5% maintenance, 5% CapEx) is an illustrative reference, not an automatically applied second charge against operator revenue. Master-lease vacancy and management assumptions depend on signed contract; verify owner-paid utilities, licensing, management and operator nonpayment exposure.
Sources: Michigan Treasury property tax estimator and annual millage tables; Detroit assessor FAQ; BiggerPockets rental calculator and expense guidance; source-linked Farhaven insurance and ledger records in config.json. Historical and manual workbook rows may use older assumptions and 30-year formula conventions. The core writer plans use explicit tax and insurance inputs and reject unsupported terms; do not silently overwrite protected legacy financials.

## 6. Rehab, layout and photos

`rehab_rates.json` maintains contractor, task and provenance-linked rate records, rather than hardcoded vendor rates. Historical job totals are comparables rather than unit prices. Historical installed LVP anchor is $3.50/sqft subject to scope; paint $200/room and tub reglaze $280 are owner planning anchors, not quotes for every project. Ambiguous or blocked units do not price a scope. `estimate_rehab.py` requires explicit quantities, units, sources and contingency.

Authorized gallery bytes are registered with `media_intake.register_image` and digest; a header check is not a visual review. Incomplete galleries remain incomplete. A bathroom/bedroom conversion is a separate conditional proposal with evidence, incremental cost and operator terms; a floorplan annotation does not certify legal capacity. Run `python annotate_floorplan.py plan.png zones.json --width 1000 --height 800 --output proposal.svg` with actual dimensions and normalized concept zones; it is not an architectural plan.

Display-photo ingestion reuses explicit provider photo evidence or address-matched JSON-LD from already retrieved listing HTML. No inferred CDN path, unauthorized scraping or stock-house substitute. Zillow's tested structured connector results did not contain usable photo fields despite visible widget imagery. TinyFish is a limited exception for unresolved records; a historical batch had incomplete and duplicate results. AR-only backfill is a separate authorized action and cannot verify listing status or condition. Blank or failed photo URL displays a neutral, aligned placeholder.

## 7. Run and develop

Python 3.10+; the core uses the standard library. CI uses Python 3.12. From a trusted checkout:

~~~sh
python -m unittest discover -s tests -v
python replay_smoke.py
python replay_sheet_plan.py
python run.py listings.json --as-of YYYY-MM-DD --output results.json
python prepare_run.py scan.json --output run-report.json
~~~

Supply the actual observation date rather than relabeling a historical record. `listings.json` contains a properties array (address, city, state, ZIP, bedrooms, ask, status, checked date and source). Explicit finance scenarios supply cash costs, loan, rate, term, expenses and lender terms. Optional evidence, capacity, media and refinance inputs remain separate. `scan.json` adds offset-aware scanned_at, source coverage and a native watchlist snapshot. Extract the emitted validator_input and run the independent validator; see [runbook](END_TO_END.md). Neither example sends a message or authorizes publishing.

Optional local MCP adapter:

~~~sh
python -m pip install -r requirements-mcp.txt
python scripts/check_mcp.py
python mcp_server.py
~~~

Six read-only tools: business_rules, underwrite, price_rehab, inspect_layout, compare_refinance, evaluate_scan. Current transport is stdio only; no public remote MCP server or production deployment. A future DeerFlow, Agents SDK or other MCP client can start this process using its own checkout and credentials. MCP exposes functions, not the ChatGPT account's external connector authorization.

## 8. Dashboard and release process

`dashboard/Code.gs` is the owner-only Apps Script backend and browser UI. It reads the master directly, validates active/effective owner identity, checks stable IDs and expected state on writes, uses a script lock and verifies readback. The lock does not cover external Sheets writers. Maps use native Google geocoding/static map service on demand, strict address matches and no invented pins. CI uses synthetic maps, photos and Sheets mocks; real signed-in rendering/service availability still needs owner verification.

The dashboard workflow runs backend, deployment and Playwright browser acceptance tests. A successful relevant push to main (or manual dispatch on main) invokes `dashboard/deploy.mjs`, which uses GitHub repository secrets `APPS_SCRIPT_ID`, `APPS_SCRIPT_DEPLOYMENT_ID`, `CLASPRC_JSON`. Do not print or commit their values. The script refreshes OAuth, verifies owner and private deployment, checks current main and unpublished edits, verifies immutable source, updates the existing deployment ID once, and checks version/URL/access. A stale readback is retried with GETs; an existing matching version is reused. No separate public deployment is created.

Regression CI packages the tested source archive and checks the optional MCP server and both frozen replay paths. Application release CI is not the acquisition schedule; deploying the UI cannot activate scout writes. Do not merge failed checks. [Dashboard details](dashboard/README.md).

## 9. Standalone direction

**Recommended:** keep this core, master sheet and current UI. Replace the ChatGPT daily runner with a small scheduled Python service using owned provider credentials and durable checkpoints; put any LLM or DeerFlow on the evidence/research side of the boundary. Do not put the numeric logic, owner rules or publish decision inside an agent prompt.

A standalone client can use provider-native MCP servers where separately authorized, or direct APIs. ChatGPT's app connections are not transferable tokens or an automatically callable external gateway. The largest migration blocker is obtaining equivalent **authorized listing coverage**, plus a durable identity for Sheets and media. RentCast is already an optional direct transport, but provider quota, coverage, photo access and economics need verification. A broker/MLS licensed feed may be a stronger long-term source; do not assume Zillow's ChatGPT connector has a public equivalent.

The detailed [architecture and migration roadmap](ARCHITECTURE.md) covers the connector-by-connector replacements, DeerFlow vs a simple job runner, future interfaces, proposed durable state, credential boundaries and cutover acceptance.

**Current safety gate:** two actual consecutive successful unattended shadow runs and an expressly approved separate disposable-workbook write/readback acceptance test, then separate owner authorization before production publishing. No paid scan, email alert, vendor outreach or Best mutation during shadow. Preserve the existing daily task until a replacement is verified. No production switch is implied by this documentation.

### Capital-aware strategy comparison (shadow)
The existing core now emits a `strategy_comparisons` research view even in core-only runs. It compares cash, purchase financing, bounded offer cases, smaller-balance financing sensitivities, and explicitly supported refinance inputs. It selects one pursuit recommendation by both financial hurdles, structural feasibility and execution-adjusted return on capital at risk (time-weighted when refinance timing and liquidity evidence are supplied); a speculative exit or unaccepted price does not beat a passing modeled purchase merely because retained CoC is higher. Full gut gets no pursuit. Cheap properties can legitimately favor cash when financing is unavailable or inferior. No assumed ARV, quoted terms or infinite CoC. Conditional refi peak cash uses the conservative no-rehab-reimbursement-until-spent basis, and retains separate before-refi cash, remaining capital, excess recovery, upfront return and post-refi CoC. Missing term/ARV and unsupported multi-note/JV structures are explicit research gaps. The legacy independent publication gate remains unchanged.
The optional extended Financing Options grid uses A:W unchanged plus X:AN metadata, with comparison rows at 201+ and exactly one PURSUE per property; legacy RECOMMENDED formulas only inspect 2:200. The planner emits typed comparison-row plans only when supplied a complete extended grid; it preserves manual comparison rows, refreshes engine-owned rows by calculation ID, and retains superseded rows as historical. Production writes remain locked. The dashboard reads the explicit current PURSUE row, validates its arithmetic and ask basis, displays the chosen strategy and retains alternatives in the detail flyout. Missing, stale or conflicting rows fall back to legacy purchase estimates. Saved-deal totals aggregate peak upfront liquidity and blended upfront CoC; separately show remaining capital and retained CoC if a refi strategy is selected. No new service.

The dated `scripts/stephens_strategy_replay.py` reproduces the owner's November 26 Stephens Road financing comparison and emits typed strategy rows without any network or writes. The proposed $180k ARV, $25k rehab, modeled exit terms and lender qualifying rent are sensitivities, not confirmed appraisal/quote/occupancy. Its research recommendation uses actual upfront-capital efficiency, not merely the highest post-refi CoC.

## Seller-motivation discovery (v18)

Run `python seller_motivation.py` to emit independent Zillow keyword searches across the configured regions, plus price-reduction and long-DOM searches. Execute each emitted request separately (keywords use AND), and run `python seller_motivation.py --response response.json --signal 'motivated' --as-of YYYY-MM-DD` on each response. If capped, repeat the relevant request using `--group` (detroit, macomb, eastpointe, southfield_downriver) and record any remaining incomplete coverage; do not claim exhaustive coverage. Combine normalized properties with ordinary discovery results before running the existing canonical deduplication and underwriting. Preserve actual listing descriptions and dates; a semantic search match or zero/auction placeholder is not proof of seller motivation or a purchase price. Verify live listing text and history before adding source-backed evidence; `price_history` entries need date, actual price and source URL. No offer or financing terms are inferred from keywords. 

A provisional bonus of up to two percentage points of first-year adjusted CoC is used only as a ranking preference among otherwise financially qualifying, unblocked deals; displayed returns and all financial gates remain unchanged. Motivation is not a quantified probability and never bypasses the $10k standard discount range, full-gut exclusions, current evidence, capacity, financing or independent publication gates. Motivated leads can enter Best normally when they satisfy the same requirements. The existing candidate planner records source-derived signals in Next Move; the dashboard adds a seller-signals filter and label using that marker, without a new table or schema. Existing protected/Best-linked rows are not rewritten by candidate ingestion. Shadow mode remains read-only except Scan Log.
