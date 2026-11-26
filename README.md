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

Config is versioned in config.json. Market rates are planning assumptions, not operator commitments. Eastpointe rate, reserve basis and freshness policy require confirmation. No live listing retrieval, photo assessment, scenario generation, ranking, refinance, shared-sheet write or scheduling yet. All inputs are supplied by the caller. Never commit real API keys or private listing payloads.

CI runs unittest on pushes and PRs. Do not merge until results are verified.
