"""Fail-closed publication planning. Does not write to Sheets or send mail.

Independent checks of source freshness, financial arithmetic and owner decisions.
Agent provenance is an assertion, not a substitute for fetching the source.
"""
from datetime import datetime, timedelta
from math import expm1, log1p, isfinite
from urllib.parse import urlparse
from filter_deals import number, property_key
from scenarios import shortlist
from execution_risk import promotion_blockers

ARCHIVE={"sold","off_market","withdrawn","expired"}
PASS={"pass","closed","owned"}
LIVE={"live_mls","live_listing_page","live_api","seller_message"}
SOURCES={"mls","broker","zillow_live_search","zillow_off_market","seller_direct"}

def instant(value):
    t=datetime.fromisoformat(value.replace("Z","+00:00"))
    if t.tzinfo is None or t.utcoffset() is None:
        raise ValueError("timestamp must include offset")
    return t

def https(value):
    try:
        u=urlparse(value)
        return u.scheme=="https" and bool(u.hostname) and "." in u.hostname and not u.username and not u.password
    except (ValueError,TypeError,AttributeError):
        return False

def current_status(p, scanned):
    records=[]
    for e in p.get("status_evidence",[]):
        try:
            typ,method,status=e["source_type"],e["retrieval_method"],e["status"]
            checked,event=instant(e["checked_at"]),instant(e["event_at"])
            if typ not in SOURCES or method not in LIVE or not scanned-timedelta(hours=30)<=checked<=scanned or event>checked:
                continue
            if typ=="seller_direct":
                if method!="seller_message" or status not in {"private_available",*ARCHIVE}:
                    continue
            elif not https(e.get("url")) or method=="seller_message":
                continue
            if status=="private_available" and typ!="seller_direct":
                continue
            if typ=="zillow_off_market" and (method!="live_api" or status not in ARCHIVE):
                continue
            if status not in {"active","private_available","pending","under_contract","coming_soon",*ARCHIVE}:
                continue
            records.append((event,checked,e))
        except (ValueError,TypeError,KeyError,AttributeError):
            continue
    if not records:
        return None,"no_fresh_status_evidence"
    latest=max(x[0] for x in records)
    recent=[x for x in records if latest-x[0]<=timedelta(hours=24)]
    if len({x[2]["status"] for x in recent})>1:
        return None,"conflicting_recent_status"
    # Conflicting prices for the same most recent listing event require reconciliation.
    same=[x for x in recent if x[0]==latest]
    prices={x[2].get("price") for x in same if number(x[2].get("price"))}
    if len(prices)>1:
        return None,"conflicting_latest_price"
    return max(recent,key=lambda x:(x[0],x[1]))[2],None

def arithmetic_ok(s,config):
    required=("price","rehab","closing_costs","holding_costs","other_upfront",
              "loan_amount","annual_interest_rate","loan_term_years","owner_rent",
              "monthly_other_expenses")
    if any(not number(s.get(k)) for k in required):
        return False
    price,loan,rate,years=s["price"],s["loan_amount"],s["annual_interest_rate"],s["loan_term_years"]
    if price<=0 or loan>price or rate>=1 or (loan and (not years or not number(s.get("minimum_loan")) or loan<s["minimum_loan"])):
        return False
    total=sum(s[k] for k in ("price","rehab","closing_costs","holding_costs","other_upfront"))
    cash=total-loan
    if cash<=0:
        return False
    r=rate/12
    debt=(loan*r/(-expm1(-years*12*log1p(r))) if r else loan/(years*12)) if loan else 0
    if all(k in s for k in ("monthly_taxes","monthly_insurance","monthly_other_costs")):
        if any(not number(s[k]) for k in ("monthly_taxes","monthly_insurance","monthly_other_costs")) or abs(sum(s[k] for k in ("monthly_taxes","monthly_insurance","monthly_other_costs"))-s["monthly_other_expenses"])>.02:
            return False
    if s.get("rent_basis")!="fixed_owner_rent":
        if any(not number(s.get(k)) for k in ("resident_rate","owner_share","paying_residents")) or abs(s["paying_residents"]*s["resident_rate"]*s["owner_share"]-s["owner_rent"])>.02:
            return False
        if s.get("operator_model")=="independent_living_default" and s["owner_share"]!=config["owner_share"]:
            return False
    if s.get("investor_required") and not s.get("investor_threshold_met"):
        return False
    reserve=s["owner_rent"]*config["reserve_rate"]
    cf=s["owner_rent"]-s["monthly_other_expenses"]-reserve-debt
    for k,value,tolerance in (("total_project_cost",total,.02),("cash_invested",cash,.02),
                              ("monthly_debt",debt,.02),("monthly_reserve",reserve,.02),
                              ("net_monthly_cash_flow",cf,.03),("cash_on_cash",cf*12/cash,.00002)):
        got=s.get(k)
        if type(got) not in (float,int) or not isfinite(got) or abs(got-value)>tolerance:
            return False
    return True

