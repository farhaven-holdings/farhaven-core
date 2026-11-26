# farhaven-core

Deterministic Farhaven business logic. Initial scope: discovery and provisional underwriting.

## Run
Python 3.10+; no third-party packages.
```sh
python -m unittest discover -s tests -v
python run.py listings.json --as-of 2026-11-26 --output results.json
```

Input: JSON object containing a properties array. Each property needs address, city, state, zip, bedrooms, asking_price, status, checked_on (ISO date), source_url, and for underwriting legal_paying_beds and a scenarios array. See tests/test_pipeline.py for example fields. Each scenario explicitly supplies price, rehab, closing, holding, other upfront costs, taxes, insurance, other monthly costs, loan amount, annual rate as fraction, term in years, and lender/minimum when financed. No inferred legal capacity.

Output: discovery decisions with reasons and price tiers, then financial results for candidate scenarios. Values are preliminary; no automatic purchase, publishing, or offer. Price hints are soft. Unknown/conflicting data requires review. No automatic caretaker deduction.

Config is versioned in config.json. Market rates are planning assumptions, not operator commitments. Eastpointe rate, reserve basis and freshness policy require confirmation. The pipeline generates cash and supplied lender scenarios at asking price and in $500 discount increments up to $10,000. It returns the highest tested qualifying price and, when available, a stronger-return scenario (35% CoC). Unaccepted offers are conditional investigation leads, not confirmed deals. A $100/month near-target review band is provisional; all other candidates remain in results. Rehab alone does not exclude a deal. RentCast has a one-page adapter with a caller-supplied remaining quota; live verification retrieved all 515 Warren listings reported by the provider in two calls. No recurring schedule is configured. Standalone photo retrieval, refinance, automatic Drive synchronization, master sheet publication and scheduling are not implemented. The caller supplies costs, financing and legal/estimated capacity. Never commit real API keys or private listing payloads.

CI runs unittest on pushes and PRs. Do not merge until results are verified.

## Layout opportunities
The layout module flags four-plus bedrooms with fewer than two bathrooms, description cues and available floor plans. This is a soft preference, never a listing exclusion. It does not inspect image pixels. The caller can supply description, bathrooms/full_bathrooms, square_feet, photo_refs and floorplan_refs. To price a conversion, pass layout_proposals with baseline_scenario_index, added_bedrooms, added_full_bathrooms, location, evidence_refs, incremental_rehab, cost_source and incremental_monthly_costs. Optionally supply proposed_fixed_owner_rent and rent_source. Conversions are reported separately as conditional, never promoted to verified capacity. No extra rent for a bathroom without sourced operator terms. Automatic media retrieval and AI inspection remain unimplemented; annotation is available separately.

## Media and rehab modules
- MEDIA_REVIEW.md: agent instructions and historical examples. Fetch and inspect actual authorized images in the agent runtime; the connector is not accessible directly from standalone Python. No autonomous gallery fetching or model API call is implemented.
- media_review.py: reconcile available media IDs with agent-reported visual findings; cannot prove actual image viewing independently.
- rehab_rates.json: historical conversation pricing anchors pending original evidence reconciliation. Scope comparables are not unit rates. estimate_rehab.py prices quantity x unit rate, with explicit contingency and missing-price gaps. The pipeline reports it separately from the supplied baseline rehab budget; do not automatically substitute an incomplete scope.
- annotate_floorplan.py: creates an SVG embedding the original local PNG/JPEG plus normalized, labeled rectangular concept zones; dimensions are supplied by caller. Run python annotate_floorplan.py plan.png zones.json --width 1000 --height 800 --output proposal.svg with actual image dimensions. Zone keys: x,y,width,height,label,kind (bathroom or bedroom), normalized 0–1. Not a scaled architectural drawing.
- run.py accepts optional media_manifest, media_observations, rehab_scope and rehab_contingency_rate per property. No original gallery or contractor invoice live integration, image analysis runtime, or automated production schedule yet.

## Evidence and optimization handoff
`run.py` accepts a separate optional `evidence` array alongside `properties`. Each evidence record uses the same address, city, state and zip, plus `evidence_source` and scan-date `observed_on`, and may supply descriptive/media/rehab/financing inputs. `enrich_listings.py` rejects stale, duplicate and conflicting evidence, and does not overwrite listing price, status, bedroom count or owner decisions. Reconcile newer listing facts through the listing-source path instead. Source connectors are invoked by the agent, not by standalone Python.

