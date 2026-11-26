"""Generate transparent cash and supplied lender scenarios; no guessed expenses."""
from filter_deals import number

def generate(property_data, config):
    costs = property_data.get("cost_estimates")
    if not isinstance(costs, dict):
        return []
    ask = property_data["asking_price"]
    prices = [(ask, None)]
    # A sensitivity is not an accepted offer. Evidence enables near-hit classification.
    for discount in (5000, 10000):
        if discount <= config["near_hit_max_discount"] and ask > discount:
            prices.append((ask - discount, property_data.get("negotiation_evidence")))
    results = []
    for price, evidence in prices:
        common = {**costs, "price":price, "negotiation_evidence":evidence}
        cash = {**common, "closing_costs":costs.get("cash_closing_costs"),
                "loan_amount":0, "annual_interest_rate":0, "loan_term_years":0}
        results.append(cash)
        for funding in property_data.get("financing_options", []):
            ltv = funding.get("ltv")
            if not number(ltv) or not 0 < ltv <= 1:
                continue
            results.append({**common, "closing_costs":funding.get("closing_costs"),
                            "loan_amount":round(price * ltv, 2),
                            "annual_interest_rate":funding.get("annual_interest_rate"),
                            "loan_term_years":funding.get("loan_term_years"),
                            "lender":funding.get("lender"),
                            "minimum_loan":funding.get("minimum_loan")})
    return results

def shortlist(rows, config):
    """One result per property. Preliminary, not a purchase or publication decision."""
    def preference(s):
        return ({"qualified":2, "near_hit":1, "near_target":0}[s["qualification"]],
                s["cash_on_cash"] >= config["preferred_cash_on_cash"],
                s["rehab"] <= config["preferred_rehab_max"],
                s["net_monthly_cash_flow"], -s["cash_invested"])
    picks = []
    for row in rows:
        if row["status"] != "candidate":
            continue
        scenarios = row["scenarios"]
        # Actual-price hits first. Documented near-hits second. Unsubstantiated
        # discounts stay visible in scenario details but do not make the shortlist.
        eligible = [s for s in scenarios if s["qualification"] in {"qualified", "near_hit", "near_target"}]
        if not eligible:
            continue
        best = max(eligible, key=preference)
        picks.append({"address":row["property"]["address"],
                      "city":row["property"]["city"], "zip":row["property"]["zip"],
                      "source_url":row["property"]["source_url"],
                      "listing_url":row["property"].get("listing_url"),
                      "asking_price":row["property"]["asking_price"],
                      "owner_status":row["property"].get("owner_status","New"),
                      "scenario":best})
    return sorted(picks, key=lambda p: preference(p["scenario"]), reverse=True)[:config["shortlist_limit"]]
