"""One deterministic comparison for purchase and refinance paths.

This is a research recommendation, NOT the independent Best/publication decision.
No lender approval, appraisal, seller concession, legal capacity or liquidity
is inferred. A result's retained CoC never masquerades as its upfront return.
"""
from math import isfinite
from audit_trail import fingerprint
from filter_deals import number, property_key
from publication import arithmetic_ok, https
from execution_risk import execution_adjusted
from refinance import refinance

STRATEGY_HEADER = ("Strategy ID","Strategy Type","Pursuit Selection",
    "Cash Before Refi","Capital Remaining","Retained CoC","ARV","Exit Loan",
    "Net Refi Proceeds","Upfront Cash Basis","Refi Fees","Bridge Payoff",
    "Term Years","First-Year Return","Strategy Feasibility","Ask Basis","Analysis Date")
# Rows below the legacy A:W200 formula lookup are separate comparison rows
# in the SAME Financing Options tab. No RECOMMENDED marker in these rows.
START_ROW = 201
WIDTH = 23 + len(STRATEGY_HEADER)

def _id(p, inputs, config):
    return fingerprint({"property":property_key(p),"inputs":inputs,"config":config})

def _direct(p, s, config, risk, research=False, reason=""):
    if not arithmetic_ok(s,config):
        return None
    if s["price"]>p["asking_price"] or p["asking_price"]-s["price"]>config["near_hit_max_discount"]:
        return None
    adjusted=execution_adjusted(s,risk,config)
    discount=s.get("discount_required",0)
    # Unaccepted terms are research, not an actionable financing path.
    status="research" if research or discount>0 else "modeled"
    return {
        "id":s.get("calculation_id") or _id(p,s,config),
        "type":"all_cash" if not s["loan_amount"] else "purchase_financing",
        "name":("Cash purchase" if not s["loan_amount"] else ("Smaller-balance loan" if research else "Purchase financing")) + (" at proposed offer" if discount else " at ask"),
        "funding":s["funding"],"price":s["price"],"rehab":s["rehab"],
        "closing":s["closing_costs"]+s["holding_costs"]+s["other_upfront"],
        "rent":s["owner_rent"],"taxes":s["monthly_taxes"]*12,"insurance":s["monthly_insurance"]*12,
        "other":s["monthly_other_costs"],"reserve":s["reserve_rate"],
        "purchase_ltv":s["loan_amount"]/s["price"],"rate":s["annual_interest_rate"],
        "loan":s["loan_amount"],"term":s["loan_term_years"],
        "upfront":s["cash_invested"],"before_refi":None,"remaining":s["cash_invested"],
        "refi_loan":None,"refi_proceeds":None,"arv":None,"refi_fees":None,"payoff":None,
        "debt":s["monthly_debt"],"cf":s["net_monthly_cash_flow"],
        "upfront_coc":s["cash_on_cash"],"retained_coc":s["cash_on_cash"],
        "first_year_return":adjusted["first_year_coc"],"adjusted_cash":adjusted["adjusted_cash_at_risk"],
        "basis":"Purchase cash including rehab/closing/hold; additional contingency in first-year sensitivity",
        "feasibility":status,"passes":bool(s["financial_thresholds_met"]),
        "reason":reason or ("Unaccepted offer; verify seller terms" if discount else "Verify rent, rehab, funds and lender terms"),
        "evidence":p.get("listing_url") or p.get("source_url") or "",
        "discount":discount,"buy_ready":False,"publication_allowed":False,
    }

