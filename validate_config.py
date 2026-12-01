"""Fail fast on corrupted business configuration; no external dependencies."""
from filter_deals import number

def require(condition, message):
    if not condition:
        raise ValueError(message)

def indexed(records, label):
    require(isinstance(records,list),f"{label} must be a list")
    result = {}
    for record in records:
        require(isinstance(record,dict) and isinstance(record.get("id"),str) and bool(record["id"].strip()),f"{label}: missing ID")
        require(record["id"] not in result,f"{label}: duplicate ID {record['id']}")
        result[record["id"]] = record
    return result

def validate_catalog(catalog):
    tasks = indexed(catalog["tasks"],"tasks")
    contractors = indexed(catalog["contractors"],"contractors")
    rates = indexed(catalog["rates"],"rates")
    for key, rate in rates.items():
        require(rate.get("task_id") in tasks,f"{key}: unknown task")
        require(rate.get("contractor_id") is None or rate["contractor_id"] in contractors,f"{key}: unknown contractor")
        require(number(rate.get("low")) and number(rate.get("high")) and rate["low"] <= rate["high"],f"{key}: invalid price range")
        require(bool(rate.get("evidence")) and bool(rate.get("status")),f"{key}: missing provenance")
        require(type(rate.get("eligible_for_estimate",True)) is bool,f"{key}: invalid eligibility")
        if rate.get("eligible_for_estimate",True):
            require(bool(rate.get("unit")) and rate["unit"]==tasks[rate["task_id"]]["unit"],f"{key}: incompatible unit")
    for key, task in tasks.items():
        rate_id = task.get("default_rate_id")
        if rate_id is not None:
            require(rate_id in rates and rates[rate_id]["task_id"]==key,f"{key}: invalid preferred rate")
    return catalog

