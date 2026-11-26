"""Explicit, provisional screening profile for listings lacking actual costs."""
from filter_deals import number, market_for

def screening_inputs(p, config):
    profile = config.get("preliminary_screen")
    if not profile or not market_for(p.get("city"),config):
        return None
    ask = p.get("asking_price")
    if not number(ask) or ask < profile["minimum_price_for_model"]:
        return None
    hoa = p.get("hoa")
    if hoa is not None and not isinstance(hoa,dict):
        return None
    hoa_fee = hoa.get("fee",0) if hoa else 0
    if not number(hoa_fee):
        return None
    # Ask-based tax and closing proxy are held constant across discount cases.
    # No assumption of an assessed-value reduction merely from negotiating price.
    costs = {
        "rehab":profile["rehab"],
        "cash_closing_costs":round(ask*profile["closing_fraction"],2),
        "holding_costs":profile["holding_costs"],
        "other_upfront":profile["other_upfront"],
        "monthly_taxes":round(ask*profile["annual_tax_fraction"]/12,2),
        "monthly_insurance":profile["monthly_insurance"],
        "monthly_other_costs":hoa_fee+profile["other_monthly_costs"],
    }
    financing = [{
        "lender":"illustrative DSCR - not a quote",
        "ltv":profile["ltv"],
        "minimum_loan":profile["minimum_loan"],
        "annual_interest_rate":profile["annual_interest_rate"],
        "loan_term_years":profile["loan_term_years"],
        "closing_costs":round(ask*profile["closing_fraction"],2),
    }]
    return {**p,"cost_estimates":costs,"financing_options":financing,
            "screening_assumptions":profile["basis"]}
