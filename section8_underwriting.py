"""Downside-first Section 8 rental underwriting. Deterministic, no I/O or publishing.

Evidence is supplied by the scout. Unknown inputs stay unknown; operator gross rent
is never used as voucher rent. All cash and cash-funded BRRRR are compared; an
explicit bridge quote additionally enables bridge-funded BRRRR.
"""
import math
from datetime import date, datetime, time, timezone
from publication import current_status
from filter_deals import property_key
from section8_enrichment import fresh_search

VERSION = "section8-v1.0"
KINDS = {"Single Family", "Multi-Family", "Townhouse"}
COSTS = ("rent", "rehab", "annual_taxes", "annual_insurance", "monthly_other",
         "closing_cost", "monthly_hold")
SOURCES = ("rent_source", "rehab_source", "tax_source", "insurance_source", "cost_source")

def numeric(v):
    return type(v) in (int, float) and math.isfinite(v) and v >= 0

def present(v):
    return isinstance(v, str) and bool(v.strip())

def payment_factor(rate, years):
    r = rate / 12
    return r / -math.expm1(-years * 12 * math.log1p(r)) if r else 1 / (years * 12)

def missing_inputs(e):
    return [k for k in COSTS if not numeric(e.get(k))] + [k for k in SOURCES if not present(e.get(k))]

def qualified(cf, retained, policy, stress, refi):
    floor = policy["stress_cf"] if stress else policy["base_cf"]
    yield_floor = policy["stress_coc"] if stress else policy["base_coc"]
    cap = policy["stress_retained"] if stress else policy["base_retained"]
    return (cf >= floor - 1e-7 and (retained <= 0 or cf * 12 >= yield_floor * retained - 1e-7)
            and (not refi or retained <= cap + 1e-7))

def costs(e, policy, stress, refi, lender=None):
    rent = e["rent"] * (1-policy["rent_haircut"] if stress else 1)
    rehab = e["rehab"] + (max(policy["rehab_overrun_min"], e["rehab"]*policy["rehab_overrun_fraction"]) if stress else 0)
    tax = e["annual_taxes"]/12 * (1+policy["tax_stress"] if stress else 1)
    ins = e["annual_insurance"]/12 * (1+policy["insurance_stress"] if stress else 1)
    fee_factor = 1+policy["fee_stress"] if stress else 1
    closing = e["closing_cost"] * fee_factor
    months = policy["stress_rent_months"] if stress else policy["base_rent_months"]
    if refi:
        months = max(months, lender["seasoning_months"]) + (policy["stress_refi_months"] if stress else policy["base_refi_months"])
    hold = max(e["monthly_hold"], tax+ins+e["monthly_other"]) * months * fee_factor
    reserve = policy["stress_reserve"] if stress else policy["base_reserve"]
    noi = rent * (1-reserve) - tax - ins - e["monthly_other"]
    return dict(rent=rent, rehab=rehab, taxes=tax, insurance=ins, closing=closing,
                hold=hold, months=months, noi=noi, refi_fees=e.get("refi_fee",0)*fee_factor if refi else 0)

def lender_valid(l):
    keys = ("minimum_loan","maximum_loan","minimum_value","ltv","rate","term_years","dscr","seasoning_months")
    return (isinstance(l,dict) and all(numeric(l.get(k)) for k in keys)
            and 0 < l["minimum_loan"] <= l["maximum_loan"] and 0 < l["ltv"] <= 1
            and 0 <= l["rate"] <= .30 and 0 < l["term_years"] <= 40 and l["dscr"] > 0
            and present(l.get("source")))

def bridge_valid(b):
    keys = ("purchase_ltv","rehab_ltv","rate","points","fee","term_months","minimum_loan","maximum_loan")
    return (isinstance(b,dict) and all(numeric(b.get(k)) for k in keys)
            and 0 < b["purchase_ltv"] <= 1 and 0 <= b["rehab_ltv"] <= 1
            and b["rate"] < .9 and b["points"] < 1 and b["term_months"] > 0
            and 0 < b["minimum_loan"] <= b["maximum_loan"] and present(b.get("source")))

def loan_limit(e, c, lender, policy, stress):
    arv = e["arv"] * (1-policy["arv_haircut"] if stress else 1)
    if arv < lender["minimum_value"]:
        return 0
    ltv = min(lender["ltv"], policy["stress_ltv"] if stress else policy["base_ltv"])
    rate = lender["rate"] + (policy["rate_stress"] if stress else 0)
    factor = payment_factor(rate, lender["term_years"])
    # Conservative lender PITIA proxy; actual DSCR definition and qualification
    # still need confirmation. Never use owner NOI as lender DSCR.
    dscr_cap = (c["rent"]/lender["dscr"]-c["taxes"]-c["insurance"]-e["monthly_other"])/factor
    cf_floor = policy["stress_cf"] if stress else policy["base_cf"]
    cf_cap = (c["noi"]-cf_floor)/factor
    return max(0,min(arv*ltv, lender["maximum_loan"], dscr_cap, cf_cap))

