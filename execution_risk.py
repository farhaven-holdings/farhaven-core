"""Evidence-aware screening; estimates are sensitivities, never contractor bids."""
import re
from filter_deals import number

# These phrases are conservative review triggers, not a diagnosis of condition.
MAJOR = r"\b(?:gutted|gut rehab|full gut|down to (?:the )?studs|to the studs|reconstruction|fire damage[sd]?|major structural|structural damage|needs (?:a )?(?:complete|total|full|extensive|major) (?:rehab|renovation|renovations|rehabilitation)|complete rehab|major rehab|uninhabitable|unlivable|redevelopment)\b"
FULL_GUT = r"\b(?:gutted|gut rehab|full gut|down to (?:the )?studs|to the studs|complete reconstruction|full reconstruction|needs (?:a )?(?:complete|total|full) (?:rehab|renovation|renovations|rehabilitation))\b"
MODERATE = r"\b(?:fixer.upper|needs (?:work|repairs|updating|tlc|renovation|renovations)|handyman special|rehab opportunity|sweat equity|investor special)\b"
LIGHT = r"\b(?:turnkey|turn.key|move.in ready|rent.ready|fully renovated|newly renovated|beautifully renovated|recently renovated)\b"
AUCTION = r"\b(?:auction|cash.only|cash buyers only|no inspection contingenc\w*|no inspection allowed|no financing|cash or hard money preferred|quit.claims? deed|buyer.s premium|no inspection or financing contingenc\w*)\b"
BASEMENT = r"\b(?:(?P<a>\d+|one|two|three|four)\s+(?:additional\s+)?(?:basement|below.grade|lower.level)\s+bedrooms?|(?P<b>\d+|one|two|three|four)\s+(?:additional\s+)?bedrooms?\s+(?:in|on)\s+(?:the\s+)?(?:finished\s+)?(?:basement|lower level))\b"
BASEMENT_UNCOUNTED = r"\b(?:basement|below.grade|lower.level)\s+bedrooms?\b|\bbedrooms?\s+(?:in|on)\s+(?:the\s+)?(?:finished\s+)?(?:basement|lower level)\b"
WORDS = {"one":1,"two":2,"three":3,"four":4}

def assess(p, config):
    description = " ".join(str(p.get(k) or "") for k in ("description","listing_type","condition_notes"))
    description = description.casefold()
    # Explicit completed rehab is not proof of unfinished construction.
    full_gut = bool(re.search(FULL_GUT, description)) or p.get("full_gut_required") is True
    major = full_gut or bool(re.search(MAJOR, description))
    moderate = bool(re.search(MODERATE, description))
    light = bool(re.search(LIGHT, description))
    terms = p.get("listing_terms")
    cash_terms = isinstance(terms,list) and {str(x).strip().casefold() for x in terms}=={"cash"}
    auction = bool(re.search(AUCTION, description)) or cash_terms
    multi = "multi" in str(p.get("property_type") or "").casefold()
    match = re.search(BASEMENT, description)
    suspect = None
    if match:
        value = match.group("a") or match.group("b")
        suspect = WORDS.get(value, int(value) if value.isdigit() else None)
    basement = bool(match or re.search(BASEMENT_UNCOUNTED, description))
    legal = type(p.get("legal_paying_beds")) is int and bool(p.get("legal_capacity_source"))
    listed = p.get("bedrooms")
    estimated = p.get("estimated_paying_beds")
    if estimated is None:
        estimated = listed
    if basement and not legal and type(listed) is int:
        suspect = suspect or 1
        estimated = max(0, min(estimated if type(estimated) is int else listed, listed-suspect))
    condition = "major" if major else "moderate" if moderate else "light" if light else "unknown"
    profile = config["preliminary_screen"]
    anchor = profile["rehab"]
    area = p.get("square_feet")
    # Size affects the scenario; an absent area cannot imply a tiny house.
    scale = max(1.0, area / 1800) if number(area) and area > 0 else 1.0
    multiples = profile["condition_sensitivity_multipliers"][condition]
    low, base, high = [round(anchor * scale * x / 100) * 100 for x in multiples]
    blockers = []
    if full_gut:
        blockers.append("full_gut_owner_hard_pass")
    if major:
        blockers.append("major_rehab_scope_and_funding_review")
    if auction:
        blockers.append("auction_or_restricted_funding_review")
    if basement and not legal:
        blockers.append("basement_bedroom_legal_capacity_review")
    if multi and not legal:
        blockers.append("multifamily_legal_capacity_and_operator_layout_review")
    if p.get("condition_evidence_conflict"):
        blockers.append("conflicting_condition_evidence")
    return {"condition":condition,"full_gut":full_gut,"disposition":"PASS_FULL_GUT" if full_gut else "REVIEW","auction_or_restricted":auction,
            "suspect_bedrooms":suspect,"estimated_paying_beds":estimated,
            "promotion_blockers":blockers,"rehab_low":low,"rehab_base":base,"rehab_high":high,
            "source":p.get("condition_source") or p.get("listing_url") or p.get("source_url"),
            "description_available":bool(p.get("description") or p.get("condition_notes")),
            "basis":"Configured planning sensitivities; not a quote or complete scope. Unknown condition remains unknown."}

