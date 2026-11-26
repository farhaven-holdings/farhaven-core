# Farhaven Core
Build the smallest deterministic solution that meets the acceptance tests.
- Separate discovery, underwriting and AI judgment. No LLM calls in numeric logic.
- Read config.json for business assumptions. Never silently invent missing values.
- Latest owner rules override legacy skill examples: 40% revenue share, no assumed caretaker, 10% reserve, legal paying rooms only.
- Do not confuse provisional financial qualification with buy readiness or accepted price.
- Keep dependencies at zero unless needed; no frameworks, database or orchestration until a concrete requirement.
- Write regression tests for corrections; do not change expected values merely to make tests pass.
- Run python -m unittest discover -s tests -v and report actual results. No claim of live API coverage or successful publication without evidence.
- Never commit secrets, actual tenant data or API payloads. Never publish or contact anyone from the screening engine.

- The $1,000 monthly net CF target is not a discovery exclusion. Test asking price and a bounded discount corridor up to $10k; retain mathematically viable negotiation cases even before seller willingness is confirmed. Label all unaccepted offers conditional; no buy-ready claim.
- Prefer CF and CoC over rehab size; rehab alone is not a rejection. Keep review candidates even if not among top five. Report actual asking-price economics and the smallest tested qualifying discount using the same funding.