def evaluate_case(e, price, policy, stress, lender=None, target=0, bridge=None):
    refi = lender is not None
    c = costs(e,policy,stress,refi,lender)
    loan = min(target, math.floor(loan_limit(e,c,lender,policy,stress))) if refi else 0
    if refi and lender.get("cost_basis_cap"):
        loan=min(loan, math.floor(price+c["rehab"]))
    blockers = []
    if refi and loan < lender["minimum_loan"]:
        blockers.append("below_lender_minimum")
    if refi and c["months"] > (policy["stress_cycle_months"] if stress else policy["base_cycle_months"]):
        blockers.append("capital_recovery_too_slow")
    financing_cost = draw = 0
    purchase_draw = 0
    if bridge is not None:
        # Contracted purchase/rehab advance capped by lender size. Charge interest
        # on the entire advance for the full period; reserve the entire rehab
        # before reimbursement to avoid understating peak cash.
        purchase_draw = min(price*bridge["purchase_ltv"],bridge["maximum_loan"])
        draw = min(purchase_draw+c["rehab"]*bridge["rehab_ltv"],bridge["maximum_loan"])
        if draw < bridge["minimum_loan"]:
            blockers.append("bridge_below_minimum")
        if c["months"] >= bridge["term_months"]:
            blockers.append("bridge_maturity_risk")
        rate = bridge["rate"] + (policy["bridge_rate_stress"] if stress else 0)
        financing_cost = draw*(rate*c["months"]/12+bridge["points"]*(1+policy["fee_stress"] if stress else 1))+bridge["fee"]*(1+policy["fee_stress"] if stress else 1)
    gross = price+c["rehab"]+c["closing"]+c["hold"]+financing_cost+c["refi_fees"]
    before_refi = gross-c["refi_fees"]-draw
    proceeds = loan-draw-c["refi_fees"]
    peak = max(gross-c["refi_fees"]-purchase_draw, before_refi+max(0,-proceeds))
    retained = gross-loan
    rate = lender["rate"]+(policy["rate_stress"] if stress else 0) if refi else 0
    debt = loan*payment_factor(rate,lender["term_years"]) if loan else 0
    net = c["noi"]-debt
    if peak > policy["max_peak_cash"]:
        blockers.append("portfolio_liquidity_limit")
    if not qualified(net,retained,policy,stress,refi):
        blockers.append("cash_flow_or_return_or_retention")
    return {**c,"loan":loan,"debt":debt,"all_in":gross,"peak_cash":peak,
            "cash_before_refi":before_refi,"net_refi_proceeds":proceeds,
            "retained":retained,"net_cf":net,"coc":net*12/retained if retained>0 else None,
            "bridge_draw":draw,"bridge_cost":financing_cost,
            "pass":not blockers,"blockers":blockers}

def pair(e,price,policy,lender=None,target=0,bridge=None):
    a=evaluate_case(e,price,policy,False,lender,target,bridge)
    b=evaluate_case(e,price,policy,True,lender,target,bridge)
    name="bridge_brrrr" if bridge is not None else "cash_brrrr" if lender is not None else "all_cash"
    return {"strategy":name,"price":price,"target_loan":target,
            "expected":a,"stress":b,"pass":a["pass"] and b["pass"],
            "lender_source":lender.get("source") if lender else None,
            "bridge_source":bridge.get("source") if bridge else None,
            "funding_verified":(lender is None or lender.get("eligible") is True) and (bridge is None or bridge.get("eligible") is True)}

def safe_offer(e,ask,policy,lender,target,bridge):
    # At fixed permanent debt, price-dependent costs are monotone above
    # the minimum price needed to meet BOTH bridge draw minimums.
    lo,hi=1,int(policy["offer_search_limit"])
    if lender and lender.get("cost_basis_cap"):
        # Fixed debt target is not feasible below its documented cost basis.
        lo=max(lo,math.ceil(target-e["rehab"]))
    if bridge is not None:
        for stress in (False,True):
            rehab=costs(e,policy,stress,True,lender)["rehab"]
            lo=max(lo,math.ceil((bridge["minimum_loan"]-rehab*bridge["rehab_ltv"])/bridge["purchase_ltv"]))
    if lo>hi or not pair(e,lo,policy,lender,target,bridge)["pass"]:
        return None
    while lo<hi:
        mid=(lo+hi+1)//2
        if pair(e,mid,policy,lender,target,bridge)["pass"]:
            lo=mid
        else:
            hi=mid-1
    return lo or None