def stress(s, config, risk=None):
    """Stress a computed scenario without changing base capacity or rent."""
    if not number(s.get("cash_invested")) or not s["cash_invested"] or "net_monthly_cash_flow" not in s:
        return {}
    cf, cash = s["net_monthly_cash_flow"], s["cash_invested"]
    rehab = s["rehab"]
    threshold = config["min_cash_on_cash"]
    cap = cf*12/threshold-(cash-rehab)
    cap = cap if cf>=config["min_monthly_cash_flow"] and cap>=0 else None
    high = max(rehab, (risk or {}).get("rehab_high",rehab))
    stress_cash = cash+high-rehab
    # A fixed master lease is not reduced merely because one resident leaves.
    occupants = s.get("paying_residents")
    variable = s.get("rent_basis") != "fixed_owner_rent" and type(occupants) is int and occupants>0
    resident_loss = s["owner_rent"]/occupants if variable else 0
    # Lower rent also lowers the percentage maintenance/CapEx reserve.
    reduced = cf-resident_loss*(1-config["reserve_rate"])
    return {"max_rehab_at_targets":round(cap,2) if cap is not None else None,
            "high_rehab":high,"high_rehab_cash":round(stress_cash,2),
            "high_rehab_coc":round(cf*12/stress_cash,6),
            "one_fewer_resident_rent":round(s["owner_rent"]-resident_loss,2) if variable else None,
            "one_fewer_resident_cf":round(reduced,2) if variable else None,
            "one_fewer_resident_coc":round(reduced*12/cash,6) if variable else None,
            "combined_downside_cf":round(reduced,2),
            "combined_downside_coc":round(reduced*12/stress_cash,6),
            "downside_passes":reduced>=config["min_monthly_cash_flow"] and reduced*12/stress_cash>=threshold,
            "note":"One fewer paying resident is a sensitivity, not a caretaker assumption. Fixed owner rent stays unchanged."}

def rehab_tier(risk, scenario, config):
    """0 minimal, 1 cosmetic, 2 moderate, 3 unknown, 4 heavy, 5 prohibited."""
    if risk.get("full_gut") or risk.get("promotion_blockers"):
        return 5
    p=config["execution_preference"]
    rehab=scenario["rehab"]
    if risk.get("condition")=="unknown":
        return 4 if rehab>p["moderate_rehab_max"] else p["unknown_condition_tier"]
    if risk.get("condition")=="major" or rehab>p["moderate_rehab_max"]:
        return 4
    if risk.get("condition")=="moderate":
        return 2
    return 0 if rehab<=p["minimal_rehab_max"] else 1 if rehab<=p["cosmetic_rehab_max"] else 2

def execution_adjusted(s,risk,config):
    """First-year cash distributions / all estimated startup cash at risk.

    Stabilized CoC is unchanged. Startup carry is in the denominator once,
    not deducted a second time from distributions. High rehab is a sensitivity,
    not a bid or statistically estimated probability. No resident income before setup.
    """
    policy=config["execution_adjustment"]
    condition=risk.get("condition","unknown")
    if condition not in policy["setup_floor_months"]:condition="unknown"
    rehab=s["rehab"]
    high=max(rehab,risk.get("rehab_high",rehab))
    extra=max(rehab*policy["minimum_overrun_fraction"][condition],
              (high-rehab)*policy["high_rehab_gap_fraction"])
    delay=min(12,max(policy["setup_floor_months"][condition],rehab/policy["rehab_dollars_per_month"]))
    carry=(s["monthly_other_expenses"]+s["monthly_debt"])*delay
    allocated=min(carry,s["holding_costs"])
    extra_carry=max(0,carry-allocated)
    adjusted_cash=s["cash_invested"]+extra+extra_carry
    first_year=s["net_monthly_cash_flow"]*(12-delay)
    return {"setup_months":round(delay,3),"additional_rehab_contingency":round(extra,2),
            "pre_rent_carry":round(carry,2),"holding_already_budgeted":round(allocated,2),
            "incremental_carry":round(extra_carry,2),"adjusted_cash_at_risk":round(adjusted_cash,2),
            "first_year_distributions":round(first_year,2),"first_year_coc":round(first_year/adjusted_cash,6),
            "basis":policy["basis"]}

def preference_key(s,risk,config):
    """Financial hurdles and hard risk blocks, then execution-adjusted economics."""
    a=execution_adjusted(s,risk,config)
    return (bool(s.get("financial_thresholds_met")),not bool(risk.get("promotion_blockers")),
            a["first_year_coc"],s["net_monthly_cash_flow"],
            s.get("discount_required",0)==0,-s.get("discount_required",0),
            s["cash_on_cash"],-a["adjusted_cash_at_risk"],-s["rehab"])

def risk_sort(row, config, scenario):
    """Prefer defensible condition and downside survival; no invented probabilities."""
    risk = row.get("execution_risk") or assess(row["property"], config)
    downside = stress(scenario,config,risk)
    return (not risk["promotion_blockers"],risk["condition"]=="light",
            downside.get("downside_passes",False),
            downside.get("combined_downside_coc",-1))

def promotion_blockers(row, config):
    # Recompute rather than trust a user-editable result or a cached risk label.
    return assess(row["property"],config)["promotion_blockers"]
