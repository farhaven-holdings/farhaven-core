"""Persist discovery independently of the capped Best shortlist.

New properties are inserted into existing formula-ready Deals rows. Existing
records are never silently overwritten by a new preliminary model. The ledger
retains all refreshed estimates; conflicting existing rows need reconciliation.
No changes to BEST or emails in this phase.
"""
import hashlib
from filter_deals import number, property_key
from publication import arithmetic_ok, current_status, instant, https
from watchlist_plan import owner_snapshot
from watchlist_sync import at, populated, cell, digest, DEALS_EXPECTED, DEALS_FORMULA_COLUMNS

def plan_candidate_writes(result,config,snapshot,scanned_at):
    ids,owners=owner_snapshot(snapshot["deals_identity"],snapshot["deals_status"],snapshot["best"],snapshot["read_at"],scanned_at)
    deals=snapshot["deals_grid"]
    if not snapshot.get("complete_ranges") or not deals or any(at(deals[0],col)!=name for col,name in DEALS_EXPECTED.items()):
        return {"ready":False,"reason":"complete_canonical_schema_required","updates":[]}
    if [r[:5] for r in deals[:len(snapshot["deals_identity"])]]!=snapshot["deals_identity"]:
        raise ValueError("Canonical identities changed")
    occupied={i for i,r in enumerate(deals[1:],2) if populated(at(r,1))}
    if len(occupied)!=len(ids):
        raise ValueError("Canonical identity count mismatch")
    locations={str(at(deals[i-1],1)):i for i in occupied}
    free=[i for i in range(2,min(len(deals)+1,501)) if i not in occupied and
          all(isinstance(at(deals[i-1],c),str) and at(deals[i-1],c).startswith("=") for c in DEALS_FORMULA_COLUMNS) and
          not any(populated(v) for c,v in enumerate(deals[i-1],1) if c not in DEALS_FORMULA_COLUMNS)]
    properties={property_key(r["property"]):r["property"] for r in result["rows"] if property_key(r["property"])}
    updates=[]; expected=[]; retained=[]; unresolved=[]
    for x in result["candidate_ledger"]:
        key=x["key"]
        if not key:
            unresolved.append({"address":x["address"],"reason":"missing_canonical_identity"})
            continue
        if key in ids:
            # Preserve both source evidence and existing verified/owner-controlled
            # underwriting. Existing candidate re-screen remains visible in ledger.
            i=locations[ids[key]]
            retained.append({"key":key,"id":ids[key],"row":i,"owner_status":owners[key],
                             "reason":"existing_row_preserved; reconcile changed inputs before update",
                             "ask_changed":at(deals[i-1],14)!=x["asking_price"]})
            continue
        if not free:
            return {"ready":False,"reason":"insufficient_preformatted_deals_rows","updates":[],
                    "retained_existing":retained,"unresolved":unresolved}
        i=free.pop(0);pid="CORE-"+hashlib.sha256(key.encode()).hexdigest()[:16].upper()
        if pid in locations:raise ValueError("Property ID collision")
        locations[pid]=i
        p=properties[key]
        evidence,error=current_status(p,instant(scanned_at))
        availability="Unverified"
        if evidence and not error:
            availability={"active":"Active","private_available":"Private Available","sold":"Sold",
                "off_market":"Off Market","withdrawn":"Withdrawn","expired":"Expired",
                "pending":"Pending","under_contract":"Under Contract"}.get(evidence["status"],"Unverified")
        owner=x["owner_status"] if x["owner_status"] in {"New","Interested","Investigating","Offer Sent","Under Contract","Hold","Pass","Closed","Owned"} else "New"
        next_move="Core rank "+str(x["rank"])+" | "+x["stage"].replace("_"," ")+" | "+x["discovery_reason"]
        best=x["best_scenario"];base=x["asking_price_scenario"]
        risk=x.get("execution_risk",{})
        if risk.get("promotion_blockers"):
            next_move+=" | "+", ".join(risk["promotion_blockers"])
        if risk:
            next_move+=f' | {risk["condition"]} condition; rehab sensitivity ${risk["rehab_low"]:,.0f}-${risk["rehab_high"]:,.0f} (not bids)'
        if x.get("sensitivity",{}).get("max_rehab_at_targets") is not None:
            next_move+=f' | Max rehab at targets ${x["sensitivity"]["max_rehab_at_targets"]:,.0f}'
        if best:
            next_move+=f' | Tested price ${best["price"]:,.0f}; net ${best["net_monthly_cash_flow"]:,.0f}/mo; CoC {best["cash_on_cash"]:.1%}'
        if x.get("funding_research"):
            alt=x["funding_research"]["conditional_alternative"]["illustrative_scenario"]
            next_move+=f' | Unverified smaller-loan sensitivity ${alt["net_monthly_cash_flow"]:,.0f}/mo; {alt["cash_on_cash"]:.1%}'
        d={1:pid,2:p["address"],3:p["city"],4:p["city"],5:p["zip"],12:availability,
           13:"REVIEW",39:"PRELIMINARY — "+str(risk.get("condition","unknown"))+" condition; source, rent and underwriting verification pending",
           40:result["as_of"],42:next_move,50:"REVIEW - "+x["stage"],61:"Not reviewed",62:"Heuristic only",70:owner}
        if evidence and not error:d[41]=evidence["checked_at"]
        if https(x.get("listing_url")):d[43]=x["listing_url"]
        if https(x.get("source_url")):d[45]=x["source_url"]
        for field,col in (("bedrooms",7),("bathrooms",8),("asking_price",14)):
            if number(x.get(field)) and x[field]>0:d[col]=x[field]
        modeled=False
        if base and arithmetic_ok(base,config) and base["price"]==x["asking_price"] and (not base["loan_amount"] or (base["loan_term_years"]==30 and base["annual_interest_rate"]>0)) and base["rent_basis"]!="fixed_owner_rent":
            d.update({9:base["paying_residents"],10:base["operator_model"],11:base["operator_model"],
                16:base["rehab"],17:base["closing_costs"]+base["holding_costs"]+base["other_upfront"],
                18:base["resident_rate"],19:base["owner_share"],22:base["monthly_taxes"]*12,
                23:base["monthly_insurance"]*12,24:base["monthly_other_costs"],25:base["reserve_rate"],
                26:base["loan_amount"]/base["price"],27:base["annual_interest_rate"],49:base["funding"]})
            modeled=True
        updates.extend(cell("Deals",i,c,v) for c,v in d.items())
        expected.append({"id":pid,"row":i,"owner_status":owner,"modeled":modeled,
                         "cash":base["cash_invested"] if modeled else None,
                         "cf":base["net_monthly_cash_flow"] if modeled else None,
                         "coc":base["cash_on_cash"] if modeled else None})
    return {"ready":True,"updates":updates,"snapshot_hash":digest(snapshot),"expected_candidates":expected,
            "retained_existing":retained,"unresolved":unresolved,
            "note":"Candidate ingestion only. Apply and read back before preparing any independent Best publication plan."}

def verify_candidate_readback(plan,deals_values):
    seen=set()
    for x in plan["expected_candidates"]:
        row=deals_values[x["row"]-1]
        if at(row,1)!=x["id"] or at(row,70)!=x["owner_status"] or x["id"] in seen:
            raise ValueError("Candidate identity/status readback mismatch")
        seen.add(x["id"])
        if x["modeled"]:
            for col,key,tol in ((29,"cash",.05),(31,"cf",.05),(32,"coc",.00002)):
                value=at(row,col)
                if type(value) not in (int,float) or abs(value-x[key])>tol:
                    raise ValueError("Candidate financial mismatch: "+key)
    return True
