"""Conditional deal improvements. Never replace the original underwriting."""
from analyze_deal import analyze
from analyze_layout import evaluate_conversion
from filter_deals import number

def optimize(p, inputs, row, config):
    findings = row.get("media_review",{}).get("findings",[])
    inspected = {f["media_id"] for f in findings}
    result = []
    estimate = row.get("rehab_estimate",{})
    # Require explicit complete rent-ready scope and direct media evidence.
    # A partial gallery or an item list alone is not a full project budget.
    scope_supported = (
        p.get("rent_ready_scope_complete") is True
        and row.get("media_review",{}).get("review_status") == "agent_reported_complete"
        and estimate.get("status") == "preliminary"
        and number(estimate.get("total_high"))
        and all(set(i.get("evidence_refs",[])) <= inspected
                for i in estimate.get("priced_items",[]))
    )
    if scope_supported:
        for base in inputs:
            if not number(base.get("rehab")):
                continue
            before = analyze(p,base,config)
            for label, amount in (("base",estimate["total_low"]),("downside",estimate["total_high"])):
                after = analyze(p,{**base,"rehab":amount},config)
                if "net_monthly_cash_flow" in after:
                    result.append({"kind":"supported_scope","case":label,"before":before,
                                   "after":after,"publication_allowed":False,
                                   "next_action":"verify complete scope and contractor pricing"})
    for proposal in p.get("layout_proposals",[]):
        # Only observed media references unlock the automated optimization path.
        refs = proposal.get("evidence_refs") or []
        if not refs or not set(refs) <= inspected:
            continue
        for base in inputs:
            conversion = evaluate_conversion(p,base,proposal,config)
            if conversion["status"] == "conditional_layout_review" and conversion["practicality"]["status"] == "conditional_practical_option":
                result.append({"kind":"layout_conversion","case":"conditional",
                               **conversion,"publication_allowed":False,
                               "next_action":"verify legal capacity, contractor cost and operator acceptance"})
    return result

def improvement_queue(rows, config):
    """Retain evidence-backed improvements, separate from as-listed shortlist."""
    picks = []
    for row in rows:
        if row["status"] != "candidate":
            continue
        passing = [x for x in row.get("improvement_scenarios",[])
                   if x["after"].get("qualification") in {"qualified","near_hit","negotiation_review"}]
        if not passing:
            continue
        bath_options = [x for x in passing if x.get("added_full_bathrooms",0)>0]
        if bath_options:
            best_fit = max(x["practicality"]["preference"] for x in bath_options)
            passing = [x for x in passing if not x.get("added_full_bathrooms",0) or x["practicality"]["preference"]==best_fit]
        best = max(passing,key=lambda x: (x["case"]=="downside",
                                          -x["after"]["discount_required"],
                                          x["after"]["net_monthly_cash_flow"],
                                          x["after"]["cash_on_cash"]))
        p = row["property"]
        picks.append({"address":p["address"],"city":p["city"],"zip":p["zip"],
                      "asking_price":p["asking_price"],"listing_url":p.get("listing_url"),
                      "improvement":best,"bathroom_alternatives":bath_options,"publication_allowed":False})
    return sorted(picks,key=lambda x:(x["improvement"]["after"]["net_monthly_cash_flow"],
                                      x["improvement"]["after"]["cash_on_cash"]),reverse=True)

def capacity_review(p, inputs, row, config):
    """Upper-bound economics for ONE additional room; NOT a conversion proposal."""
    layout = row.get("layout_review",{})
    beds = p.get("bedrooms")
    sqft = p.get("square_feet")
    spacious = type(beds) is int and beds > 0 and number(sqft) and sqft/beds >= config['layout']['space_review_sqft_per_bed']
    if not (spacious or layout.get("description_cues") or layout.get("floorplan_available")):
        return None
    options = []
    for base in inputs:
        before = analyze(p,base,config)
        if "net_monthly_cash_flow" not in before or before.get("financial_thresholds_met"):
            continue
        if base.get("fixed_owner_rent") is not None:
            continue
        # Hold all other costs unchanged only to bound the affordable incremental cost.
        # This is not a proposed zero-cost conversion or a legal capacity assertion.
        hypothetical = {**p,"bedrooms":beds+1,"legal_paying_beds":None,
                        "estimated_paying_beds":before["paying_beds"]+1}
        after = analyze(hypothetical,base,config)
        if not after.get("financial_thresholds_met"):
            continue
        budget = after["net_monthly_cash_flow"]*12/config["min_cash_on_cash"]-after["cash_invested"]
        if base.get("investor_required") is True:
            budget = min(budget,after["monthly_stabilized_noi"]*12/config["investor_pre_debt_yield"]-after["total_project_cost"])
        if budget > 0:
            options.append({"price":base["price"],"funding":after["funding"],
                            "discount_required":after["discount_required"],
                            "owner_rent_if_extra_paying_room":after["owner_rent"],
                            "net_cf_before_incremental_recurring_costs":after["net_monthly_cash_flow"],
                            "maximum_extra_cash_spend_at_target_coc":round(budget,2)})
    if not options:
        return None
    best = max(options,key=lambda x:(-x["discount_required"],x["maximum_extra_cash_spend_at_target_coc"]))
    return {"address":p["address"],"city":p["city"],"zip":p["zip"],"basis":"unverified extra-room economic upper bound",
            "space_cue":"description or floor plan" if layout.get("description_cues") or layout.get("floorplan_available") else f"{config['layout']['space_review_sqft_per_bed']} sqft per listed bedroom research heuristic",
            "scenario":best,"publication_allowed":False,
            "next_action":"inspect actual layout; verify legal bedroom, operator acceptance, scope and incremental costs"}