def plan(result,config,scanned_at,owner_status_by_key=None):
    scanned=instant(scanned_at)
    # No network or publisher. Status map is a fresh read from the canonical owner sheet.
    if owner_status_by_key is None or scanned.date().isoformat()!=result["as_of"]:
        return {"approved":False,"reason":"fresh_owner_snapshot_and_matching_scan_date_required",
                "publish_best":[],"archive":[],"quarantine":[],"publish_email":[]}
    candidates,archive,quarantine=[],[],[]
    for row in result["rows"]:
        p=row["property"]; key=property_key(p)
        status=owner_status_by_key.get(key,p.get("owner_status","New"))
        if str(status).strip().casefold() in PASS:
            archive.append({"key":key,"reason":"owner_decision"})
            continue
        evidence,error=current_status(p,scanned)
        if error:
            quarantine.append({"key":key,"reason":error})
            continue
        if evidence["status"] in ARCHIVE:
            archive.append({"key":key,"reason":evidence["status"],"status_evidence":evidence})
            continue
        if evidence["status"] not in {"active","private_available"}:
            quarantine.append({"key":key,"reason":"not_currently_available"})
            continue
        if not key or p.get("enrichment_conflicts") or p.get("conflict") or row["status"]!="candidate":
            quarantine.append({"key":key,"reason":"unresolved_identity_or_listing_conflict"})
            continue
        if not https(p.get("listing_url")) or not number(evidence.get("price")) or not number(p.get("asking_price")) or abs(p["asking_price"]-evidence["price"])>1:
            quarantine.append({"key":key,"reason":"current_price_or_direct_link_not_verified"})
            continue
        blockers=promotion_blockers(row,config)
        if blockers:
            quarantine.append({"key":key,"reason":"execution_risk_review","blockers":blockers})
            continue
        if not row.get("scenarios") and row.get("execution_risk",{}).get("condition","unknown")=="unknown":
            quarantine.append({"key":key,"reason":"unknown_condition_and_heuristic_rehab"})
            continue
        cases=row.get("scenarios") or row.get("screening_scenarios") or []
        cases=[s for s in cases if arithmetic_ok(s,config) and 0<=p["asking_price"]-s["price"]<=config["near_hit_max_discount"]]
        eligible=[s for s in cases if s.get("qualification") in {"qualified","near_hit","negotiation_review","near_target"}
                  and s["net_monthly_cash_flow"]>=config["min_monthly_cash_flow"]-config["near_target_cash_flow_tolerance"]
                  and s["cash_on_cash"]>=config["min_cash_on_cash"]]
        if not eligible:
            quarantine.append({"key":key,"reason":"no_valid_target_or_near_target_scenario"})
            continue
        # Retain the actual asking-price comparison even when it fails the targets.
        eligible_ids={id(s) for s in eligible}
        safe_cases=[s if id(s) in eligible_ids else {**s,"qualification":"failed","financial_thresholds_met":False} for s in cases]
        pick=shortlist([{**row,"scenarios":safe_cases}],config)[0]
        # Conservative: no buy readiness or email authorization from this planner.
        candidates.append({**pick,"key":key,"owner_status":status,"publication_allowed":True,
                           "confidence":"PRELIMINARY — verify actual costs, rent, occupancy and funding",
                           "status_evidence":evidence,"buy_ready":False})
    candidates.sort(key=lambda x:(x["scenario"]["financial_thresholds_met"],
                                  x["execution_risk"]["condition"]=="light",x["sensitivity"].get("downside_passes",False),
                                  -x["scenario"]["discount_required"],
                                  x["scenario"]["net_monthly_cash_flow"],
                                  x["scenario"]["cash_on_cash"]),reverse=True)
    return {"approved":True,"publish_best":candidates[:config["shortlist_limit"]],
            "archive":archive,"quarantine":quarantine,"publish_email":[],
            "note":"Dry-run plan only; actual sheet write and alert deduplication require separately verified execution."}
