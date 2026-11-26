#!/usr/bin/env python3
"""Farhaven Deal Scout independent publication gate (Python stdlib only).

Inputs are structured snapshots produced by a runner AFTER fetching dated provider data.
The validator does not fetch Zillow, MLS, or Google Sheets itself. It refuses to
publish unverified status, stale pricing, impossible loan terms, inconsistent math,
or unsupported rent as a confirmed deal. Its output is the only approved publish set.

Usage: python scripts/validate_watchlist.py scan.json --out validated.json
Exit 0 = safe-to-publish snapshot, 2 = validation failed. Never publish on nonzero.
"""
import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path
from urllib.parse import urlparse

VALID_STATUS = {"active", "private_available", "coming_soon", "pending", "under_contract", "sold", "off_market", "withdrawn", "expired"}
ACTIVE = {"active", "private_available"}
INACTIVE = {"sold", "off_market", "withdrawn", "expired", "pending", "under_contract"}
SOURCE_TYPES = {"mls", "broker", "zillow_live_search", "zillow_off_market", "seller_direct"}
LIVE_METHODS = {"live_mls", "live_listing_page", "live_api", "seller_message"}
OWNER_PASS = {"pass", "closed", "owned"}
SUPPORTED_MORTGAGE_MONTHS = {180, 240, 300, 360}
MAX_STATUS_AGE_HOURS = 30
MAX_MATH_DRIFT_ABS = 15.0
MAX_COC_DRIFT_POINTS = 0.01
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.json"


def num(v, name, *, min_value=None, max_value=None, optional=False):
    if v is None and optional:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    if min_value is not None and v < min_value:
        raise ValueError(f"{name} must be >= {min_value}")
    if max_value is not None and v > max_value:
        raise ValueError(f"{name} must be <= {max_value}")
    return float(v)


def instant(s, name):
    if not isinstance(s, str):
        raise ValueError(f"{name} missing ISO timestamp with UTC offset")
    try:
        v = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError as ex:
        raise ValueError(f"{name} invalid timestamp") from ex
    if v.tzinfo is None or v.utcoffset() is None:
        raise ValueError(f"{name} must include offset")
    return v.astimezone(dt.timezone.utc)


def url_ok(s):
    if not isinstance(s, str):
        return False
    try:
        u = urlparse(s)
        return u.scheme == "https" and bool(u.hostname) and "." in u.hostname and not u.username and not u.password
    except ValueError:
        return False


def source_records(p, scanned_at):
    raw = p.get("status_evidence") or []
    if not isinstance(raw, list):
        return [], ["status_evidence must be an array"]
    src, issues = [], []
    for i, s in enumerate(raw):
        if not isinstance(s, dict):
            issues.append(f"status_evidence[{i}] invalid"); continue
        try:
            status = str(s["status"]).lower().strip()
            typ = str(s["source_type"]).lower().strip()
            if status not in VALID_STATUS or typ not in SOURCE_TYPES:
                raise ValueError("invalid status or source_type")
            method = str(s.get("retrieval_method") or "").lower().strip()
            if method not in LIVE_METHODS:
                raise ValueError("fresh status requires retrieval_method=live_mls/live_listing_page/live_api/seller_message; cached snippets disallowed")
            if typ == "seller_direct" and method != "seller_message":
                raise ValueError("private seller availability must come from fresh seller_message")
            if typ == "zillow_off_market" and method != "live_api":
                raise ValueError("Zillow off-market determination requires live_api")
            if typ == "seller_direct" and status not in {"private_available", "off_market", "sold", "withdrawn"}:
                raise ValueError("seller_direct cannot establish public active listing")
            if typ == "zillow_off_market" and status not in {"off_market", "sold"}:
                raise ValueError("Zillow off-market endpoint cannot establish active listing")
            checked = instant(s["checked_at"], "status check")
            if checked > scanned_at + dt.timedelta(minutes=10):
                raise ValueError("status check occurs after scan")
            if scanned_at - checked > dt.timedelta(hours=MAX_STATUS_AGE_HOURS):
                raise ValueError("status check too old")
            event = instant(s["event_at"], "status event")
            if event > checked:
                raise ValueError("status event occurs after actual check")
            if not url_ok(s.get("url")) and typ != "seller_direct":
                raise ValueError("status source URL must be HTTPS")
            price = num(s.get("price"), "source price", min_value=100, optional=True)
            src.append({"status":status,"source_type":typ,"retrieval_method":method,"checked":checked,"event":event,"price":price,"url":s.get("url")})
        except (KeyError, ValueError, TypeError) as e:
            issues.append(f"status_evidence[{i}]: {e}")
    return src, issues


