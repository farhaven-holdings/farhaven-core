"""Build formula-preserving spreadsheet updates, never mutate a live workbook here.

A caller must read the complete workbook snapshot, execute the pipeline, then
apply this exact plan atomically through an authorized Sheets client and verify.
"""
import hashlib
import json
from filter_deals import property_key
from watchlist_plan import owner_snapshot
from publication import arithmetic_ok
from audit_trail import sheet_evidence,fingerprint

# The current native workbook is formula-driven. Keep its existing formulas.
DEALS_FORMULA_COLUMNS={21,28,29,30,31,32,33,37,38,52,53,54,58,59,60,66,68,69}
BEST_FORMULA_COLUMNS={1,*range(3,16)}
FINANCE_HEADER=("Property ID","Property","Scenario","Price","Rehab+Furnish","Closing+Hold","Farhaven Rent/Mo","Taxes/Year","Insurance/Year","Other Owner Costs/Mo","Reserve %","Purchase LTV","Interest Rate","Loan","Cash Upfront","Debt P&I/Mo","Net CF/Mo","CoC","Lender Feasibility","Rent/Price Confidence","Selection","Reason/Tradeoff","Evidence")
DEALS_EXPECTED={1:"Property ID",2:"Address",3:"City",4:"Market",5:"ZIP",7:"Bedrooms",8:"Bathrooms",9:"Paying Residents",12:"Public Listing/Lead Availability",13:"Review Stage",14:"Ask Price",16:"Rehab Budget",17:"Closing + Hold",18:"Gross/Resident/Mo",19:"Owner Share",20:"Fixed Owner Rent/Mo (verified terms only)",22:"Taxes/Year",23:"Insurance/Year",24:"Other Owner Costs/Mo",25:"Reserve Rate",26:"Purchase LTV",27:"Mortgage Rate",39:"Confidence",40:"Last Seen",41:"Status Checked",42:"Next Move",43:"Listing Link",45:"Ask Source",49:"Recommended Funding",50:"Decision / Priority",61:"Photo Review",62:"Rent Evidence",70:"My Persisted Status"}

