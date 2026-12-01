"""Shared offline publication-validation input and subprocess boundary.
No network or publication. Independent validator remains unchanged.
"""
import hashlib, json, subprocess, sys
from watchlist_plan import owner_snapshot
from filter_deals import property_key
from pathlib import Path

def save(path,obj):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=True));tmp.replace(path)

def validation_input(result, scanned_at, snapshot=None):
    records=[]
    ids,owners=owner_snapshot(snapshot['deals_identity'],snapshot['deals_status'],snapshot['best'],snapshot['read_at'],scanned_at) if snapshot else ({},{})
    # Use the same selected scenario as the publication planner when available.
    selected={x['key']:x['scenario'] for x in result.get('watchlist_preview',{}).get('publish_best',[])}
    for x in result['candidate_ledger']:
        if not x['key']:continue
        s=selected.get(x['key'],x['best_scenario']);f={}
        if s:
            f={'purchase_price':s['price'],'rehab':s['rehab'],'closing_holding':s['closing_costs']+s['holding_costs']+s['other_upfront'],'holding_costs':s['holding_costs'],'monthly_owner_rent':s['owner_rent'],'annual_taxes':s['monthly_taxes']*12,'annual_insurance':s['monthly_insurance']*12,'monthly_other_owner_costs':s['monthly_other_costs'],'reserves_fraction':s['reserve_rate'],'loan_amount':s['loan_amount'],'annual_loan_interest_fraction':s['annual_interest_rate'],'loan_term_months':s['loan_term_years']*12 if s['loan_amount'] else 360,'lender_name':'Illustrative DSCR','lender_minimum_loan':75000,'lender_terms_verified':False,'seller_terms_accepted':False,'rent_evidence':'illustrative_40pct_share','photo_review':'not_reviewed','strategy':s['funding'],'claimed_cash_needed':s['cash_invested'],'claimed_net_monthly':s['net_monthly_cash_flow'],'claimed_coc':s['cash_on_cash']}
        records.append({'id':ids.get(x['key'],'CORE-'+hashlib.sha256(x['key'].encode()).hexdigest()[:16].upper()),'address':x['address'],'owner_status':owners.get(x['key'],x['owner_status']),'listing_url':x['listing_url'],'ask_price':x['asking_price'],'status_evidence':x.get('status_evidence',[]),'execution_risk':x['execution_risk'],'financials':f})
    return {'scanned_at':scanned_at,'properties':records}

def run_validator(result,scanned_at,out,validator,snapshot=None):
    save(out/'validation-input.json',validation_input(result,scanned_at,snapshot))
    if not validator.is_file():raise ValueError('Publication validator missing; no Best publication allowed')
    proc=subprocess.run([sys.executable,str(validator),str(out/'validation-input.json'),'--out',str(out/'validated.json')],check=False)
    if proc.returncode:raise ValueError('Independent validator failed')
    return json.loads((out/'validated.json').read_text())