def _refi(p, case, config, risk, baseline):
    if not isinstance(case,dict):
        return None,{"type":"refinance","reason":"invalid_scenario"}
    a,e=case.get("acquisition",{}),case.get("exit_terms",{})
    if not isinstance(a,dict) or not isinstance(e,dict):
        return None,{"type":"refinance","reason":"invalid_inputs"}
    r=refinance(a,e,config)
    if r.get("status")!="conditional":
        return None,{"type":"refinance","reason":r.get("reason","missing_terms"),"result":r}
    # Same deal, same operating basis unless a separately analyzed rental
    # scenario supplies matching evidence. Never let an exit override owner rent.
    if not baseline or any(abs(x-y)>.03 for x,y in (
            (e["monthly_owner_rent"],baseline["rent"]),
            (e["monthly_taxes"]*12,baseline["taxes"]),
            (e["monthly_insurance"]*12,baseline["insurance"]),
            (e["monthly_other_costs"],baseline["other"]))) or a["price"]>p["asking_price"] or p["asking_price"]-a["price"]>config["near_hit_max_discount"]:
        return None,{"type":"refinance","reason":"refi_not_on_comparable_property_and_operating_basis"}
    # For reimbursement financing assume NO rehab draw is received until
    # after spending it. This is a conservative capital ceiling, not a
    # verified draw schedule. Include cash required at exit if payoff exceeds proceeds.
    peak=r["total_acquisition_cost"]-a["bridge_purchase_draw"]+r["additional_cash_to_close_refinance"]
    if peak<=0 or r["cash_before_refinance"]<0:
        return None,{"type":"refinance","reason":"invalid_upfront_capital"}
    delay=case.get("months_to_refinance")
    if not number(delay) or not 0<delay<=12:
        delay=None
    # Never award instant infinite CoC for a hypothetical full recovery.
    # If timing is absent, no first-year distributions are assumed for ranking.
    policy=config["execution_adjustment"]
    condition=risk.get("condition","unknown")
    if condition not in policy["setup_floor_months"]:condition="unknown"
    rehab=a["rehab"]
    setup=min(12,max(policy["setup_floor_months"][condition],rehab/policy["rehab_dollars_per_month"]))
    effective_delay=max(setup,delay) if delay is not None else 12
    extra=max(rehab*policy["minimum_overrun_fraction"][condition],
              max(0,risk.get("rehab_high",rehab)-rehab)*policy["high_rehab_gap_fraction"])
    # Explicit acquisition costs already include bridge interest/hold; don't
    # double-count modeled carry or use an unknown delay as a verified schedule.
    adjusted=peak+extra
    cf=r["net_monthly_cash_flow"]
    remaining=r["cash_left_in_deal"]
    upfront_coc=cf*12/peak
    # Only a documented timing/capital plan earns credit for recycling capital
    # in the first-year comparison. These links are supplied evidence, not
    # independent proof of approval. The publication gate remains separate.
    evidence=case.get("execution_evidence")
    required=("value_source","lender_quote","capital_plan","rehab_scope","timeline_source","rent_source")
    supported=(delay is not None and isinstance(evidence,dict) and
               all(https(evidence.get(k)) for k in required) and
               (a["price"]==p["asking_price"]))
    risk_capital=(adjusted*effective_delay+max(0,remaining+extra)*(12-effective_delay))/12 if supported else adjusted
    risk_capital=max(risk_capital,adjusted*effective_delay/12)
    return {
        "id":_id(p,case,config),"type":"brrrr" if a["bridge_purchase_draw"] or a["bridge_rehab_draw"] else "cash_to_refi",
        "name":str(case.get("name") or ("Bridge to refinance" if a["bridge_purchase_draw"] or a["bridge_rehab_draw"] else "Cash to refinance")),
        "funding":str(e["lender"]),"price":a["price"],"rehab":rehab,
        "closing":sum(a[k] for k in ("closing_costs","holding_costs","other_upfront","bridge_interest_paid")),
        "rent":e["monthly_owner_rent"],"taxes":e["monthly_taxes"]*12,"insurance":e["monthly_insurance"]*12,
        "other":e["monthly_other_costs"],"reserve":config["reserve_rate"],
        "purchase_ltv":a["bridge_purchase_draw"]/a["price"],"rate":e["annual_interest_rate"],
        "loan":a["bridge_purchase_draw"]+a["bridge_rehab_draw"],"term":e["loan_term_years"],
        "upfront":round(peak,2),"before_refi":r["cash_before_refinance"],
        "remaining":remaining,"retained_coc":r["cash_on_cash"],"upfront_coc":round(upfront_coc,6),
        "arv":r["arv"],"refi_loan":r["refinance_loan"],"refi_proceeds":r["net_refinance_proceeds"],
        "refi_fees":e["refinance_closing_costs"],"payoff":r["bridge_payoff"],
        "debt":r["monthly_debt"],"cf":cf,
        "first_year_return":round(cf*(12-effective_delay)/risk_capital,6),"adjusted_cash":round(adjusted,2),
        "basis":"Conservative peak: all rehab paid before reimbursement; exit shortfall included; no income assumed before refi"+("; documented timing: time-weighted first-year capital" if supported else "; first-year return on peak plus contingency"),
        "feasibility":"modeled" if supported else "research","passes":bool(r["financial_thresholds_met"]),
        "reason":("Documented modeled exit; confirm evidence and closing feasibility" if supported else "Conditional exit; verify ARV, DSCR, lender, cash/draw timing and rehab") + ("; refinance timing missing" if delay is None else ""),
        "evidence":" | ".join([str(e[k]) for k in ("arv_source","terms_source","rent_source")]+([str(evidence[k]) for k in required] if supported else [])),
        "discount":max(0,p["asking_price"]-a["price"]),"buy_ready":False,"publication_allowed":False,
        "refinance_result":r,
    },None