The output separates as-listed `shortlist`, proxy-based `screening_shortlist`, evidence-supported `improvement_queue` (including conditional conversion and complete-scope cost scenarios), and `capacity_research_queue` (one-extra-room economic upper bounds triggered by descriptive or spatial cues). An upper bound is NOT an actual rehab estimate, legally usable room or verified opportunity. The 400 sqft/listed-bedroom trigger is a configurable research heuristic. These queues never authorize publication. Rehab rates include source-linked historical paid tracker entries, not automatically refreshed contractor quotes.

## Contractor pricing catalog
`rehab_rates.json` separates tasks (ID, unit, default rate ID), contractors (ID, name), and linked rate records (task ID, contractor ID, range, unit, provenance, eligibility). Add contractors or quotes as data, not Python constants. A scope line supplies task_id, quantity, unit and evidence_refs; optionally specify contractor_id or rate_id. Defaults are explicit, competing eligible quotes from the same contractor require explicit selection, and incompatible units or blocked rates do not produce a total. Historical LVP rate is $3.50/sqft installed, subject to scope confirmation. Carpet rates are saved but excluded until the unit is confirmed. Earlier paid project totals remain comparables, not unit rates. The owner's $200/room and $280/tub instructions supersede older planning rates.

## Operational architecture and boundaries
- `validate_config.py` validates business assumptions and linked contractor data at the pipeline boundary. Core calculations remain standard-library only.
- `scan_market.py` provides a bounded RentCast scan using a persistent, caller-initialized JSON quota ledger (`billing_cycle`, `remaining_calls`). It reserves each request before sending it and does not refund ambiguous failures. The ledger must live on durable storage and reflect actual provider usage; no scheduled live scan is enabled.
- `zillow_adapter.py` accepts the observed ChatGPT connector's structured search response. It does not fetch a complete gallery or imply independent current status verification. `run.py` accepts `zillow_search` and explicit `zillow_active_filter` along with normalized properties.
- `refinance.py` calculates conditional bridge-to-permanent financing with explicit sourced ARV, bridge draws and payoff, lender terms, rent, closing costs, net cash recovered and post-refinance cash flow. It does not model reimbursement timing or peak cash needs.
- The sober-living strategy is separate from default independent living. No assumed resident density or automatic share; explicit legal capacity and sourced terms are required in configured Detroit ZIPs.
- `publication.py` requires fresh dated status evidence, matching ask, a direct listing link, valid math and owner decisions. It produces a dry-run plan only. `watchlist_plan.py` maps the plan to the existing canonical watchlist, checks exact headers and preserves existing IDs and owner statuses. Optional `watchlist_snapshot` requires `deals_identity` (Deals A:E), `deals_status` (Deals BQ:BR), `best` (BEST OPPORTUNITIES A4:P), and `read_at`, with matching offset-aware `scanned_at`. No live writes or alerts; verify complete sheet coverage and freshness before any future publisher integration.
- `mcp_server.py` is an optional local stdio MCP interface. Install with `python -m pip install -r requirements-mcp.txt`; run `python mcp_server.py` or verify with `python scripts/check_mcp.py`. It exposes six read-only tools and intentionally does not expose paid scans, offers or sheet mutations. A production remote endpoint requires authentication and deployment testing. No network service is started by the core.

## Production rollout acceptance
1. Keep the existing master watchlist and Git versioned config/catalog; no duplicate tracker or new database. Decide the canonical editable pricing/config source before enabling sync; use version and validation gates to prevent drift.
2. Verify a real property from current listing sources through actual gallery and/or floor plan evidence, itemized costs, property-specific post-transfer taxes, insurance, lender terms and rent evidence. Current connector results did not expose gallery bytes; alternate authorized media retrieval remains required.
3. Test full watchlist snapshot, dry-run upserts including historical recheck backlog, and owner status preservation against a non-production copy. Add a writer only after formula/readback and concurrent-edit safeguards. Never archive from absence in a scan.
4. Verify alert material-change dedupe and independent source checks before enabling email. No alerts are currently enabled.
5. Confirm the provider billing cycle and remaining quota, configure durable storage, and test authenticated MCP access from the intended agent runtime. No public endpoint, recurring scans or production publication are enabled.