def newest_status(evidence):
    if not evidence:
        return None, ["no fresh first-party/MLS/broker/seller status evidence"]
    # More recent LISTING EVENT wins, not later screenshot collection time.
    # Conflicting events within 24h are ambiguous and blocked rather than guessed.
    newest = max(s["event"] for s in evidence)
    recent = [s for s in evidence if (newest - s["event"]) <= dt.timedelta(hours=24)]
    if len({s["status"] for s in recent}) > 1:
        return None, ["conflicting latest listing statuses"]
    if len({s["price"] for s in recent if s["event"]==newest and s["price"] is not None})>1:
        return None, ["conflicting latest listing prices"]
    chosen = max(recent, key=lambda s: (s["event"], s["checked"]))
    return chosen, []


def mortgage_payment(balance, rate, months):
    if balance == 0:
        return 0.0
    monthly = rate / 12
    if monthly == 0:
        return balance / months
    power = (1 + monthly) ** months
    return balance * monthly * power / (power - 1)


def execution_adjustment(net,cash,rehab,closing,holding,debt,fixed_costs,risk,policy):
    # Independently recompute; never accept a claimed execution-adjusted score.
    condition=risk.get("condition","unknown")
    if condition not in policy["setup_floor_months"]:condition="unknown"
    high=num(risk.get("rehab_high",rehab),"high rehab sensitivity",min_value=0)
    high=max(rehab,high)
    extra=max(rehab*policy["minimum_overrun_fraction"][condition],(high-rehab)*policy["high_rehab_gap_fraction"])
    delay=min(12,max(policy["setup_floor_months"][condition],rehab/policy["rehab_dollars_per_month"]))
    carry=(debt+fixed_costs)*delay
    allocated=min(carry,holding)
    adjusted_cash=cash+extra+carry-allocated
    first_year=net*(12-delay)
    return {"setup_months":round(delay,3),"additional_rehab_contingency":round(extra,2),
            "pre_rent_carry":round(carry,2),"holding_already_budgeted":round(allocated,2),
            "incremental_carry":round(carry-allocated,2),"adjusted_cash_at_risk":round(adjusted_cash,2),
            "first_year_distributions":round(first_year,2),"first_year_coc":round(first_year/adjusted_cash,6),
            "basis":policy["basis"]}

