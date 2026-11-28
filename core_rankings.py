"""Complete deterministic screening ledger; shortlist is a view, never the dataset."""
from filter_deals import property_key
from seller_motivation import assess_motivation, rank_key
from publication import arithmetic_ok
from execution_risk import assess, stress, preference_key, rehab_tier, execution_adjusted

def candidate_ledger(rows,config):
    ledger=[]
    for row in rows:
        p=row["property"]
        cases=[s for s in (row.get("scenarios") or row.get("screening_scenarios") or []) if arithmetic_ok(s,config)]
        def strength(s):
            return min(s["net_monthly_cash_flow"]/config["min_monthly_cash_flow"],s["cash_on_cash"]/config["min_cash_on_cash"])
        passing=[s for s in cases if s.get("financial_thresholds_met")]
        target=min(passing,key=lambda s:(s["discount_required"],-s["cash_on_cash"],-s["net_monthly_cash_flow"])) if passing else None
        best=target or max(cases,key=lambda s:(strength(s),-s["discount_required"],s["net_monthly_cash_flow"]),default=None)
        ask=next((s for s in cases if best and s["price"]==p.get("asking_price") and s["funding_key"]==best["funding_key"]),None)
        funding=row.get("funding_research")
        if row["status"]!="candidate":
            stage=row["status"]
        elif not cases:
            stage="needs_inputs"
        elif target:
            stage="qualifies_at_ask" if target["discount_required"]==0 else "negotiation_review"
        elif funding:
            stage="financing_research"
        elif best and best["net_monthly_cash_flow"]>=config["min_monthly_cash_flow"]-config["near_target_cash_flow_tolerance"] and best["cash_on_cash"]>=config["min_cash_on_cash"]:
            stage="near_target"
        else:
            stage="below_targets"
        risk=row.get("execution_risk") or assess(p,config)
        if row["status"]=="candidate" and risk["promotion_blockers"]:
            stage="execution_risk_review"
        ledger.append({"seller_motivation":assess_motivation(p,config),"execution_risk":risk,"rehab_tier":rehab_tier(risk,best,config) if best else None,"disposition":risk["disposition"],"sensitivity":stress(best,config,risk) if best else {},
                       "execution_adjusted":execution_adjusted(best,risk,config) if best else {},
                       "status_evidence":p.get("status_evidence",[]),
                       "key":property_key(p),"address":p.get("address"),"city":p.get("city"),"zip":p.get("zip"),
                       "listing_url":p.get("listing_url"),"asking_price":p.get("asking_price"),
                       "bedrooms":p.get("bedrooms"),"bathrooms":p.get("bathrooms"),"square_feet":p.get("square_feet"),
                       "checked_on":p.get("checked_on"),"source_url":p.get("source_url"),"owner_status":p.get("owner_status","New"),
                       "discovery_status":row["status"],"discovery_reason":row["reason"],"stage":stage,
                       "scenario_count":len(cases),"asking_price_scenario":ask,"best_scenario":best,
                       "funding_research":funding,"target_gap":None if best is None else {
                       "monthly_cf":round(max(0,config["min_monthly_cash_flow"]-best["net_monthly_cash_flow"]),2),
                       "coc":round(max(0,config["min_cash_on_cash"]-best["cash_on_cash"]),6)},
                       "publication_allowed":False})
    order={"qualifies_at_ask":0,"negotiation_review":1,"financing_research":2,"near_target":3,"execution_risk_review":5,"below_targets":4,"needs_inputs":6}
    def rank(x):
        s=x["best_scenario"]
        risk=x["execution_risk"]; downside=x["sensitivity"]
        group=0 if x["stage"] in {"qualifies_at_ask","negotiation_review"} else order.get(x["stage"],7)
        if x["disposition"]=="PASS_FULL_GUT":group=8
        return (group,tuple(-float(v) for v in rank_key(preference_key(s,risk,config),x["seller_motivation"])) if s else (),x["key"] or "")
    ledger.sort(key=rank)
    for i,x in enumerate(ledger,1): x["rank"]=i
    return ledger

def coverage_report(config,source_coverage,rows):
    expected={c.casefold():c for m in config["market_groups"].values() for c in m["cities"]}
    reported={str(x.get("city","")).casefold():x for x in source_coverage if isinstance(x,dict)}
    missing=[name for key,name in expected.items() if key not in reported]
    incomplete=[expected[key] for key in expected if key in reported and reported[key].get("status")!="provider_complete"]
    return {"configured_markets":list(expected.values()),"missing_markets":missing,"incomplete_markets":incomplete,
            "all_configured_markets_reported":not missing,"provider_coverage_complete":not missing and not incomplete,
            "normalized_rows":len(rows),"note":"Coverage reflects supplied provider reports, not independent proof of exhaustive MLS coverage."}