def rank_key(case):
    # Refi-first preference; among passing refis prefer low retained capital,
    # then more conservative CF, then lower peak cash. No infinite CoC.
    s=case["stress"]
    return (case["strategy"]!="all_cash", -max(0,s["retained"]) if case["strategy"]!="all_cash" else s["coc"],
            s["net_cf"], -s["peak_cash"])

def screen(p,e,policy,as_of,scanned_at=None):
    ask=p.get("asking_price")
    result={"version":VERSION,"as_of":as_of.isoformat(),"property_key":property_key(p),
            "ask_basis":ask,"address":p.get("address"),"zip":p.get("zip"),"status":"needs_evidence",
            "winner":None,"alternatives":[],"max_safe_offer":None,"blockers":[]}
    if fresh_search(p,as_of,scanned_at or datetime.combine(as_of,time(23,59),timezone.utc)):
        result["listing_observation"]=p["search_observation"]
    if not result["property_key"] or p.get("zip") not in policy["zips"] or p.get("property_type") not in KINDS:
        return {**result,"status":"out_of_scope"}
    if str(p.get("owner_status","")).casefold() in {"pass","closed","owned"}:
        return {**result,"status":"excluded","blockers":["owner_status"]}
    if str(p.get("status","")).casefold() in {"sold","off_market","withdrawn","expired","pending","contingent","under_contract"}:
        return {**result,"status":"excluded","blockers":["not_available"]}
    if not numeric(ask) or ask<=0:
        return {**result,"blockers":["positive_verified_asking_price_required"]}
    if p.get("full_gut_required") is True:
        return {**result,"status":"excluded","blockers":["full_gut_required"]}
    if not isinstance(e,dict):
        return {**result,"blockers":["property_specific_section8_inputs_required"]}
    if missing_inputs(e):
        return {**result,"inputs":{k:v for k,v in e.items() if k not in {"raw"}},"blockers":missing_inputs(e)}
    if e["rent"]<=0 or e["annual_taxes"]<=0 or e["annual_insurance"]<=0 or e["monthly_hold"]<=0:
        return {**result,"blockers":["rent_taxes_insurance_and_carry_must_be_positive"]}
    if e.get("fatal_risk") is True or e.get("full_gut") is True:
        return {**result,"status":"excluded","blockers":["fatal_condition_or_legal_risk"]}
    evidence, status_error = current_status(p, scanned_at or datetime.combine(as_of,time(23,59),timezone.utc))
    verified_status = bool(evidence and not status_error and evidence["status"] in {"active","private_available"} and evidence.get("price")==ask and not p.get("conflict"))
    if not verified_status:
        now=scanned_at or datetime.combine(as_of,time(23,59),timezone.utc)
        preliminary=fresh_search(p,as_of,now)
        result["blockers"].append("direct_availability_not_verified" if preliminary else "fresh_direct_availability_required")
        if preliminary:result["listing_observation"]=p["search_observation"]
    for k in ("scope_verified","rent_verified","tax_verified","insurance_verified","legal_verified","title_verified"):
        if e.get(k) is not True:
            result["blockers"].append(k)
    if e.get("observed_on")!=as_of.isoformat():
        result["blockers"].append("dated_current_inputs_required")
    result["inputs"]={k:e[k] for k in (*COSTS,*SOURCES,"arv","arv_source","refi_fee","lender","bridge","observed_on","scope_verified","rent_verified","tax_verified","insurance_verified","legal_verified","title_verified","arv_verified","refinance_unavailable_source","estimate_grade","limitations","rent_comps","sold_comps","rehab_range","condition","tax_value_proxy","insurance_details") if k in e}
    cases=[pair(e,ask,policy)]
    best_by_strategy={"all_cash":cases[0]}
    max_offer=safe_offer(e,ask,policy,None,0,None)
    offer_strategy="all_cash" if max_offer else None
    offers={"all_cash":pair(e,max_offer,policy)} if max_offer else {}
    l=e.get("lender")
    if numeric(e.get("arv")) and e["arv"]>0 and numeric(e.get("refi_fee")) and present(e.get("arv_source")) and lender_valid(l):
        c=costs(e,policy,False,True,l)
        maximum=math.floor(loan_limit(e,c,l,policy,False))
        stress_max=math.floor(loan_limit(e,costs(e,policy,True,True,l),l,policy,True))
        targets={math.ceil(l["minimum_loan"]),maximum,stress_max}
        step=policy["loan_step"]
        targets.update(range(math.ceil(l["minimum_loan"]/step)*step,maximum+1,step))
        for t in sorted(x for x in targets if l["minimum_loan"]<=x<=maximum):
            for bridge in [None]+([e["bridge"]] if bridge_valid(e.get("bridge")) else []):
                case=pair(e,ask,policy,l,t,bridge)
                key=case["strategy"]
                old=best_by_strategy.get(key)
                # A failing case is still useful research; prefer a pass and then
                # the better stressed net/retained trade-off.
                if old is None or (case["pass"],rank_key(case))>(old["pass"],rank_key(old)):
                    best_by_strategy[key]=case
                ceiling=safe_offer(e,ask,policy,l,t,bridge)
                if ceiling is not None:
                    if key not in offers or ceiling>offers[key]["price"]:
                        offers[key]=pair(e,ceiling,policy,l,t,bridge)
                    if max_offer is None or ceiling>max_offer:
                        max_offer,offer_strategy=ceiling,key
        if "cash_brrrr" not in best_by_strategy:
            result["blockers"].append("no_eligible_refinance_balance")
            # Preserve the rejected minimum-balance scenario and actual capped loan for review.
            best_by_strategy["cash_brrrr"]=pair(e,ask,policy,l,math.ceil(l["minimum_loan"]))
    else:
        result["blockers"].append("refinance_needs_arv_fees_and_lender_terms")
    if e.get("condition")=="unknown":result["blockers"].append("unknown_condition_high_scope_sensitivity")
    cases=list(best_by_strategy.values())
    result["alternatives"]=cases
    result["max_safe_offer"]=max_offer
    result["max_offer_strategy"]=offer_strategy
    result["offer_cases"]=list(offers.values())
    result["max_safe_offer_by_strategy"]={k:v["price"] for k,v in offers.items()}
    result["negotiation_case"]=offers.get(offer_strategy) if max_offer is not None and max_offer<ask else None
    pass_cases=[x for x in cases if x["pass"]]
    if not pass_cases:
        result["status"]="conditional_offer" if max_offer is not None and max_offer<ask else "needs_evidence" if "refinance_needs_arv_fees_and_lender_terms" in result["blockers"] else "fails_stress"
        return result
    # A verified viable option wins over an unverified loan; otherwise keep
    # refi as the default modeled strategy, never pretend that it is approved.
    winner=max(pass_cases,key=lambda x:(x["funding_verified"],rank_key(x)))
    result["winner"]=winner
    evidence_blockers=[x for x in result["blockers"] if x != "no_eligible_refinance_balance"]
    if winner["strategy"]=="all_cash" and present(e.get("refinance_unavailable_source")):
        evidence_blockers=[x for x in evidence_blockers if x!="refinance_needs_arv_fees_and_lender_terms"]
    if winner["strategy"]!="all_cash" and e.get("arv_verified") is not True:
        evidence_blockers.append("arv_verified")
    if winner["strategy"]=="all_cash" and any(x["strategy"]!="all_cash" and x["pass"] and not x["funding_verified"] for x in cases):
        evidence_blockers.append("refinance_alternative_not_verified")
    if not winner["funding_verified"]:
        evidence_blockers.append("funding_not_verified")
    if winner["strategy"]=="all_cash" and not present(e.get("refinance_unavailable_source")) and e.get("arv_verified") is not True:
        evidence_blockers.append("arv_comparison_not_verified")
    result["blockers"]=evidence_blockers
    result["status"]="verified_model_pass" if not evidence_blockers else "modeled_pass_needs_proof"
    return result

