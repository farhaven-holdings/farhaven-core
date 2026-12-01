"""Run offline with normalized JSON. No network, no publication."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
from filter_deals import filter_listings, property_key
from owner_inputs import apply_snapshot
from analyze_deal import analyze
from scenarios import generate, shortlist
from analyze_layout import review_layout, evaluate_conversion
from media_review import review_media
from estimate_rehab import estimate_rehab
from preliminary_screen import screening_inputs
from optimize_deal import optimize, improvement_queue, capacity_review
from enrich_listings import merge_evidence
from validate_config import validate_config, validate_catalog
from refinance import refinance
from strategy_comparison import compare as compare_strategies
from zillow_adapter import normalize_search
from watchlist_plan import sheet_preview
from reconcile_sources import reconcile
from recheck_backlog import recheck_queue
from audit_trail import calculation_record
from funding_research import funding_research
from core_rankings import candidate_ledger, coverage_report
from execution_risk import assess, stress
from listing_photos import photo_report, from_listing_html
from section8_underwriting import scan as section8_scan
from section8_enrichment import enrich as section8_enrich
from section8_validate import validate as validate_section8
from section8_discovery import coverage as section8_coverage
from publication import instant

def run(payload, config, as_of, rehab_catalog=None):
    if rehab_catalog is None:
        rehab_catalog = json.loads(Path(__file__).with_name('rehab_rates.json').read_text())
    validate_config(config)
    validate_catalog(rehab_catalog)
    properties = list(payload.get("properties",[]))
    if "zillow_search" in payload:
        properties.extend(normalize_search(payload["zillow_search"],as_of,payload.get("zillow_active_filter") is True)["properties"])
    reconciliation_errors = []
    if "listing_observations" in payload:
        if "scanned_at" not in payload:
            raise ValueError("listing_observations require an offset-aware scanned_at")
        properties,reconciliation_errors = reconcile(properties,payload["listing_observations"],payload["scanned_at"])
    enrichment = merge_evidence(properties,payload.get("evidence",[]),as_of)
    # Already retrieved, authorized listing pages are optional input, never fetched here.
    pages={}
    for page in payload.get("listing_photo_pages",[]):
        if not isinstance(page,dict) or page.get("observed_on")!=as_of.isoformat():continue
        key=property_key(page)
        if key:pages.setdefault(key,[]).append(page)
    if pages:
        for p in enrichment["properties"]:
            if p.get("photo_evidence"):continue
            for page in pages.get(property_key(p),[]):
                e=from_listing_html(p,page.get("html"),page.get("source_url"),page["observed_on"])
                if e:p["photo_evidence"]=e;break
    rows = filter_listings(apply_snapshot(enrichment["properties"], payload.get("watchlist_snapshot") or payload.get("owner_input_snapshot")), config, as_of)
    preview_rows = []
    for row in rows:
        p = row["property"]
        if row["status"] != "candidate":
            row["scenarios"] = []
            continue
        risk = assess(p,config)
        row["execution_risk"] = risk
        if "basement_bedroom_legal_capacity_review" in risk["promotion_blockers"]:
            # Listed basement rooms are not verified rentable rooms. Preserve listing facts.
            p = {**p,"legal_paying_beds":None,"estimated_paying_beds":risk["estimated_paying_beds"]}
            row["property"] = p
        # Complete supplied scope can improve the core even with auxiliary work disabled.
        if not p.get("scenarios") and not p.get("cost_estimates") and p.get("rent_ready_scope_complete") is True and p.get("rehab_scope") and "rehab_contingency_rate" in p:
            try:
                priced = estimate_rehab(p["rehab_scope"],rehab_catalog,p["rehab_contingency_rate"])
                if priced["status"]=="preliminary":
                    proxy = screening_inputs(p,config)
                    if proxy:
                        budget = round((priced["total_low"]+priced["total_high"])/2,2)
                        row["scoped_rehab_estimate"] = priced
                        p = {**p,"cost_estimates":{**proxy["cost_estimates"],"rehab":budget},
                             "financing_options":proxy["financing_options"]}
                        row["property"] = p
            except (ValueError,TypeError,KeyError) as exc:
                row["scope_error"] = str(exc)
        inputs = p.get("scenarios") or generate(p, config)
        row["scenarios"] = [analyze(p, s, config) for s in inputs]
        row["calculation_records"] = [calculation_record(p,s,r,config,rehab_catalog,as_of) for s,r in zip(inputs,row["scenarios"])]
        for r,record in zip(row["scenarios"],row["calculation_records"]):
            r["calculation_id"]=record["calculation_id"]
        if not inputs:
            row["underwriting_status"] = "missing_cost_or_financing_inputs"
            proxy = screening_inputs(p, config)
            if proxy is not None:
                row["screening_assumptions"] = proxy["screening_assumptions"]
                row["expense_estimate"] = proxy["expense_estimate"]
                inputs = generate(proxy,config)
                row["screening_scenarios"] = [analyze(proxy,s,config) for s in inputs]
                row["calculation_records"] = [calculation_record(proxy,s,r,config,rehab_catalog,as_of,proxy["expense_estimate"]) for s,r in zip(inputs,row["screening_scenarios"])]
                for r,record in zip(row["screening_scenarios"],row["calculation_records"]):
                    r["calculation_id"]=record["calculation_id"]
                preview_rows.append({**row,"scenarios":row["screening_scenarios"]})
        # Sensitivities are calculated separately from signed calculation records.
        row["sensitivity_by_calculation"] = {r["calculation_id"]:stress(r,config,risk) for r in (row.get("scenarios") or row.get("screening_scenarios") or []) if "calculation_id" in r}
        row["funding_research"] = funding_research(p, inputs, row, config)
        # Financing is core research, never skipped with optional media/layout.
        row["strategy_comparison"] = compare_strategies(p,row,config,as_of)
        row["_research_inputs"] = inputs
    # Core ledger is complete before any optional visual or design work.
    ledger = candidate_ledger(rows,config)
    coverage = coverage_report(config,payload.get("source_coverage",[]),rows)
    auxiliary_errors=[]
    for row in rows:
        inputs=row.pop("_research_inputs",None)
        if inputs is None or payload.get("run_auxiliary",True) is False:
            continue
        p=row["property"]
        try:
            row["layout_review"] = review_layout(p, config)
            row["media_review"] = review_media(p.get("media_manifest", []), p.get("media_observations", []), p.get("media_inventory_complete") is True)
            if "rehab_scope" in p:
                if "rehab_contingency_rate" not in p:
                    row["rehab_estimate"] = {"status":"incomplete","reason":"explicit_contingency_required"}
                else:
                    row["rehab_estimate"] = estimate_rehab(p["rehab_scope"],rehab_catalog,p["rehab_contingency_rate"])
            row["layout_scenarios"] = []
            for proposal in p.get("layout_proposals", []):
                index = proposal.get("baseline_scenario_index")
                if type(index) is not int or not 0 <= index < len(inputs):
                    row["layout_scenarios"].append({"status":"needs_evidence", "reason":"baseline_scenario_index_required"})
                else:
                    row["layout_scenarios"].append(evaluate_conversion(p, inputs[index], proposal, config))
            row["refinance_scenarios"] = [refinance(x.get("acquisition",{}),x.get("exit_terms",{}),config) for x in p.get("refinance_scenarios",[])]
            row["improvement_scenarios"] = optimize(p, inputs, row, config)
            row["capacity_research"] = capacity_review(p, inputs, row, config)
        except Exception as exc:
            # Research failures cannot discard or alter the as-listed underwriting.
            auxiliary_errors.append({"key":p.get("address"),"error":type(exc).__name__,"detail":str(exc)})
    result = {"as_of":as_of.isoformat(), "config_version":config["version"],
            "fetched_count":len(properties),
            "candidate_ledger":ledger,"strategy_comparisons":[{"property_key":property_key(r["property"]),"address":r["property"].get("address"),**r["strategy_comparison"]} for r in rows if "strategy_comparison" in r],"listing_photo_report":photo_report(rows,as_of),"coverage_report":coverage,"auxiliary_errors":auxiliary_errors,
            "enrichment_errors":enrichment["errors"],
            "reconciliation_errors":reconciliation_errors,
            "discovery_counts":dict(Counter(r["status"] for r in rows)),
            "discovery_reasons":dict(Counter(r["reason"] for r in rows)),
            "screening_shortlist":shortlist(preview_rows,config),
            "improvement_queue":improvement_queue(rows,config),
            "funding_research_queue":[r["funding_research"] for r in rows if r.get("funding_research")],
            "capacity_research_queue":[r["capacity_research"] for r in rows if r.get("capacity_research")],
            "screening_mode":"illustrative investigation only; no publication",
            "screening_candidate_count":len(preview_rows),
            "qualification_counts":dict(Counter(s["qualification"] for r in rows for s in r["scenarios"])),
            "shortlist":shortlist(rows, config), "rows":rows}
    if config.get("section8"):
        # Run on all reconciled properties, independently of the operator buy box.
        source_props=[r["property"] for r in rows]
        section8_evidence=payload.get("section8_evidence",{})
        if payload.get("section8_comps") and payload.get("scanned_at"):
            section8_evidence=section8_enrich(source_props,payload["section8_comps"],config,as_of,instant(payload["scanned_at"]),section8_evidence)
        result["section8"]=section8_scan(source_props,section8_evidence,config["section8"],as_of,instant(payload["scanned_at"]) if payload.get("scanned_at") else None)
        result["section8"]["validation"]=validate_section8(result["section8"],section8_evidence,config["section8"])
        result["section8"]["coverage"]=section8_coverage(config["section8"],payload.get("section8_coverage",[]))
    result["layout_research_queue"]=[]
    if payload.get("run_auxiliary",True) is not False:
        try:
            from layout_tasks import layout_tasks
            result["layout_research_queue"] = layout_tasks(rows, result["shortlist"]+result["screening_shortlist"],config)
            for task in result["layout_research_queue"]:
                for row in rows:
                    if (row["property"]["address"],row["property"]["city"],row["property"]["zip"]) == (task["address"],task["city"],task["zip"]):
                        row["layout_task"] = task
                for pick in result["shortlist"]+result["screening_shortlist"]:
                    if (pick["address"],pick["city"],pick["zip"]) == (task["address"],task["city"],task["zip"]):
                        pick["next_action"] += "; "+task["next_action"]
        except Exception as exc:
            auxiliary_errors.append({"key":"layout_research_queue","error":type(exc).__name__,"detail":str(exc)})
    if "watchlist_snapshot" in payload and "scanned_at" in payload:
        result["watchlist_preview"] = sheet_preview(result,config,payload["watchlist_snapshot"],payload["scanned_at"])
        if "listing_status" in payload["watchlist_snapshot"]:
            result["recheck_coverage"] = recheck_queue(result,payload["watchlist_snapshot"],payload["scanned_at"])
            result["watchlist_preview"]["safe_to_replace_best"] = result["recheck_coverage"]["complete"] and result["watchlist_preview"]["approved"]
    return result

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
