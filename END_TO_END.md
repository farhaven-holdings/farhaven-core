# End-to-end execution runbook

See [README](README.md), [architecture](ARCHITECTURE.md), and [WATCHLIST](WATCHLIST.md). Updated 2026-11-26 after canonical master cutover. **Shadow read-only. No native live writes.** Prior test-era instructions to run end_to_end.py --write are obsolete. The former test workbook is now the live master; captured fixture IDs do not authorize a live write.

## Offline regression and historical replay

~~~sh
python -m unittest discover -s tests -v
python replay_smoke.py
python replay_sheet_plan.py
~~~

These use frozen fixtures, no network or model calls. Replay validates retention, historical research ranking, independent publication rejection and candidate/finance write-plan shape. The printed TEST_SHEET_REQUEST records are **not** authorized requests to apply. Do not relabel historical data as current or publish it.

## Agent-first current shadow workflow

1. Locate the current successfully tested main artifact. Verify SHA/test result, materialize and unpack in a real Python runtime, run regression/replay.
2. Recheck unresolved/Best listing identities and status; gather authorized current provider results and actual evidence. Record query coverage, source and listing event/observation dates. Preserve canonical owner state.
3. Read the actual master snapshot including formulas and owner fields; prepare scan.json with normalized properties, source coverage, offset-aware scanned_at, optional evidence and watchlist_snapshot. Existing planners require exact identity, Deals grid, current status, Best formulas/IDs, Financing Options and read_at. Do not fabricate missing fields.
4. Run the deterministic package and independent validator:

~~~sh
python prepare_run.py scan.json --output run-report.json
python -c 'import json; from pathlib import Path; r=json.loads(Path("run-report.json").read_text()); Path("scan-validate.json").write_text(json.dumps(r["validator_input"]))'
python scripts/validate_watchlist.py scan-validate.json --out validated.json
~~~

Read actual exit status and reports; check same property IDs, status/ask, selected scenario, calculations and first-year adjusted return. Missing/stale or conflicting evidence blocks promotion. Keep exact artifact, SHA/config, coverage, blockers and calculation IDs. Candidate ingestion is independent of Best, but neither plan is authorized to write in shadow. No automatic outreach, paid calls or email. Current ChatGPT scheduled task may append one factual Scan Log row and verify readback through its authorized connector.

## Standalone CLI: current-day checkpoints and dry-run

`end_to_end.py` generates exact search queries, checkpoints responses, handles caps, executes the engine, produces candidate and finance plans, and invokes the independent validator without a model. It can read the canonical master using direct Google Sheets REST. **--write is rejected at entry; GoogleSheets.apply also refuses mutation.** Its default TEST_ID name is historical; do not use it as an approved test-write destination. This runner does not mutate Best or send messages.

For captured authorized results with a compatible current-day snapshot:

~~~sh
python end_to_end.py --checkpoint /path/to/checkpoints.json \
  --snapshot /path/to/native-snapshot.json --out /path/to/run
~~~

Checkpoint is an array of {query, results, total, checked_at} entries. Snapshot uses GoogleSheets.snapshot() or make_snapshot(deals,best,finance) and must be complete/fresh for actionable planning. CLI validates current UTC date; use frozen replay helpers for historical reproduction. Outputs result.json, plan.json, requests.json, validation-input.json and validated.json. A result file is not a publication permission.

## Optional independently authorized listing endpoint (not configured here)

An approved provider must accept discovery_queries.request JSON and return results plus resultCounts.totalMatchingCount. ChatGPT Zillow tool authorization is not an API token and no standalone Zillow endpoint is presumed. Set FARHAVEN_LISTING_API_TOKEN securely and use the actual authorized endpoint. Configure GOOGLE_SHEETS_ACCESS_TOKEN or approved Application Default Credentials (google-auth installed and authorized to canonical spreadsheet) for snapshot reads, or use a native snapshot file. No secret committed. The CLI currently requests spreadsheet scope for ADC; provision a narrower read-only capability in the future worker where possible.

~~~sh
python end_to_end.py --provider-url "$FARHAVEN_LISTING_API_URL" \
  --checkpoint state/listing-$(date +%F).json --max-calls 60 \
  --out runs/$(date +%F) --spreadsheet-id "$FARHAVEN_MASTER_ID"
~~~

This is an example for an independently approved research runtime only, not permission to invoke paid calls. Set FARHAVEN_MASTER_ID to the canonical ID in WATCHLIST.md; do not reuse retired IDs. Create persistent state directory; run one job at a time; do not commit input/output.

## Optional RentCast direct transport (not enabled by default)

The same exact-tier query plan supports documented RentCast sale listing pagination. Requires actual API key, verified billing-cycle quota ledger, explicit run budget, permission to spend and separate checkpoint. A full plan uses up to 38 first-page calls plus pagination; do not schedule that daily on a 50-call monthly allowance. Confirm the provider's actual balance, limits and plan. A request is reserved before sending and ambiguous failures consume budget; no automatic refund/retry. The current scheduled shadow agent has no paid API permission.

~~~sh
python end_to_end.py --rentcast-ledger state/rentcast-budget.json \
  --rentcast-cycle VERIFIED_CYCLE_ID --max-calls 38 \
  --checkpoint state/rentcast-$(date +%F).json --out runs/$(date +%F) \
  --spreadsheet-id "$FARHAVEN_MASTER_ID"
~~~

Set RENTCAST_API_KEY securely. Initialize durable ledger with verified billing_cycle and remaining_calls (current code cap 50). Never run these examples to test a historical replay.

## Future writer acceptance

- Existing master, stable IDs, protected manual financials/owner decisions and formulas remain intact. Absence in search is never archive evidence.
- Candidate/finance sync is not Best publication. A conditional offer or illustrative lender case is not an accepted offer or approved loan.
- Introduce an expressly approved disposable native test target and isolated write identity before any writer enablement; the current CLI cannot write even that target. Require complete snapshots including BS favorites and BR note/status, atomic bounded requests, plan precondition, exact native readback, independent validation, concurrency/retry tests and owner authorization.
- Require two consecutive actual unattended shadow successes and separate test write/readback before production approval. Do not bypass hard locks or enable a second production writer. See the migration plan.
