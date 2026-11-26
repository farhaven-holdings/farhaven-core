"""Run offline with normalized JSON. No network, no publication."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
from filter_deals import filter_listings
from analyze_deal import analyze
from scenarios import generate, shortlist

def run(payload, config, as_of):
    rows = filter_listings(payload["properties"], config, as_of)
    for row in rows:
        p = row["property"]
        if row["status"] != "candidate":
            row["scenarios"] = []
            continue
        inputs = p.get("scenarios") or generate(p, config)
        row["scenarios"] = [analyze(p, s, config) for s in inputs]
        if not inputs:
            row["underwriting_status"] = "missing_cost_or_financing_inputs"
    return {"as_of":as_of.isoformat(), "config_version":config["version"],
            "fetched_count":len(payload["properties"]),
            "discovery_counts":dict(Counter(r["status"] for r in rows)),
            "qualification_counts":dict(Counter(s["qualification"] for r in rows for s in r["scenarios"])),
            "shortlist":shortlist(rows, config), "rows":rows}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(json.loads(args.input.read_text()), json.loads(args.config.read_text()), args.as_of)
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")

if __name__ == "__main__":
    main()