def validate_config(c):
    for key in ("owner_share","reserve_rate","min_cash_on_cash","preferred_cash_on_cash","investor_pre_debt_yield"):
        require(number(c.get(key)),f"{key}: invalid fraction")
    require(0 < c["owner_share"] <= 1 and 0 <= c["reserve_rate"] < 1,"Invalid rent share or reserve")
    require(c["preferred_cash_on_cash"] >= c["min_cash_on_cash"] > 0,"Invalid return targets")
    for key in ("min_monthly_cash_flow","near_hit_max_discount","near_target_cash_flow_tolerance","listing_max_age_days"):
        require(number(c.get(key)),f"{key}: invalid threshold")
    for key in ("near_hit_max_discount","listing_max_age_days","shortlist_limit","negotiation_step"):
        require(type(c.get(key)) is int,f"{key}: integer required")
    require(c["shortlist_limit"]>0 and c["negotiation_step"]>0,"Invalid scan limit or price step")
    cities = set()
    for group in c["market_groups"].values():
        require(number(group.get("resident_rate")) and group["resident_rate"]>0 and bool(group.get("rate_status")),"Invalid market rate")
        for city in group["cities"]:
            key=city.strip().casefold()
            require(bool(key) and key not in cities,"Duplicate or blank market city")
            cities.add(key)
        for tier in ("strong","stretch"):
            for beds,price in group[tier].items():
                require(beds.isdigit() and int(beds)>0 and number(price) and price>0,"Invalid price hint")
    layout=c["layout"]
    for key in ("bath_review_min_bedrooms","preferred_bathrooms","space_review_sqft_per_bed"):
        require(type(layout.get(key)) is int and layout[key]>0,f"Invalid layout {key}")
    if c.get("preliminary_screen"):
        pref=c.get("execution_preference",{})
        require(pref.get("full_gut_policy")=="hard_pass","Full gut owner policy must be hard pass")
        require(all(number(pref.get(k)) for k in ("minimal_rehab_max","cosmetic_rehab_max","moderate_rehab_max")) and 0<=pref["minimal_rehab_max"]<pref["cosmetic_rehab_max"]<pref["moderate_rehab_max"],"Invalid execution preference tiers")
        require(pref.get("unknown_condition_tier")==3,"Unknown condition cannot be preferred as turnkey")
        adj=c.get("execution_adjustment",{})
        require(set(adj.get("setup_floor_months",{}))=={"light","unknown","moderate","major"} and all(number(v) and 0<=v<=12 for v in adj["setup_floor_months"].values()),"Invalid setup duration sensitivity")
        require(adj["setup_floor_months"]["unknown"]>=adj["setup_floor_months"]["light"],"Unknown condition must not imply faster setup")
        require(number(adj.get("rehab_dollars_per_month")) and adj["rehab_dollars_per_month"]>0,"Invalid rehab duration rate")
        require(number(adj.get("high_rehab_gap_fraction")) and 0<=adj["high_rehab_gap_fraction"]<=1,"Invalid rehab sensitivity fraction")
        require(set(adj.get("minimum_overrun_fraction",{}))=={"light","unknown","moderate","major"} and all(number(v) and 0<=v<=1 for v in adj["minimum_overrun_fraction"].values()),"Invalid minimum overrun fractions")
        require(bool(adj.get("basis")),"Execution adjustment must disclose assumptions")
        p=c["preliminary_screen"]
        profiles=p.get("condition_sensitivity_multipliers",{})
        require(set(profiles)=={"unknown","light","moderate","major"},"Missing condition sensitivities")
        require(all(isinstance(v,list) and len(v)==3 and all(number(x) and x>0 for x in v) and v==sorted(v) for v in profiles.values()),"Invalid condition sensitivities")
        require(profiles["major"][0]>profiles["unknown"][1],"Major rehab stress floor must exceed unknown base")
        for key in ("minimum_price_for_model","rehab","closing_fraction","holding_costs","other_upfront","other_monthly_costs","ltv","minimum_loan","annual_interest_rate","loan_term_years"):
            require(number(p.get(key)),f"Invalid preliminary {key}")
        require(0 < p["ltv"] <= 1 and p["loan_term_years"]>0 and p["annual_interest_rate"]<1 and bool(p.get("basis")),"Invalid preliminary funding or provenance")
    e=c["expense_model"]
    require(0<e["assessment_fraction"]<=1 and 0<=e["administration_fraction"]<1,"Invalid assessment assumptions")
    require(e["insurance_round_up"]>0 and e["minimum_city_insurance_samples"]>0,"Invalid insurance calibration")
    for city,rates in e["city_nonhomestead_mills"].items():
        require(bool(rates) and all(number(x) and 0<x<200 for x in rates.values()),"Invalid millage: "+city)
    require(len({x["id"] for x in e["insurance_samples"]})==len(e["insurance_samples"]),"Duplicate insurance sample")
    require(all(number(x["annual"]) and x["annual"]>0 and x.get("source") for x in e["insurance_samples"]),"Invalid insurance sample")
    require(sum(x["city"]==e["insurance_reference_city"] for x in e["insurance_samples"])>=e["minimum_city_insurance_samples"],"Insufficient fallback insurance data")
    model=e["insurance_size_model"]
    for key in ("fallback_sqft_per_bedroom","fallback_min_sqft","minimum_annual_premium","minimum_paired_samples"):
        require(number(model.get(key)) and model[key]>0,"Invalid insurance size model "+key)
    for key in ("above_grade_sqft","dwelling_coverage"):
        require(sum(x["city"]==e["insurance_reference_city"] and number(x.get(key)) and x[key]>0 for x in e["insurance_samples"])>=model["minimum_paired_samples"],"Insufficient paired insurance samples: "+key)
    require(all(not x.get("above_grade_sqft") or x.get("size_source") for x in e["insurance_samples"]),"Missing insurance size provenance")
    require(abs(sum(e["master_lease_reserve_breakdown"].values())-c["reserve_rate"])<1e-9,"Reserve components must equal configured reserve")
    s=c.get("section8")
    if s is not None:
        require(s.get("version")=="section8-v1.0" and bool(s.get("zips")) and len(s["zips"])==len(set(s["zips"])) and all(isinstance(z,str) and len(z)==5 and z.isdigit() for z in s["zips"]),"Invalid Section 8 scope")
        require(s.get("property_types")==["singleFamily","multiFamily","townhome"],"Invalid Section 8 property types")
        for key in ("base_cf","stress_cf","base_coc","stress_coc","base_retained","stress_retained","base_reserve","stress_reserve","arv_haircut","rent_haircut","rehab_overrun_min","rehab_overrun_fraction","tax_stress","insurance_stress","fee_stress","base_ltv","stress_ltv","rate_stress","bridge_rate_stress","base_rent_months","stress_rent_months","base_refi_months","stress_refi_months","base_cycle_months","stress_cycle_months","starting_cash","liquidity_reserve","max_peak_cash","loan_step","offer_search_limit","provider_cap","max_split_depth","discovery_split_at"):
            require(number(s.get(key)),"Invalid Section 8 policy "+key)
        require(0<s["stress_cf"]<=s["base_cf"] and 0<s["stress_coc"]<=s["base_coc"] and 0<s["base_retained"]<=s["stress_retained"] and 0<=s["base_reserve"]<=s["stress_reserve"]<1 and 0<s["stress_ltv"]<=s["base_ltv"]<=1 and 0<=s["arv_haircut"]<1 and 0<=s["rent_haircut"]<1,"Invalid Section 8 downside thresholds")
        require(s["starting_cash"]-s["liquidity_reserve"]==s["max_peak_cash"]>0 and all(type(s[k]) is int and s[k]>0 for k in ("loan_step","offer_search_limit","provider_cap","max_split_depth","discovery_split_at")),"Invalid Section 8 liquidity or search settings")
    return c