def analyze(p, scanned_at, policy=None):
    pid = str(p.get("id") or "").strip()
    errors, flags = [], []
    if not pid or not str(p.get("address") or "").strip():
        return {"id":pid or "?", "decision":"BLOCK", "errors":["missing property ID/address"], "flags":[]}
    if str(p.get("owner_status") or "").lower().strip() in OWNER_PASS:
        return {"id":pid,"decision":"ARCHIVE","errors":[],"flags":["owner status Pass/Closed"]}
    evidence, issues = source_records(p, scanned_at)
    errors.extend(issues)
    latest, si = newest_status(evidence)
    errors.extend(si)
    if not latest:
        return {"id":pid,"decision":"BLOCK","errors":errors,"flags":flags}
    if latest["status"] in INACTIVE:
        return {"id":pid,"decision":"ARCHIVE","errors":errors,"flags":[f"latest status {latest['status']}","do not publish"],"status_source":latest["url"]}
    if latest["status"] not in ACTIVE:
        return {"id":pid,"decision":"BLOCK","errors":errors+["not currently available"],"flags":flags}
    if latest["status"] == "private_available" and latest["source_type"] != "seller_direct":
        errors.append("private availability requires seller_direct evidence")
    if latest["status"] == "active" and latest["source_type"] not in {"mls","broker","zillow_live_search"}:
        errors.append("active requires fresh live listing source")
    if not url_ok(p.get("listing_url")):
        errors.append("listing_url must be real HTTPS URL")

    ask = p.get("ask_price")
    try:
        ask = num(ask,"ask_price",min_value=100)
    except ValueError as e:
        errors.append(str(e)); ask = None
    # Validate against current source listing ask; explicitly refuse stale prices.
    live_prices = [s for s in evidence if s["status"] == "active" and s["price"] is not None]
    if ask is not None and latest["status"] == "active" and latest["price"] is not None:
        recent_price = latest
        if abs(ask - recent_price["price"]) > 1:
            errors.append(f"stale asking price {ask:.0f}; latest verified {recent_price['price']:.0f}")
    elif latest["status"] == "active":
        errors.append("no current listing price from source evidence")

    risk = p.get("execution_risk")
    if not isinstance(risk,dict) or risk.get("condition") not in {"light","moderate","major","unknown"} or not isinstance(risk.get("promotion_blockers"),list):
        errors.append("missing structured execution-risk assessment")
    elif risk.get("full_gut") is True or risk.get("disposition")=="PASS_FULL_GUT" or risk["promotion_blockers"] or risk["condition"] in {"major","unknown"}:
        errors.append("unresolved condition or execution risk; review only")
    f = p.get("financials")
    if not isinstance(f, dict):
        errors.append("missing financials"); return {"id":pid,"decision":"BLOCK","errors":errors,"flags":flags}
    try:
        price = num(f.get("purchase_price"),"purchase_price",min_value=100)
        rehab = num(f.get("rehab"),"rehab",min_value=0)
        closing = num(f.get("closing_holding"),"closing_holding",min_value=0)
        holding = num(f.get("holding_costs",0),"itemized holding costs",min_value=0,max_value=closing)
        rent = num(f.get("monthly_owner_rent"),"monthly_owner_rent",min_value=1)
        taxes = num(f.get("annual_taxes"),"annual_taxes",min_value=0)
        insurance = num(f.get("annual_insurance"),"annual_insurance",min_value=0)
        other = num(f.get("monthly_other_owner_costs"),"monthly_other_owner_costs",min_value=0)
        reserves = num(f.get("reserves_fraction"),"reserves_fraction",min_value=0,max_value=1)
        loan = num(f.get("loan_amount"),"loan_amount",min_value=0)
        interest = num(f.get("annual_loan_interest_fraction"),"annual_loan_interest_fraction",min_value=0,max_value=1)
        months = f.get("loan_term_months")
        if isinstance(months, bool) or not isinstance(months,int) or months not in SUPPORTED_MORTGAGE_MONTHS:
            raise ValueError("loan_term_months must be 180/240/300/360")
        if loan > price + 1:
            raise ValueError("loan_amount exceeds purchase price (separate rehab financing explicitly)")
        if loan > 0 and not f.get("lender_name"):
            raise ValueError("lender_name required for debt scenario")
        if loan > 0 and not f.get("lender_terms_verified", False):
            flags.append("financing is illustrative, not lender-confirmed")
        if loan > 0:
            minimum = num(f.get("lender_minimum_loan"),"lender_minimum_loan",min_value=0)
            if str(f.get("lender_name","")).strip().lower() in {"kiavi","cv3","cv3 financial"} and minimum < 75000:
                raise ValueError("Kiavi/CV3 minimum loan cannot be below published $75,000 without documented lender-specific exception")
            if loan < minimum:
                raise ValueError(f"proposed loan {loan:.0f} BELOW lender minimum {minimum:.0f}")
        # No $40k offer as executable purchase if listing asks $69k.
        if ask is not None and price < ask - 1:
            if not bool(f.get("seller_terms_accepted")):
                flags.append("purchase price below ask is NOT accepted; conditional scenario only")
                scenario_executable = False
            else:
                scenario_executable = True
        else:
            scenario_executable = True
        if str(f.get("rent_evidence") or "").strip().lower() not in {"signed_master_lease","written_operator_offer","documented_market_comps"}:
            flags.append("owner rent estimated/unverified")
            rent_verified = False
        else:
            rent_verified = True
        debt = mortgage_payment(loan,interest,months)
        cash = price + rehab + closing - loan
        net = rent - taxes/12 - insurance/12 - other - rent*reserves - debt
        coc = 12*net/cash if cash>0 else float("nan")
        if cash <= 0 or not math.isfinite(coc):
            raise ValueError("invalid or no cash invested")
        if num(f.get("claimed_cash_needed"),"claimed_cash_needed",min_value=0,optional=True) is not None and abs(f["claimed_cash_needed"]-cash)>MAX_MATH_DRIFT_ABS:
            raise ValueError(f"cash needed mismatch: claimed {f['claimed_cash_needed']}, expected {cash:.0f}")
        if num(f.get("claimed_net_monthly"),"claimed_net_monthly",optional=True) is not None and abs(f["claimed_net_monthly"]-net)>MAX_MATH_DRIFT_ABS:
            raise ValueError(f"net cash flow mismatch: claimed {f['claimed_net_monthly']}, expected {net:.0f}")
        if num(f.get("claimed_coc"),"claimed_coc",optional=True) is not None and abs(f["claimed_coc"]-coc)>MAX_COC_DRIFT_POINTS:
            raise ValueError(f"CoC mismatch: claimed {f['claimed_coc']}, expected {coc:.4f}")
        if num(f.get("claimed_monthly_debt"),"claimed_monthly_debt",min_value=0,optional=True) is not None and abs(f["claimed_monthly_debt"]-debt)>MAX_MATH_DRIFT_ABS:
            raise ValueError(f"mortgage payment mismatch: claimed {f['claimed_monthly_debt']}, expected {debt:.0f}")
        if net<900 or coc<.30:
            errors.append("below preliminary shortlist return floor")
        policy=policy or json.loads(CONFIG_PATH.read_text())["execution_adjustment"]
        adj=execution_adjustment(net,cash,rehab,closing,holding,debt,taxes/12+insurance/12+other,risk if isinstance(risk,dict) else {},policy)
        result = {"id":pid,"address":p["address"],"decision":"BLOCK" if errors else "SHORTLIST", "errors":errors,"flags":flags,
                  "owner_status": str(p.get("owner_status") or "New"), "listing_url": p.get("listing_url"),
                  "listing_status": latest["status"], "status_checked_at": latest["checked"].isoformat(),
                  "source_check":latest["checked"].isoformat(),"status_source":latest["url"],"ask_price":ask,
                  "cash_needed":round(cash,2),"net_monthly":round(net,2),"coc":round(coc,4),
                  "execution_adjusted":adj,"rehab_budget":rehab,"condition":risk.get("condition") if isinstance(risk,dict) else None,"discount_required":max(0,(ask or price)-price),
                  "strategy":f.get("strategy") or "unspecified",
                  "checks":{"active":True,"ask_matches_newest_live_price":True,
                            "financing_above_lender_minimum":True,"offer_executable":bool(scenario_executable),
                            "rent_verified":bool(rent_verified),
                            "passes_return_targets":bool(net>=1000 and coc>=.30)},
                  "high_confidence": bool(scenario_executable and rent_verified and (loan==0 or f.get("lender_terms_verified",False)) and not flags)}
        if errors:
            result["decision"]="BLOCK"
        else:
            photo_ok = (str(f.get("photo_review") or "").lower()=="gallery_reviewed" and
                        isinstance(f.get("photos_reviewed_count"),int) and f["photos_reviewed_count"]>0 and
                        url_ok(f.get("photo_source_url")))
            loan_ok = (loan==0 or (bool(f.get("lender_terms_verified",False)) and url_ok(f.get("lender_quote_url"))))
            price_ok = (scenario_executable and (price >= ask - 1 if ask is not None else False) or
                        bool(f.get("seller_terms_accepted") and url_ok(f.get("accepted_offer_source_url"))))
            result["email_eligible"] = bool(price_ok and rent_verified and loan_ok and net>=1000 and coc>=.30 and photo_ok)
        return result
    except (ValueError, TypeError, OverflowError, ZeroDivisionError) as ex:
        return {"id":pid,"decision":"BLOCK","errors":errors+[str(ex)],"flags":flags}


