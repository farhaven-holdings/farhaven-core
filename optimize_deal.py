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
            if conversion["status"] == "conditional_layout_review":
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
        best = max(passing,key=lambda x: (x["case"]=="downside",
                                          -x["after"]["discount_required"],
                                          x["after"]["net_monthly_cash_flow"],
                                          x["after"]["cash_on_cash"]))
        p = row["property"]
        picks.append({"address":p["address"],"city":p["city"],"zip":p["zip"],
                      "asking_price":p["asking_price"],"listing_url":p.get("listing_url"),
                      "improvement":best,"publication_allowed":False})
    return sorted(picks,key=lambda x:(x["improvement"]["after"]["net_monthly_cash_flow"],
                                      x["improvement"]["after"]["cash_on_cash"]),reverse=True)
