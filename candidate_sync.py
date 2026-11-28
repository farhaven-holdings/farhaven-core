"""Persist discovery independently of the capped Best shortlist.

New properties are inserted into existing formula-ready Deals rows. Existing
records are never silently overwritten by a new preliminary model. The ledger
retains all refreshed estimates; conflicting existing rows need reconciliation.
Only engine-owned preliminary records can refresh; linked BEST rows and
manual/verified records are protected. No changes to BEST or emails in this phase.
"""
import hashlib
from owner_inputs import has_override
from seller_motivation import summary as motivation_summary
from filter_deals import number, property_key
from publication import arithmetic_ok, current_status, instant, https
from watchlist_plan import owner_snapshot
from watchlist_sync import at, populated, cell, digest, DEALS_EXPECTED, DEALS_FORMULA_COLUMNS, FINANCE_HEADER, occupancy_schema, linked_rent_formula
from execution_risk import assess
from datetime import date
from listing_photos import valid_photo, photo_url, PHOTO_HEADER
from strategy_comparison import STRATEGY_HEADER, START_ROW, WIDTH, finance_row

def same(a,b):
    if type(a) in (int,float) and type(b) in (int,float):
        return abs(a-b)<1e-8
    return ("" if a is None else a)==("" if b is None else b)

def owned_preliminary(old, finance, pid, best_ids):
    # A formula-linked Best entry would otherwise change indirectly without publication.
    if has_override(old) or populated(at(old,72)) or pid in best_ids or not pid.startswith("CORE-") or not str(at(old,39) or "").startswith("PRELIMINARY"):
        return False
    # A display-only thumbnail does not establish condition or underwriting.
    if populated(at(old,44)) and not photo_url(at(old,44)):
        return False
    if any(populated(at(old,c)) for c in (20,46,47,48,51,55,56,57,63,64,65,67)):
        return False
    if at(old,61) not in ("","Not reviewed",None) or at(old,62) not in ("","Heuristic only",None):
        return False
    # Only engine-generated, provisional financing rows may be updated automatically.
    return not any(at(r,1)==pid and at(r,21) in {"RECOMMENDED","REVIEW ONLY"} and
                   (not str(at(r,3) or "").startswith("Core ") or at(r,20)!="PRELIMINARY") for r in finance[1:])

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
    updates=[]; expected=[]; retained=[]; unresolved=[]; refreshed=[]; expected_photos=[]; strategy_refresh=[]
    photo_column_ready=at(deals[0],44)==PHOTO_HEADER
    finance=snapshot.get("finance_grid") or snapshot.get("financing_values") or []
    best_ids={str(at(r,16)) for r in snapshot["best"][1:] if populated(at(r,16))}
    for x in result["candidate_ledger"]:
        key=x["key"]
        if not key:
            unresolved.append({"address":x["address"],"reason":"missing_canonical_identity"})
            continue
        p=properties[key]
        photo=valid_photo(p,date.fromisoformat(result["as_of"])) if photo_column_ready else None
        if x["discovery_status"] in {"archived","excluded","pending"} or x.get("disposition")=="PASS_FULL_GUT":photo=None
        evidence,error=current_status(p,instant(scanned_at))
        existing=key in ids
        old=[]
        if existing:
            pid=ids[key];i=locations[pid];old=deals[i-1]
            # Existing Best/manual financials stay protected; only a blank photo value can be filled.
            if photo and not populated(at(old,44)) and owners[key] not in {"Pass","Closed","Owned"} and str(at(old,12) or "").casefold() not in {"sold","off market","owned","withdrawn","expired","pending"} and str(at(old,13) or "").casefold()!="pass":
                updates.append(cell("Deals",i,44,photo["image_url"]))
                expected_photos.append({"row":i,"id":pid,**photo})
            # A stale/unverified price cannot replace an existing price. A sourced
            # same-price condition update is allowed; nothing here asserts live availability.
            live_price=bool(evidence and not error and evidence.get("status") in {"active","private_available"} and
                            number(evidence.get("price")) and evidence["price"]==x["asking_price"])
            same_ask=same(at(old,14),x["asking_price"])
            sourced_condition=bool(p.get("condition_notes") or p.get("description")) and bool(p.get("condition_source") or p.get("evidence_source")) and p.get("evidence_observed_on")==result["as_of"]
            if (not owned_preliminary(old,finance,pid,best_ids) or
                owners[key] in {"Pass","Closed","Owned","Under Contract","Offer Sent","Hold"} or
                not (live_price or (same_ask and sourced_condition)) or
                not x.get("asking_price_scenario") or not finance or tuple(finance[0])!=FINANCE_HEADER):
                retained.append({"key":key,"id":pid,"row":i,"owner_status":owners[key],
                                 "reason":"existing_row_preserved; requires current evidence and unprotected engine-owned inputs",
                                 "ask_changed":not same_ask})
                continue
            if not all(isinstance(at(old,c),str) and at(old,c).startswith("=") for c in DEALS_FORMULA_COLUMNS):
                raise ValueError("Existing candidate formulas missing")
        else:
            if not free:
                return {"ready":False,"reason":"insufficient_preformatted_deals_rows","updates":[],
                        "retained_existing":retained,"unresolved":unresolved}
            i=free.pop(0);pid="CORE-"+hashlib.sha256(key.encode()).hexdigest()[:16].upper()
            if pid in locations:raise ValueError("Property ID collision")
            locations[pid]=i
        availability="Unverified"
        if evidence and not error:
            availability={"active":"Active","private_available":"Private Available","sold":"Sold",
                "off_market":"Off Market","withdrawn":"Withdrawn","expired":"Expired",
                "pending":"Pending","under_contract":"Under Contract"}.get(evidence["status"],"Unverified")
        owner=owners[key] if existing else x["owner_status"] if x["owner_status"] in {"New","Interested","Investigating","Offer Sent","Under Contract","Hold","Pass","Closed","Owned"} else "New"
        next_move="Core rank "+str(x["rank"])+" | "+x["stage"].replace("_"," ")+" | "+x["discovery_reason"]
        motivation=motivation_summary(x.get("seller_motivation",{}))
        if motivation:next_move+=" | Seller signals: "+motivation
        best=x["best_scenario"];base=x["asking_price_scenario"]
        risk=x.get("execution_risk",{})
        adjusted=x.get("execution_adjusted",{})
        if adjusted:
            next_move+=f' | First-year adjusted CoC {adjusted["first_year_coc"]:.1%}; {adjusted["setup_months"]:g} mo setup; extra rehab ${adjusted["additional_rehab_contingency"]:,.0f}; incremental carry ${adjusted["incremental_carry"]:,.0f} (planning sensitivity)'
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
           40:result["as_of"],42:next_move,50:"PASS - full gut rehab" if x.get("disposition")=="PASS_FULL_GUT" else "REVIEW - "+x["stage"],61:"Not reviewed",62:"Heuristic only",70:owner}
        if photo and not existing and owner not in {"Pass","Closed","Owned"}:
            d[44]=photo["image_url"]
            expected_photos.append({"row":i,"id":pid,**photo})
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
        if modeled and at(deals[0],74)=="Resident slots (before caretaker)" and at(deals[0],75)=="Live-in caretaker" and base["operator_model"]=="independent_living_default":
            slots=base.get("resident_slots")
            if slots is not None:
                d[74]=slots if slots!=x.get("bedrooms") else ""
                d[9]=f'=IF($A{i}="","",IF(ISNUMBER($BV{i}),MAX(0,$BV{i}-IF(AND(ISLOGICAL($BW{i}),NOT($BW{i})),0,1)),IF(ISNUMBER($G{i}),MAX(0,$G{i}-IF(AND(ISLOGICAL($BW{i}),NOT($BW{i})),0,1)),"")))'
        if existing:
            if not modeled:
                retained.append({"key":key,"id":pid,"row":i,"owner_status":owner,"reason":"no safe comparable scenario"})
                continue
            # Identity, owner decisions, source history and unrelated data stay intact.
            for c in (1,2,3,4,5,70): d.pop(c,None)
            if not evidence or error:
                d.pop(12,None);d.pop(40,None);d.pop(41,None);d.pop(43,None);d.pop(45,None)
            if at(old,15) not in (None,"",at(old,14)):
                retained.append({"key":key,"id":pid,"row":i,"owner_status":owner,"reason":"existing offer price protected"})
                continue
            changes={c:v for c,v in d.items() if not same(at(old,c),v)}
            if not changes:
                retained.append({"key":key,"id":pid,"row":i,"owner_status":owner,"reason":"already current"})
                if modeled:strategy_refresh.append({"id":pid,"key":key,"row":i,"modeled":True})
                continue
            d=changes
            refreshed.append({"key":key,"id":pid,"row":i,"owner_status":owner})
        updates.extend(cell("Deals",i,c,v,formula=isinstance(v,str) and v.startswith("=")) for c,v in d.items())
        expected.append({"id":pid,"key":key,"row":i,"owner_status":owner,"modeled":modeled,"existing":existing,
                         "cash":base["cash_invested"] if modeled else None,
                         "cf":base["net_monthly_cash_flow"] if modeled else None,
                         "coc":base["cash_on_cash"] if modeled else None})
    return {"ready":True,"updates":updates,"snapshot_hash":digest(snapshot),"expected_candidates":expected,
            "retained_existing":retained,"refreshed_existing":refreshed,"unresolved":unresolved,"expected_photos":expected_photos,"strategy_refresh":strategy_refresh,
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
    for x in plan.get("expected_photos",[]):
        row=deals_values[x["row"]-1]
        if at(row,1)!=x["id"] or at(row,44)!=x["image_url"]:
            raise ValueError("Photo identity/URL readback mismatch")
    return True

def plan_candidate_finance(plan,result,snapshot):
    """One engine-owned current scenario per candidate; base and finance update together."""
    finance=snapshot.get("finance_grid") or snapshot.get("financing_values") or []
    if not finance or tuple(finance[0])!=FINANCE_HEADER:
        raise ValueError("Financing Options schema changed")
    ledger={x["key"]:x for x in result["candidate_ledger"]}
    available=[i for i,r in enumerate(finance[1:],2) if i<=200 and not any(populated(v) for c,v in enumerate(r,1) if c not in {14,15,16,17,18})]
    expected=[]
    for e in plan["expected_candidates"]:
        if not e["modeled"]:continue
        x=ledger[e["key"]];s=x["best_scenario"];pid=e["id"]
        if not s:raise ValueError("Modeled row without scenario")
        rows=[i for i,r in enumerate(finance[1:],2) if at(r,1)==pid and at(r,21) in {"RECOMMENDED","REVIEW ONLY"}]
        if len(rows)>1:raise ValueError("Duplicate current financing rows")
        if rows:
            i=rows[0];old=finance[i-1]
            if not str(at(old,3) or "").startswith("Core ") or at(old,20)!="PRELIMINARY":
                raise ValueError("Cannot overwrite manual financing row")
        else:
            if not available:raise ValueError("Insufficient Financing Options capacity")
            i=available.pop(0)
        risk=x["execution_risk"]
        blocked=bool(risk["promotion_blockers"])
        selection="REVIEW ONLY" if blocked else "RECOMMENDED"
        reason="; ".join(risk["promotion_blockers"]) if blocked else "Conditional screening scenario; verify price, rehab, rent and funding"
        f=[pid,x["address"],"Core "+result["as_of"]+" conditional",s["price"],s["rehab"],s["closing_costs"]+s["holding_costs"]+s["other_upfront"],s["owner_rent"],
           s["monthly_taxes"]*12,s["monthly_insurance"]*12,s["monthly_other_costs"],s["reserve_rate"],s["loan_amount"]/s["price"],s["annual_interest_rate"],
           f"=D{i}*L{i}",f"=D{i}+E{i}+F{i}-N{i}",f"=IF(N{i}=0,0,IF(M{i}=0,N{i}/360,-PMT(M{i}/12,360,N{i})))",
           f"=G{i}-H{i}/12-I{i}/12-J{i}-G{i}*K{i}-P{i}",f'=IF(O{i}>0,Q{i}*12/O{i},"")',
           "Illustrative - confirm lender" if s["loan_amount"] else "Cash - verify funds","PRELIMINARY",selection,reason,x["listing_url"] or "Source URL unavailable"]
        if occupancy_schema(snapshot.get("deals_grid",[])) and s["operator_model"]=="independent_living_default":
            f[6]=linked_rent_formula(i)
        plan["updates"].extend(cell("Financing Options",i,c,v,formula=c in {14,15,16,17,18} or (c==7 and isinstance(v,str) and v.startswith("="))) for c,v in enumerate(f,1))
        expected.append({"row":i,"id":pid,"selection":selection,"cash":s["cash_invested"],"cf":s["net_monthly_cash_flow"],"coc":s["cash_on_cash"],"price":s["price"]})
    plan["expected_finance"]=expected
    plan_strategy_rows(plan,result,snapshot)
    return plan

def plan_strategy_rows(plan,result,snapshot):
    """Opt-in full grid; keep legacy 2:200 rows and manual rows untouched.
    No implicit schema migration or live write. Refuse partial/insufficient grids."""
    grid=snapshot.get("strategy_grid")
    if grid is None:
        plan["strategy_plan_status"]="extended_finance_snapshot_required"
        return
    if len(grid)<START_ROW or tuple(grid[0][:23])!=FINANCE_HEADER or tuple(grid[0][23:])!=STRATEGY_HEADER or any(len(r)!=WIDTH for r in grid):
        raise ValueError("Complete extended strategy grid required")
    by_key={x["property_key"]:x for x in result.get("strategy_comparisons",[])}
    free=[i for i in range(START_ROW,len(grid)+1) if not any(populated(v) for v in grid[i-1])]
    expected=[]
    for e in plan["expected_candidates"]+plan.get("strategy_refresh",[]):
        if not e["modeled"]:continue
        c=by_key.get(e["key"])
        if c is None:continue
        pid=e["id"]
        # Current manual/owner-controlled comparison rows are never overwritten.
        existing=[(i,r) for i,r in enumerate(grid[START_ROW-1:],START_ROW) if at(r,1)==pid]
        if any(at(r,20)!="CORE STRATEGY - PRELIMINARY" or at(r,21) not in {"ALTERNATIVE","HISTORICAL"} for _,r in existing):
            plan.setdefault("strategy_retained",[]).append(pid)
            continue
        active=[(i,r) for i,r in existing if at(r,26) in {"PURSUE","COMPARE"}]
        current={at(r,24):(i,r) for i,r in active}
        if len(current)!=len(active):raise ValueError("Duplicate active strategy IDs")
        cases=c["strategies"]
        if len(free)<sum(x["id"] not in current for x in cases):raise ValueError("Insufficient strategy rows; no partial write plan")
        wanted={x["id"] for x in cases}
        for sid,(i,r) in current.items():
            if sid not in wanted:
                # Retain prior economics, but no stale active pursuit.
                values=list(r);values[20]="HISTORICAL";values[25]="HISTORICAL"
                for j in (21,26):plan["updates"].append(cell("Financing Options",i,j,values[j-1]))
                expected.append({"row":i,"values":values})
        for x in cases:
            old=current.get(x["id"])
            i=old[0] if old else free.pop(0)
            values=finance_row(pid,next(k["address"] for k in result["candidate_ledger"] if k["key"]==e["key"]),x,x["id"]==c["pursuit_id"])
            if old and all(same(a,b) for a,b in zip(old[1],values)):continue
            plan["updates"].extend(cell("Financing Options",i,j,v) for j,v in enumerate(values,1))
            expected.append({"row":i,"values":values})
    plan["expected_strategy_rows"]=expected
    plan["strategy_plan_status"]="planned_shadow_only"

def verify_strategy_readback(plan,grid):
    for e in plan.get("expected_strategy_rows",[]):
        row=grid[e["row"]-1]
        if len(row)<WIDTH or not all(same(a,b) for a,b in zip(row[:WIDTH],e["values"])):
            raise ValueError("Strategy row readback mismatch")
    return True

def verify_finance_readback(plan,finance):
    for e in plan.get("expected_finance",[]):
        r=finance[e["row"]-1]
        if at(r,1)!=e["id"] or at(r,21)!=e["selection"]:
            raise ValueError("Financing row identity/selection mismatch")
        for col,k,t in ((4,"price",.01),(15,"cash",.05),(17,"cf",.05),(18,"coc",.00002)):
            v=at(r,col)
            if type(v) not in (int,float) or abs(v-e[k])>t:
                raise ValueError("Financing math mismatch: "+k)
    return True