def scan(properties, evidence, policy, as_of, scanned_at=None):
    if not isinstance(evidence,dict):
        raise ValueError("section8_evidence must be keyed by normalized property key")
    results={}
    for p in properties:
        key=property_key(p)
        if not key:
            continue
        item=screen(p,evidence.get(key),policy,as_of,scanned_at)
        item["listing_url"]=p.get("listing_url")
        item["property_facts"]={k:p.get(k) for k in ("bedrooms","bathrooms","square_feet","property_type","city","geo")}
        if key in results:
            # Never silently choose between conflicting duplicate asks.
            if results[key]["ask_basis"]!=item["ask_basis"] or results[key]["status"]=="needs_evidence" and "conflicting_duplicate_ask" in results[key]["blockers"]:
                results[key]={**item,"status":"needs_evidence","winner":None,"alternatives":[],
                              "blockers":["conflicting_duplicate_ask"],"max_safe_offer":None}
        else:
            results[key]=item
    records=list(results.values())
    winners=sorted([r for r in records if r["status"] in {"verified_model_pass","modeled_pass_needs_proof"} and not set(r["blockers"]) & {"fresh_direct_availability_required","dated_current_inputs_required","conflicting_duplicate_ask"}],key=lambda r:rank_key(r["winner"]),reverse=True)
    return {"version":VERSION,"records":records,"winners":winners,
            "counts":{s:sum(r["status"]==s for r in records) for s in sorted({r["status"] for r in records})},
            "note":"Per-property financial screen only; no purchase authority, full-market coverage or publication claim."}
