"""Generate transparent cash and supplied lender scenarios; no guessed expenses."""
from filter_deals import number
from seller_motivation import assess_motivation, rank_key
from execution_risk import assess, stress, promotion_blockers, preference_key, rehab_tier, execution_adjusted

def generate(property_data, config):
    costs = property_data.get("cost_estimates")
    if not isinstance(costs, dict):
        return []
    ask = property_data["asking_price"]
    prices = [(ask, None)]
    # A bounded grid finds the smallest tested discount, not merely $5k or $10k.
    maximum, step = config["near_hit_max_discount"], config["negotiation_step"]
    if type(step) is not int or step <= 0 or type(maximum) is not int or maximum < 0:
        raise ValueError("Invalid negotiation search configuration")
    for discount in sorted(set(range(step, maximum+1, step)) | {maximum}):
        if 0 < discount < ask:
            prices.append((ask - discount, property_data.get("negotiation_evidence")))
    results = []
    for price, evidence in prices:
        common = {**costs, "price":price, "negotiation_evidence":evidence}
        cash = {**common, "closing_costs":costs.get("cash_closing_costs"),
                "loan_amount":0, "annual_interest_rate":0, "loan_term_years":0}
        results.append(cash)
        for index, funding in enumerate(property_data.get("financing_options", [])):
            ltv = funding.get("ltv")
            if not number(ltv) or not 0 < ltv <= 1:
                continue
            results.append({**common, "closing_costs":funding.get("closing_costs"),
                            "loan_amount":round(price * ltv, 2),
                            "annual_interest_rate":funding.get("annual_interest_rate"),
                            "loan_term_years":funding.get("loan_term_years"),
                            "lender":funding.get("lender"),
                            "funding_key":f"option:{index}",
                            "minimum_loan":funding.get("minimum_loan")})
    return results

def shortlist(rows, config):
    """One result per property. Preliminary, not a purchase or publication decision."""
    def preference(s):
        return ({"qualified":3, "near_hit":2, "negotiation_review":1, "near_target":0}[s["qualification"]],
                -s["discount_required"],
                s["net_monthly_cash_flow"], s["cash_on_cash"], -s["cash_invested"])
    picks = []
    for row in rows:
        if row["status"] != "candidate" or promotion_blockers(row,config):
            continue
        scenarios = row["scenarios"]
        # Retain mathematically viable bounded offers, even without seller evidence.
        eligible = [s for s in scenarios if s["qualification"] in {"qualified", "near_hit", "negotiation_review", "near_target"}]
        if not eligible:
            continue
        best = max(eligible, key=preference)
        ask_cases = [s for s in scenarios if s.get("price") == row["property"]["asking_price"] and "net_monthly_cash_flow" in s]
        baseline = next((s for s in ask_cases if s["funding_key"] == best["funding_key"]), None)
        passing = [s for s in eligible if s["financial_thresholds_met"] and s["funding_key"] == best["funding_key"]]
        target = min(passing, key=lambda s: s["discount_required"]) if passing else None
        preferred_cases = [s for s in passing if s["cash_on_cash"] >= config["preferred_cash_on_cash"]]
        preferred = min(preferred_cases, key=lambda s: s["discount_required"]) if preferred_cases else None
        risk=row.get("execution_risk") or assess(row["property"],config)
        picks.append({"seller_motivation":assess_motivation(row["property"],config),"execution_adjusted":execution_adjusted(best,risk,config),"execution_risk":risk,"rehab_tier":rehab_tier(risk,best,config),"sensitivity":stress(best,config,risk),"address":row["property"]["address"],
                      "city":row["property"]["city"], "zip":row["property"]["zip"],
                      "source_url":row["property"]["source_url"],
                      "listing_url":row["property"].get("listing_url"),
                      "availability_requires_verification":bool(row["property"].get("availability_requires_verification")),
                      "publication_allowed":False,
                      "asking_price":row["property"]["asking_price"],
                      "owner_status":row["property"].get("owner_status","New"),
                      "scenario":best, "asking_price_scenario":baseline,
                      "highest_tested_qualifying_price":target["price"] if target else None,
                      "preferred_return_scenario":preferred,
                      "next_action":"verify seller flexibility and assumptions" if best["discount_required"] else "verify underwriting assumptions"})
    return sorted(picks, key=lambda p: rank_key(preference_key(p["scenario"],p["execution_risk"],config),p["seller_motivation"]), reverse=True)[:config["shortlist_limit"]]