def compare(p, row, config, as_of=None):
    risk=row.get("execution_risk",{})
    if row.get("status")!="candidate":
        return {"strategies":[],"pursuit_id":None,"gaps":[{"reason":"not_candidate"}],"publication_allowed":False}
    raw=row.get("scenarios") or row.get("screening_scenarios") or []
    valid=[x for s in raw if (x:=_direct(p,s,config,risk))]
    # Retain as-ask cases and best realistic bounded offer per distinct
    # funding/rental basis. Raw underwriting retains the entire discount grid.
    groups={}
    for x in valid:
        k=(x["type"],x["funding"],x["rent"],x["rehab"],x["purchase_ltv"],x["rate"],x["term"],x["closing"],x["taxes"],x["insurance"],x["other"])
        groups.setdefault(k,[]).append(x)
    cases=[]
    for group in groups.values():
        ask=[x for x in group if not x["discount"]]
        if ask:cases.append(max(ask,key=_score))
        offers=[x for x in group if x["discount"] and x["passes"]]
        if offers and not any(x["passes"] for x in ask):
            cases.append(min(offers,key=lambda x:(x["discount"],-x["first_year_return"],x["id"])))
    research=row.get("funding_research")
    if research:
        alt=research["conditional_alternative"]
        x=_direct(p,alt["illustrative_scenario"],config,risk,True,
                  "Modeled loan below current lender minimum; actual smaller-balance lender required")
        if x:cases.append(x)
    gaps=[]
    baseline=next((x for x in cases if not x["discount"] and x["type"]=="all_cash"),None) or next((x for x in cases if not x["discount"]),None)
    for ref in p.get("refinance_scenarios",[]):
        x,error=_refi(p,ref,config,risk,baseline)
        if x:cases.append(x)
        if error:gaps.append(error)
    if not p.get("refinance_scenarios"):
        gaps.append({"type":"refinance","reason":"need_supported_arv_acquisition_and_exit_terms"})
    # No invented creative terms. Supplied amortizing seller terms can be
    # modeled as explicit purchase financing; multi-note/subject-to/JV terms
    # require a supported calculator rather than a disguised single loan.
    gaps.append({"type":"creative_financing","reason":"evaluate_supplied_terms_only; multi-note_and_JV_terms_require_supported_model"})
    cases=list({x["id"]:x for x in cases}.values())
    for x in cases:
        x["ask_basis"]=p["asking_price"]
        x["analysis_date"]=as_of.isoformat() if as_of is not None else str(p.get("checked_on") or "")
    # First choose a structurally modeled strategy meeting BOTH hurdles.
    # Research leads cannot replace it solely on post-refi CoC. If none passes,
    # pursue the strongest conditional lead. If none meets both, show baseline.
    good=[x for x in cases if x["passes"] and x["feasibility"]=="modeled"]
    potential=[x for x in cases if x["passes"]]
    best=max(good or potential or [x for x in cases if x["feasibility"]=="modeled"] or cases,key=_score,default=None)
    if risk.get("disposition")=="PASS_FULL_GUT" or "full_gut_owner_hard_pass" in risk.get("promotion_blockers",[]):
        best=None
    cases.sort(key=lambda x:(x["id"]!=(best["id"] if best else None),not x["passes"],-x["first_year_return"],x["id"]))
    return {"strategies":cases,"pursuit_id":best["id"] if best else None,"gaps":gaps,
            "selection_basis":"Meet both hurdles; structurally modeled before speculative terms; maximize first-year return on capital at risk (time-weighted for documented refi timing), then lower peak cash and net CF. Retained CoC is separate.",
            "publication_allowed":False}

def _score(x):
    return (x["first_year_return"],-x["adjusted_cash"],x["cf"],-x["discount"],x["id"])

def finance_row(pid,address,x,selected):
    """Extended, typed snapshot row. O/R always mean upfront cash / upfront CoC."""
    return [pid,address,x["name"],x["price"],x["rehab"],x["closing"],x["rent"],
            x["taxes"],x["insurance"],x["other"],x["reserve"],x["purchase_ltv"],x["rate"],
            x["loan"],x["upfront"],x["debt"],x["cf"],x["upfront_coc"],
            x["funding"],"CORE STRATEGY - PRELIMINARY","ALTERNATIVE",x["reason"],x["evidence"],
            x["id"],x["type"],"PURSUE" if selected else "COMPARE",x["before_refi"],x["remaining"],
            x["retained_coc"],x["arv"],x["refi_loan"],x["refi_proceeds"],x["basis"],
            x["refi_fees"],x["payoff"],x["term"],x["first_year_return"],x["feasibility"],x["ask_basis"],x["analysis_date"]]
