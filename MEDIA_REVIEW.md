# Agent media handoff

Input: listing address, listing URL, current description, media manifest (id, kind, source_url, observed date) and actual images or video frames. Use authorized Zillow connector, broker gallery or owner Drive files. Do not claim original gallery access from a photo count or thumbnail. A scheduled Python runner does not inherit ChatGPT connector access.

Inspect images directly. For each image ID return an observation with basis=direct_visual, visible condition, room/trade, confidence and uncertainty. Do not infer mold/fire/structural defects from discoloration alone. Missing rooms and systems remain unknown.

For rehab: prefer minimum rent-ready repairs; distinguish safety/code/must-do, cosmetics and optional upgrades. Supply itemized name, quantity, unit, evidence_refs and rate_id or sourced unit_price. Whole-house LVP only when scope and condition justify it. Use patch paint for localized damage rather than automatically repainting. Compare base and downside; never convert historical project totals into unit rates without quantities.

For layouts: examine every available actual floor plan. Look for bonus rooms, dens, legal room dimensions, door/window/egress, stairs, preserved common space and accessible plumbing. Flag 4+ bedrooms with fewer than two baths, not a rejection. Three beds/one bath is acceptable. Provide specific location, media reference, measured or estimated dimensions, proposed added bedrooms/full baths, expected work, incremental costs and operator/permit checks. Do not infer legal capacity from the listing. A bathroom alone does not generate incremental rent absent operator evidence. Use original plan with overlay coordinates (normalized 0..1), not a regenerated drawing.

The deterministic modules check the evidence contract and price scope/conversions. They cannot prove that the agent actually looked at images; log actual source, coverage, and missing evidence. No external messages or offers.
