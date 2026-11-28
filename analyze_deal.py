"""One scenario in, one internally consistent financial result out."""
from filter_deals import market_for, number
from math import expm1, log1p

def analyze(property_data, scenario, config):
    def incomplete(reason):
        return {"qualification":"incomplete", "reason":reason}
    required = ("price", "rehab", "closing_costs", "holding_costs", "other_upfront",
                "monthly_taxes", "monthly_insurance", "monthly_other_costs",
                "loan_amount", "annual_interest_rate", "loan_term_years")
    if any(not number(scenario.get(k)) for k in required):
        return incomplete("missing_or_invalid_financial_inputs")
    price = scenario["price"]
    if price <= 0:
        return incomplete("invalid_price")
    loan = scenario["loan_amount"]
    rate = scenario["annual_interest_rate"]
    years = scenario["loan_term_years"]
    if loan > price or rate >= 1 or (loan and years <= 0):
        return incomplete("invalid_financing")
    if loan:
        minimum = scenario.get("minimum_loan")
        if not number(minimum) or not scenario.get("lender"):
            return incomplete("lender_terms_missing")
        if loan < minimum:
            return {"qualification":"failed", "reason":"loan_below_lender_minimum"}
    market = market_for(property_data.get("city"), config)
    beds = property_data.get("legal_paying_beds")
    listed = property_data.get("bedrooms")
    bed_basis = "verified_legal_paying_beds"
    if beds is None and property_data.get("estimated_paying_beds") is not None:
        beds = property_data["estimated_paying_beds"]
        bed_basis = "estimated_capacity_unverified"
    owner_input = property_data.get("owner_underwriting_inputs") if scenario.get("operator_model") is None else None
    occupancy = property_data.get("occupancy_inputs") if scenario.get("operator_model") is None else None
    default_caretaker = bool(config.get("default_live_in_caretaker", False))
    if owner_input and owner_input.get("paying") is not None and not occupancy:
        requested = owner_input["paying"]
        if type(requested) is not int or type(listed) is not int or not 1 <= requested <= listed or (type(property_data.get("legal_paying_beds")) is int and requested > property_data["legal_paying_beds"]):
            return incomplete("owner_paying_capacity_needs_review")
        beds = requested
        bed_basis = "owner_reported_capacity_unverified"
    if type(beds) is not int or type(listed) is not int or not 1 <= beds <= listed:
        return incomplete("legal_paying_bed_count_unverified")
    operator = scenario.get("operator_model")
    total_slots = beds
    caretaker = False
    if operator is None:
        caretaker = occupancy.get("caretaker",default_caretaker) if occupancy else default_caretaker
        if type(caretaker) is not bool:
            return incomplete("invalid_caretaker_input")
        if occupancy and occupancy.get("capacity") is not None:
            total_slots=occupancy["capacity"]
            if type(total_slots) is not int or not 1 <= total_slots <= listed or total_slots > (property_data.get("legal_paying_beds") or listed):
                return incomplete("owner_total_capacity_needs_review")
            bed_basis="owner_reported_capacity_unverified"
        elif not occupancy and owner_input and owner_input.get("paying") is not None and default_caretaker:
            # Existing saved paying counts were already net of a caretaker.
            total_slots=beds+int(caretaker)
            if total_slots>listed or total_slots>(property_data.get("legal_paying_beds") or listed):
                return incomplete("owner_total_capacity_needs_review")
        beds=max(0,total_slots-int(caretaker))
    residents = beds
    if operator is not None:
        if operator != "sober_living_explicit" or property_data.get("city","").strip().casefold() != "detroit" or property_data.get("zip") not in config.get("sober_living_review_zips",[]):
            return incomplete("operator_model_outside_verified_scope")
        residents = scenario.get("paying_residents")
        capacity = property_data.get("legal_paying_residents")
        if type(residents) is not int or type(capacity) is not int or not 1 <= residents <= capacity or not property_data.get("legal_capacity_source"):
            return incomplete("sober_living_capacity_unverified")
        if not number(scenario.get("resident_rate")) or not number(scenario.get("operator_share")) or not 0 < scenario["operator_share"] <= 1 or not scenario.get("operator_terms_source"):
            return incomplete("operator_terms_unverified")
    fixed = scenario.get("fixed_owner_rent")
    source = scenario.get("rent_source")
    if owner_input:
        fixed = owner_input.get("amount") if owner_input["mode"] != "auto" else None
        source = owner_input.get("source") or "Owner working assumption"
    if fixed is not None:
        if not number(fixed) or not source:
            return incomplete("fixed_rent_requires_source")
        owner_rent = fixed
        gross = None
        rent_basis = "fixed_owner_rent"
    elif operator == "sober_living_explicit":
        gross = residents * scenario["resident_rate"]
        owner_rent = gross * scenario["operator_share"]
        rent_basis = "sourced_sober_living_terms"
    else:
        if market is None:
            return incomplete("market_rate_unverified")
        gross = beds * market["resident_rate"]
        owner_rent = gross * config["owner_share"]
        rent_basis = market["rate_status"]
    reserve = owner_rent * config["reserve_rate"]
    monthly_expenses = sum(scenario[k] for k in
                           ("monthly_taxes", "monthly_insurance", "monthly_other_costs"))
    noi = owner_rent - monthly_expenses
    pre_debt_cash = noi - reserve
    n = years * 12
    r = rate / 12
    debt = (loan * r / (-expm1(-n*log1p(r))) if r else loan/n) if loan else 0
    total = sum(scenario[k] for k in
                ("price", "rehab", "closing_costs", "holding_costs", "other_upfront"))
    cash = total - loan
    if cash <= 0:
        return incomplete("invalid_cash_invested")
    cf = pre_debt_cash - debt
    coc = cf * 12 / cash
    # Maintenance is recurring operating expense; CapEx reserve is below NOI.
    maintenance = owner_rent * config["expense_model"]["master_lease_reserve_breakdown"]["maintenance"]
    stabilized_noi = noi - maintenance
    noi_yield = noi * 12 / total
    stabilized_noi_yield = stabilized_noi * 12 / total
    yield_ = pre_debt_cash * 12 / total
    passes = cf >= config["min_monthly_cash_flow"] and coc >= config["min_cash_on_cash"]
    investor_ok = scenario.get("investor_required") is not True or stabilized_noi_yield >= config["investor_pre_debt_yield"]
    passes = passes and investor_ok
    near_target = (investor_ok and coc >= config["min_cash_on_cash"] and
                   cf >= config["min_monthly_cash_flow"] - config["near_target_cash_flow_tolerance"])
    asking = property_data.get("asking_price")
    if not number(asking) or asking <= 0:
        return incomplete("asking_price_unverified")
    discount = asking - price
    negotiated = discount > 0
    if negotiated:
        within_budget = discount <= config["near_hit_max_discount"]
        evidence = bool(scenario.get("negotiation_evidence"))
        qualification = ("near_hit" if evidence else "negotiation_review") if passes and within_budget else "conditional" if passes else "failed"
    else:
        qualification = "qualified" if passes else "near_target" if near_target else "failed"
    return {
        "qualification":qualification, "financial_thresholds_met":passes,
        "buy_ready":False, "price_status":"proposed_not_accepted" if negotiated else "asking_or_above",
        "price":price, "discount_required":round(max(0,discount),2),
        "discount_fraction_of_ask":round(max(0,discount)/asking,6),
        "seller_flexibility_evidence":bool(scenario.get("negotiation_evidence")),
        "rehab":scenario["rehab"], "paying_beds":beds, "bed_basis":bed_basis,
        "resident_slots":total_slots if operator is None else None,"live_in_caretaker":caretaker if operator is None else None,
        "paying_residents":residents,"operator_model":operator or "independent_living_default",
        "funding":scenario.get("lender") if loan else "all_cash", "loan_amount":loan,
        "funding_key":scenario.get("funding_key") or (f"{scenario.get('lender')}|{loan/price:.8f}|{rate}|{years}|{scenario.get('minimum_loan')}|{scenario['closing_costs']}" if loan else "all_cash"),
        "minimum_loan":scenario.get("minimum_loan") if loan else None,
        "annual_interest_rate":rate, "loan_term_years":years,
        "closing_costs":scenario["closing_costs"], "holding_costs":scenario["holding_costs"],
        "other_upfront":scenario["other_upfront"],
        "operator_gross":gross, "owner_rent":round(owner_rent, 2), "rent_basis":rent_basis,
        **({"owner_input_mode":owner_input["mode"],"owner_input_source":source,"owner_input_updated_at":owner_input["updated_at"]} if owner_input else {}),
        "monthly_reserve":round(reserve, 2), "monthly_other_expenses":round(monthly_expenses, 2),
        "monthly_taxes":scenario["monthly_taxes"],"monthly_insurance":scenario["monthly_insurance"],
        "monthly_other_costs":scenario["monthly_other_costs"],"reserve_rate":config["reserve_rate"],
        "resident_rate":scenario.get("resident_rate") if operator else market["resident_rate"] if market else None,
        "owner_share":scenario.get("operator_share") if operator else config["owner_share"],
        "monthly_debt":round(debt, 2), "monthly_noi_before_reserve":round(noi, 2),
        "net_monthly_cash_flow":round(cf, 2), "total_project_cost":round(total, 2),
        "cash_invested":round(cash, 2), "cash_on_cash":round(coc, 6),
        "pre_debt_noi_yield":round(noi_yield, 6), "legacy_noi_before_maintenance":True,
        "monthly_maintenance_allowance":round(maintenance,2), "monthly_capex_reserve":round(reserve-maintenance,2),
        "monthly_stabilized_noi":round(stabilized_noi,2), "stabilized_noi_yield":round(stabilized_noi_yield,6),
        "investor_required":scenario.get("investor_required") is True, "investor_threshold_met":investor_ok, "pre_debt_yield_after_reserve":round(yield_, 6),
        "cash_flow_gap":round(max(0, config["min_monthly_cash_flow"] - cf), 2),
        "coc_gap":round(max(0, config["min_cash_on_cash"] - coc), 6),
        "assumptions":f"Preliminary; {rent_basis}; {bed_basis}; {residents} paying; {'live-in caretaker' if caretaker else 'no assumed live-in caretaker'}; reserve {config['reserve_rate']:.0%} of owner rent; price {'proposed, not accepted' if negotiated else 'asking or above'}.",
    }
