"""Retain promising cash-flow deals blocked by a lender minimum, without inventing financing."""
from analyze_deal import analyze
from math import expm1,log1p

def funding_research(property_data, inputs, row, config):
    """Show a conditional financing target, never an approved or publishable loan."""
    ask=property_data.get("asking_price")
    results=row.get("scenarios") or row.get("screening_scenarios") or []
    if any(r.get("financial_thresholds_met") for r in results):
        return None
    pairs=list(zip(inputs,results))
    cash=next((r for s,r in pairs if s.get("price")==ask and s.get("loan_amount")==0
               and "cash_invested" in r),None)
    if not cash or cash["net_monthly_cash_flow"]<config["min_monthly_cash_flow"]:
        return None
    alternatives=[]
    for s,r in pairs:
        if s.get("price")!=ask or r.get("reason")!="loan_below_lender_minimum":
            continue
        # Relax the minimum ONLY for a sensitivity. No lender offer is asserted.
        trial=analyze(property_data,{**s,"minimum_loan":0,"lender":"UNVERIFIED smaller-balance financing sensitivity"},config)
        if not trial.get("financial_thresholds_met"):
            continue
        loan=s["loan_amount"]
        maximum_rehab=trial["rehab"]+(trial["net_monthly_cash_flow"]*12/config["min_cash_on_cash"]-trial["cash_invested"])
        alternatives.append({"blocked_lender":s["lender"],"minimum_loan":s["minimum_loan"],
                             "loan_gap":round(s["minimum_loan"]-loan,2),"target_loan":loan,
                             "illustrative_scenario":trial,"maximum_rehab_at_target_coc":round(maximum_rehab,2)})
    if not alternatives:
        return None
    best=max(alternatives,key=lambda a:a["illustrative_scenario"]["cash_on_cash"])
    return {"address":property_data["address"],"city":property_data["city"],"listing_url":property_data.get("listing_url"),
            "asking_price":ask,"cash_scenario":cash,"conditional_alternative":best,
            "status":"RESEARCH_FINANCING","publication_allowed":False,"buy_ready":False,
            "next_action":"Verify condition and legal rooms; seek an actual smaller-balance lender, seller terms, or supported cash-to-refinance structure. Do not assume eligibility or ARV."}
