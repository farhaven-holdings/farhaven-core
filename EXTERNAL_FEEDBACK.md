# External feedback regression — 2026-11-26

The exported Candidates CSV was a clean-start preliminary smoke test, not raw listing input.
Feedback identified misleading cosmetic rehab assumptions on Forest, Cruse and Stoepel,
unverified basement rooms on Toepfer, auction terms on Cornell, and sensitivity on Cooper/Lincoln.
The fixture descriptions in tests/test_external_feedback.py represent review observations, not
fresh retrieval or exact MLS quotations. Generic rules are address-independent.

- All leads remain in the core ledger, including high risk and missing media.
- Unknown, light, moderate and major planning ranges are explicit configurable sensitivities;
  they are not sourced contractor estimates. Do not present them as a rehab bid.
- Major rehab, restricted funding, or unverified basement capacity are review blockers,
  even if raw financial arithmetic passes.
- A supplied complete, priced scope can affect core cash invested before optional research.
- Base keeps all usable bedrooms; one fewer paying resident recomputes reserves.
- Unknown-condition heuristic cases cannot enter the publication plan.
- Existing canonical rows and confirmed terms are protected; reconciliation of already written
  rows still requires an atomic candidate/finance refresh plan and readback.
- Production write paths and alert delivery are unchanged and remain gated.

## Follow-up

The historical 58-row fixture is derived from the existing TEST ONLY workbook, not a new live scrape. The replay runs in CI and must never publish. Selected risks are from listing remarks (including Oak/Ziegler auctions and Owen cash-only); unreviewed descriptions stay unknown. The refresh planner protects Best-linked IDs and manually/verified underwritten rows; updates eligible same-price dated condition evidence or fresh verified price, and replaces the existing provisional financing case atomically. The independent validator blocks missing or unresolved condition/risk data. Production requires separately verified fresh listing evidence and acceptance runs.
