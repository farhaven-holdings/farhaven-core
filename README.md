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

Config is versioned in config.json. Market rates are planning assumptions, not operator commitments. Eastpointe rate, reserve basis and freshness policy require confirmation. The pipeline generates cash and supplied lender scenarios at asking price and in $500 discount increments up to $10,000. It returns the highest tested qualifying price and, when available, a stronger-return scenario (35% CoC). Unaccepted offers are conditional investigation leads, not confirmed deals. A $100/month near-target review band is provisional; all other candidates remain in results. Rehab alone does not exclude a deal. RentCast has a one-page API adapter with a caller-supplied remaining quota; the API is only mock-tested and no live call or automated scan is configured. Photo assessment, historical-cost enrichment, refinance, central sheet synchronization and scheduling are not implemented. The caller supplies costs, financing and legal/estimated capacity. Never commit real API keys or private listing payloads.

CI runs unittest on pushes and PRs. Do not merge until results are verified.

## Layout opportunities
The layout module flags four-plus bedrooms with fewer than two bathrooms, description cues and available floor plans. This is a soft preference, never a listing exclusion. It does not inspect image pixels. The caller can supply description, bathrooms/full_bathrooms, square_feet, photo_refs and floorplan_refs. To price a conversion, pass layout_proposals with baseline_scenario_index, added_bedrooms, added_full_bathrooms, location, evidence_refs, incremental_rehab, cost_source and incremental_monthly_costs. Optionally supply proposed_fixed_owner_rent and rent_source. Conversions are reported separately as conditional, never promoted to verified capacity. No extra rent for a bathroom without sourced operator terms. Media retrieval, AI inspection and annotation remain unimplemented.

## Media and rehab modules
- MEDIA_REVIEW.md: agent instructions and historical examples. Fetch and inspect actual authorized images in the agent runtime; the connector is not accessible directly from standalone Python. No autonomous gallery fetching or model API call is implemented.
- media_review.py: reconcile available media IDs with agent-reported visual findings; cannot prove actual image viewing independently.
- rehab_rates.json: historical conversation pricing anchors pending original evidence reconciliation. Scope comparables are not unit rates. estimate_rehab.py prices quantity x unit rate, with explicit contingency and missing-price gaps. The pipeline reports it separately from the supplied baseline rehab budget; do not automatically substitute an incomplete scope.
- annotate_floorplan.py: creates an SVG embedding the original local PNG/JPEG plus normalized, labeled rectangular concept zones; dimensions are supplied by caller. Run python annotate_floorplan.py plan.png zones.json --width 1000 --height 800 --output proposal.svg with actual image dimensions. Zone keys: x,y,width,height,label,kind (bathroom or bedroom), normalized 0–1. Not a scaled architectural drawing.
- run.py accepts optional media_manifest, media_observations, rehab_scope and rehab_contingency_rate per property. No original gallery or contractor invoice live integration, image analysis runtime, or automated production schedule yet.