def digest(snapshot):
    return hashlib.sha256(json.dumps({k:v for k,v in snapshot.items() if k!="read_at"},sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def at(row,col):
    return row[col-1] if len(row)>=col else None

def populated(value):
    return value is not None and value!=""

def formula_ready_deals_row(row, caretaker=False):
    """Only blank identity/input rows with a complete native formula template.
    A migrated blank row may have formulas I/AX and a default checkbox in BW;
    never treat owner notes, overrides, favorite state or BX research as free.
    """
    if not all(isinstance(at(row,c),str) and at(row,c).startswith("=") for c in DEALS_FORMULA_COLUMNS):
        return False
    for c,v in enumerate(row,1):
        if c in DEALS_FORMULA_COLUMNS or not populated(v):
            continue
        if caretaker and c in {9,50} and isinstance(v,str) and v.startswith("="):
            continue
        if caretaker and c==75 and type(v) is bool:
            continue
        return False
    return True

def free_deals_rows(grid):
    caretaker=occupancy_schema(grid)
    return [i for i,row in enumerate(grid[1:],2) if formula_ready_deals_row(row,caretaker)]

def cell(sheet,row,col,value,formula=False):
    return {"sheet":sheet,"row":row,"column":col,"value":value,"formula":formula}

def plan_writes(result,config,snapshot,scanned_at):
    preview=result.get("watchlist_preview",{})
    if not preview.get("approved") or not preview.get("safe_to_replace_best"):
        return {"ready":False,"reason":"complete_validated_recheck_required","updates":[]}
    ids,owners=owner_snapshot(snapshot["deals_identity"],snapshot["deals_status"],
                              snapshot["best"],snapshot["read_at"],scanned_at)
    deals=snapshot["deals_grid"]
    finance=snapshot["financing_values"]
    best_formulas=snapshot["best_formulas"]
    if not deals or any(at(deals[0],col)!=name for col,name in DEALS_EXPECTED.items()):
        raise ValueError("Deals grid schema changed")
    if not finance or tuple(finance[0])!=FINANCE_HEADER:
        raise ValueError("Financing Options schema changed")
    if [r[:5] for r in deals[:len(snapshot["deals_identity"])]]!=snapshot["deals_identity"]:
        raise ValueError("Deals grid identity no longer matches owner snapshot")
    # Finance rows must be read as rendered values so formula-linked IDs are actual IDs.
    locations={at(r,1):i for i,r in enumerate(deals[1:],2) if populated(at(r,1))}
    if len(locations)!=len(ids):
        raise ValueError("Canonical rows no longer match IDs")
    updates=[]
    occupied={i for i,r in enumerate(deals[1:],2) if populated(at(r,1))}
    free=free_deals_rows(deals)
    finance_row=max([1]+[i for i,r in enumerate(finance[1:],2) if any(populated(v) for v in r)])+1
    selected=preview["publish_best"]
    if len(selected)>config["shortlist_limit"]:
        raise ValueError("Invalid shortlist size")
    pids=[]
    # Persist live dropdown choices before any reranking.
    for key,pid in ids.items():
        r=locations[pid]
        if owners[key]!="New" or populated(at(deals[r-1],70)):
            updates.append(cell("Deals",r,70,owners[key]))
    # Only verified archive entries; do not delete rows or formulas.
    for item in preview["archive_preview"]:
        pid=item["existing_id"]
        if item["reason"]!="owner_decision":
            updates.append(cell("Deals",locations[pid],12,item["reason"].replace("_"," ").title()))
    for pick in selected:
        s=pick["scenario"]
        if not arithmetic_ok(s,config):
            raise ValueError("Selected math fails validation")
        key=pick["key"]
        pid=ids.get(key,"CORE-"+hashlib.sha256(key.encode()).hexdigest()[:16].upper())
        pids.append((pid,pick["owner_status"]))
        p=next(r["property"] for r in result["rows"] if property_key(r["property"])==key)
        is_new=pid not in locations
        if not is_new:
            row=locations[pid]
            old=deals[row-1]
            # Owner inputs affect research only until the native formula mapping is reconciled.
            if populated(at(old,73)) or populated(at(old,74)) or at(old,75) is False:
                return {"ready":False,"reason":"owner_underwriting_inputs_require_native_reconciliation","updates":[]}
            # Never replace a verified operator/lender/contractor underwriting with provisional numbers.
            if populated(at(old,20)) or any(at(old,col) in {"Written operator terms","Signed lease","Market rent verified","Contractor bid","Lender quote","Cash verified","Seller financing verified","Offer/terms confirmed"} for col in (62,63,64,65)):
                return {"ready":False,"reason":"existing_verified_terms_need_explicit_reconciliation","updates":[]}
        else:
            row=free.pop(0) if free else None
            if row is None:
                return {"ready":False,"reason":"no_safe_preformatted_deals_row","updates":[]}
            occupied.add(row);locations[pid]=row
        if not all(isinstance(at(deals[row-1],c),str) and at(deals[row-1],c).startswith("=") for c in DEALS_FORMULA_COLUMNS):
            return {"ready":False,"reason":"deals_formulas_missing","updates":[]}
        records=list({r["calculation_id"]:r for row_data in result["rows"] if property_key(row_data["property"])==key for r in row_data.get("calculation_records",[]) if r["calculation_id"]==s.get("calculation_id")}.values())
        if len(records)!=1 or records[0]["calculation_id"]!=fingerprint({k:v for k,v in records[0].items() if k!="calculation_id"}) or records[0]["config_hash"]!=fingerprint(config):
            return {"ready":False,"reason":"missing_or_invalid_calculation_record","updates":[]}
        record=records[0]
        if record["results"]!={k:v for k,v in s.items() if k!="calculation_id"}:
            return {"ready":False,"reason":"calculation_record_result_mismatch","updates":[]}
        # Use actual asking-price case for base assumptions; recommendation is in Financing Options.
        base=pick.get("asking_price_scenario")
        if not base or base["price"]!=p["asking_price"] or not arithmetic_ok(base,config):
            return {"ready":False,"reason":"same_funding_asking_price_case_required","updates":[]}
        if (base["loan_amount"] and base["loan_term_years"]!=30) or (s["loan_amount"] and s["loan_term_years"]!=30):
            return {"ready":False,"reason":"existing_sheet_base_formulas_only_support_30_year_loans","updates":[]}
        if base["loan_amount"] and not base["annual_interest_rate"]:
            return {"ready":False,"reason":"existing_sheet_base_formula_requires_positive_interest","updates":[]}
        if base["rent_basis"]=="fixed_owner_rent":
            return {"ready":False,"reason":"fixed_rent_requires_verified_sheet_terms_mapping","updates":[]}
        # Input cells only, never touch formula columns.
        layout_task=next((r.get("layout_task") for r in result["rows"] if property_key(r["property"])==key),None)
        next_action=pick["next_action"]
        if layout_task and layout_task["next_action"] not in next_action:
            next_action+="; "+layout_task["next_action"]
        data={1:pid,2:p["address"],3:p["city"],4:p["city"],5:p["zip"],7:p["bedrooms"],
              9:base["paying_residents"],10:base["operator_model"],11:base["operator_model"],
              12:"Active" if pick["status_evidence"]["status"]=="active" else "Private Available",
              13:"REVIEW",14:p["asking_price"],15:s["price"],16:base["rehab"],
              17:base["closing_costs"]+base["holding_costs"]+base["other_upfront"],
              18:base["resident_rate"],19:base["owner_share"],22:base["monthly_taxes"]*12,
              23:base["monthly_insurance"]*12,24:base["monthly_other_costs"],25:base["reserve_rate"],
              26:base["loan_amount"]/base["price"],27:base["annual_interest_rate"],
              39:pick["confidence"],40:result["as_of"],41:pick["status_evidence"]["checked_at"],
              42:next_action,43:pick["listing_url"],45:pick["status_evidence"].get("url") or "Seller evidence",
              49:s["funding"],50:"REVIEW - "+s["qualification"],61:"Not reviewed",62:"Heuristic only",
              70:pick["owner_status"]}
        if p.get("bathrooms") is not None: data[8]=p["bathrooms"]
        if not all(c in DEALS_EXPECTED or c in {10,11,15} for c in data):
            raise AssertionError("Unexpected Deals input column")
        if any(c in DEALS_FORMULA_COLUMNS for c in data):
            raise AssertionError("Formula overwrite")
        if at(deals[0],74)=="Resident slots (before caretaker)" and at(deals[0],75)=="Live-in caretaker" and base["operator_model"]=="independent_living_default" and base.get("resident_slots") is not None:
            data[74]=base["resident_slots"] if base["resident_slots"]!=p.get("bedrooms") else ""
            data[9]=f'=IF($A{row}="","",IF(ISNUMBER($BV{row}),MAX(0,$BV{row}-IF(AND(ISLOGICAL($BW{row}),NOT($BW{row})),0,1)),IF(ISNUMBER($G{row}),MAX(0,$G{row}-IF(AND(ISLOGICAL($BW{row}),NOT($BW{row})),0,1)),"")))'
        if is_new and occupancy_schema(deals):
            data[75]=True
        updates.extend(cell("Deals",row,c,v,formula=isinstance(v,str) and v.startswith("=")) for c,v in data.items())
        # Preserve prior financing cases, demote only prior selection.
        for i,old in enumerate(finance[1:],2):
            if at(old,1)==pid and at(old,21)=="RECOMMENDED":
                updates.append(cell("Financing Options",i,21,"HISTORICAL"))
        if finance_row>200:
            return {"ready":False,"reason":"financing_formula_lookup_capacity_exhausted","updates":[]}
        i=finance_row;finance_row+=1
        # Explicit taxes held fixed per underwriting. Do not inherit older proportional tax formula.
        fin=[pid,p["address"],"Farhaven Core "+result["as_of"],s["price"],s["rehab"],
             s["closing_costs"]+s["holding_costs"]+s["other_upfront"],s["owner_rent"],s["monthly_taxes"]*12,
             s["monthly_insurance"]*12,s["monthly_other_costs"],s["reserve_rate"],s["loan_amount"]/s["price"],s["annual_interest_rate"],
             f"=D{i}*L{i}",f"=D{i}+E{i}+F{i}-N{i}",f"=IF(N{i}=0,0,IF(M{i}=0,N{i}/360,-PMT(M{i}/12,360,N{i})))",
             f"=G{i}-H{i}/12-I{i}/12-J{i}-G{i}*K{i}-P{i}",f"=IF(O{i}>0,Q{i}*12/O{i},\"\")",
             "Illustrative - confirm lender" if s["loan_amount"] else "Cash - verify funds",
             "PRELIMINARY","RECOMMENDED",next_action,sheet_evidence(record,pick["listing_url"])]
        if occupancy_schema(deals) and base["operator_model"]=="independent_living_default":
            fin[6]=linked_rent_formula(i)
        updates.extend(cell("Financing Options",i,c,v,formula=c in {14,15,16,17,18} or (c==7 and isinstance(v,str) and v.startswith("="))) for c,v in enumerate(fin,1))
    # Best is a formula view. Only B and P are written, never A or C:O.
    for j in range(max(len(pids),len(snapshot["best"])-1)):
        row=j+5
        old=best_formulas[j+1] if len(best_formulas)>j+1 else []
        if not all(isinstance(at(old,c),str) and at(old,c).startswith("=") for c in BEST_FORMULA_COLUMNS):
            return {"ready":False,"reason":"best_formulas_missing","updates":[]}
        # Refuse to publish an ID beyond the native formula lookup until the
        # lookup migration is independently verified. No blank financial cards.
        if j<len(pids) and locations[pids[j][0]]>500:
            if any("Deals!" in at(old,c) and "$500" in at(old,c) for c in BEST_FORMULA_COLUMNS):
                return {"ready":False,"reason":"best_lookup_capacity_migration_required","updates":[]}
        pid,owner=pids[j] if j<len(pids) else ("","")
        updates.extend([cell("BEST OPPORTUNITIES",row,2,owner),cell("BEST OPPORTUNITIES",row,16,pid)])
    # Collapse duplicate cell writes (same owner status persisted and selected).
    updates=list({(u["sheet"],u["row"],u["column"]):u for u in updates}.values())
    return {"ready":True,"updates":updates,"snapshot_hash":digest(snapshot),
            "expected_best":[{"id":pid,"status":owner,"cash":pick["scenario"]["cash_invested"],"net_cf":pick["scenario"]["net_monthly_cash_flow"],"coc":pick["scenario"]["cash_on_cash"]} for (pid,owner),pick in zip(pids,selected)],
            "note":"Plan only. Re-read complete snapshot and compare hash before applying; verify rendered numbers afterwards."}

def verify_precondition(write_plan,current_snapshot):
    if not write_plan.get("ready") or digest(current_snapshot)!=write_plan.get("snapshot_hash"):
        raise ValueError("Spreadsheet changed since plan or plan not ready")
    return True

def occupancy_schema(grid):
    return bool(grid and at(grid[0],74)=="Resident slots (before caretaker)" and at(grid[0],75)=="Live-in caretaker")

def linked_rent_formula(row):
    index=f'INDEX(Deals!$U$2:$U,MATCH($A{row},Deals!$A$2:$A,0))'
    return f'=IFERROR(IF(ISNUMBER({index}),{index},""),"")'

def batch_requests(write_plan,sheet_ids,current_snapshot):
    """Typed Google Sheets batchUpdate requests; caller executes only after read-back."""
    verify_precondition(write_plan,current_snapshot)
    requests=[]
    for u in write_plan["updates"]:
        v=u["value"]
        if u["formula"]:
            allowed = u["sheet"]=="Financing Options" and u["column"] in {14,15,16,17,18}
            if occupancy_schema(current_snapshot.get("deals_grid",[])):
                allowed = allowed or (u["sheet"]=="Deals" and u["column"]==9 and isinstance(v,str) and v.startswith(f'=IF($A{u["row"]}="","",IF(ISNUMBER($BV{u["row"]})'))
                allowed = allowed or (u["sheet"]=="Financing Options" and u["column"]==7 and v==linked_rent_formula(u["row"]))
            if not allowed or not isinstance(v,str) or not v.startswith("="):
                raise ValueError("Unexpected formula write")
            entered={"formulaValue":v}
        elif v is None or v=="":
            entered={}
        elif type(v) in (int,float):
            entered={"numberValue":v}
        elif type(v) is bool:
            entered={"boolValue":v}
        elif isinstance(v,str):
            entered={"stringValue":v}
        else:
            raise ValueError("Unsupported cell type")
        if u["sheet"]=="BEST OPPORTUNITIES" and u["column"] not in {2,16}:
            raise ValueError("Cannot overwrite Best formulas")
        if u["sheet"]=="Deals" and u["column"] in DEALS_FORMULA_COLUMNS:
            raise ValueError("Cannot overwrite Deals formulas")
        requests.append({"updateCells":{"start":{"sheetId":sheet_ids[u["sheet"]],"rowIndex":u["row"]-1,"columnIndex":u["column"]-1},
                                        "rows":[{"values":[{"userEnteredValue":entered}]}],"fields":"userEnteredValue"}})
    return requests

def verify_readback(write_plan,rows):
    """Compare actual rendered Best values, including owner statuses and financial math."""
    expected=write_plan["expected_best"]
    actual=[r for r in rows[1:] if populated(at(r,16))]
    if len(actual)!=len(expected):
        raise ValueError("Best row count mismatch")
    for row,p in zip(actual,expected):
        if at(row,16)!=p["id"] or at(row,2)!=p["status"]:
            raise ValueError("Best ID or owner status mismatch")
        for col,key,tol in ((10,"cash",.05),(11,"net_cf",.05),(12,"coc",.00002)):
            v=at(row,col)
            if type(v) not in (int,float) or abs(v-p[key])>tol:
                raise ValueError("Rendered financial mismatch: "+key)
    return True