def validate(doc):
    if not isinstance(doc,dict) or not isinstance(doc.get("properties"), list):
        raise ValueError("input must be object with properties array")
    scanned = instant(doc.get("scanned_at"),"scanned_at")
    policy=json.loads(CONFIG_PATH.read_text())["execution_adjustment"]
    ids, results, duplicate = set(), [], []
    for p in doc["properties"]:
        if not isinstance(p,dict):
            results.append({"id":"?","decision":"BLOCK","errors":["property is not object"]}); continue
        pid = p.get("id")
        if pid in ids:
            duplicate.append(str(pid))
        ids.add(pid)
        results.append(analyze(p,scanned,policy))
    blockers=[{"id":r["id"],"errors":r.get("errors",[])} for r in results if r["decision"]=="BLOCK"]
    fatal=[]
    if duplicate:
        fatal.append({"id":"SCANNED_DATA","errors":["duplicate property IDs: "+", ".join(duplicate)]})
    # Per-property failure is quarantined, not allowed to suppress unrelated valid finds.
    # Duplicate IDs are ambiguous globally: suppress all publishing rather than select arbitrarily.
    approved=not fatal
    publish=[r for r in results if r["decision"]=="SHORTLIST"] if approved else []
    publish.sort(key=lambda x:(x["checks"]["passes_return_targets"],
                                x["execution_adjusted"]["first_year_coc"],x["net_monthly"],
                                x["discount_required"]==0,-x["discount_required"],
                                x["coc"],-x["execution_adjusted"]["adjusted_cash_at_risk"],-x["rehab_budget"]),reverse=True)
    eligible=[r for r in publish if r.get("email_eligible")]
    return {"approved":approved,"scan_complete":not blockers and not fatal,
            "publish_best":publish[:5],"publish_email":eligible[:5],
            "archive":[r for r in results if r["decision"]=="ARCHIVE"],
            "quarantine":blockers,
            "excluded":[r for r in results if r["decision"]!="SHORTLIST"],
            "failures":fatal,
            "counts":{"input":len(doc["properties"]),"shortlisted":len(publish[:5]),"email":len(eligible[:5]),"archived":sum(r["decision"]=="ARCHIVE" for r in results),"quarantined":len(blockers)}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("snapshot",type=Path)
    ap.add_argument("--out",required=True,type=Path)
    args=ap.parse_args()
    try:
        doc=json.loads(args.snapshot.read_text(encoding="utf-8"))
        report=validate(doc)
    except (OSError,ValueError,json.JSONDecodeError) as e:
        report={"approved":False,"publish_best":[],"publish_email":[],"failures":[{"id":"INPUT","errors":[str(e)]}]}
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    print(f"APPROVED={report['approved']} shortlist={len(report['publish_best'])} email={len(report['publish_email'])} quarantined={len(report.get('quarantine',[]))} fatal={len(report['failures'])}")
    if not report["approved"]:
        for f in report["failures"]:print(f"FAIL {f['id']}: {'; '.join(f['errors'])}",file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    sys.exit(main())
