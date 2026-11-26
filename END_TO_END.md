# Run the deterministic candidate pipeline

`end_to_end.py` is the command-line orchestrator. It loads the configured buy box, generates exact search queries, checkpoints each response, handles capped results, runs the existing underwriting engine, produces formula-preserving Deals and Financing Options writes, executes the independent publication validator, and optionally applies and verifies the writes through the native Sheets REST API. No model is invoked.

## Reproduce a captured run (no network calls)

```
python end_to_end.py --checkpoint /path/to/checkpoints.json --snapshot /path/to/native-snapshot.json --out /path/to/run
```

The checkpoint is an array of `{query,results,total,checked_at}` entries captured from an authorized listing source. The snapshot is produced by `GoogleSheets.snapshot()` or `make_snapshot(deals,best,finance)` using the canonical workbook. Use the current business date. Do not relabel an old run as fresh.

## Run against a configured listing endpoint and Google Sheets

An authorized endpoint must accept the JSON returned by `discovery_queries.request()` and return the structured search shape (`results`, `resultCounts.totalMatchingCount`). The ChatGPT Zillow connector is not a standalone API credential; no public Zillow endpoint is assumed. Configure the actual authorized endpoint separately.

```
python end_to_end.py --provider-url "$FARHAVEN_LISTING_API_URL" \
  --checkpoint state/zillow-$(date +%F).json --max-calls 60 \
  --out runs/$(date +%F) --write
```

Set `FARHAVEN_LISTING_API_TOKEN` securely in the execution environment. Authenticate to Sheets using `GOOGLE_SHEETS_ACCESS_TOKEN` or Google Application Default Credentials (with `google-auth` installed and the test file shared with the identity). Writes are hard-locked to the approved test workbook. Use a persistent state directory and one job at a time. Create the state directory before running.

## Optional direct RentCast source

The same exact-tier query plan can be executed against the documented RentCast REST API (including ZIP searches and pagination). This option requires an actual API key, explicit run budget, and an existing verified billing-cycle quota ledger. It is NOT enabled by default. Use a separate checkpoint from Zillow. A full search uses up to 38 first-page calls plus pagination, so do not schedule daily on a 50-call monthly allowance. A failed request consumes a ledger call and is not automatically retried. Example:

```
python end_to_end.py --rentcast-ledger state/rentcast-budget.json \
  --rentcast-cycle VERIFIED_CYCLE_ID --max-calls 38 \
  --checkpoint state/rentcast-$(date +%F).json --out runs/$(date +%F) --write
```

Set `RENTCAST_API_KEY` securely; initialize the persistent ledger only after confirming provider balance (`billing_cycle` and `remaining_calls`, at most 50). No paid API requests are authorized by running a replay. Do not commit raw listings, keys, snapshots, or run output.

## Safety and current scope

- Existing property IDs and owner-controlled underwriting remain intact; changed existing inputs are flagged for reconciliation, not silently overwritten. Repeat ingestion cannot duplicate rows or financing scenarios.
- Candidate base economics are at asking price; a separate conditional financing scenario represents the tested target price. No synthetic accepted offer is written.
- Raw search results do not establish independent listing-level availability or verified rehab, legal capacity, operator rent, or lender terms. The independent validator prevents these preliminary records from reaching Best or email. This runner does not mutate Best or send messages. Candidate ingestion is independent of those gates.
- An incomplete provider response is not complete market coverage; coverage and rejected rows are recorded. Standalone live operation requires authenticated provider and Sheets transport in the execution environment. This branch is test-only until owner approval.

Run `python -m unittest discover -s tests` for unit/regression checks.
