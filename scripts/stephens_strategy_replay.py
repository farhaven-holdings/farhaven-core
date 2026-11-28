"""Reproduce the 2026-11-26 Stephens discussion, not a new listing verification.

No network, payment, write or publication. Inputs were explicitly discussed
with the owner. The $1,800 qualifying-rent sensitivity is not a rental appraisal.
"""
import sys
import json
from datetime import date
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from run import run
from strategy_comparison import finance_row,STRATEGY_HEADER
from watchlist_sync import FINANCE_HEADER

ROOT=Path(__file__).resolve().parents[1]
def replay():
    p=dict(address="7594 Stephens Rd",city="Center Line",state="MI",zip="48015",bedrooms=4,
           legal_paying_beds=None,estimated_paying_beds=4,bathrooms=2,square_feet=1384,
           asking_price=85000,status="active",checked_on="2026-11-26",
           description="Substantial work and full cleanout; public records 3/1 vs advertised 4/2; no gallery review",
           listing_url="https://www.realestateone.com/MI/Macomb/Center%20Line/7594-Stephens-Center-Line-MI-48015/50225371-MIRM")
    p["source_url"]=p["listing_url"]
    # Replay the explicitly discussed pre-policy four-paying-room scenario only.
    # Current underwriting uses the default caretaker unless the owner opts out.
    p["occupancy_inputs"]={"capacity":4,"caretaker":False}
    base=dict(price=85000,rehab=25000,closing_costs=2550,holding_costs=2000,other_upfront=0,
              monthly_taxes=252.83,monthly_insurance=191.67,monthly_other_costs=0,
              loan_amount=0,annual_interest_rate=0,loan_term_years=0)
    p["scenarios"]=[base,{**base,"loan_amount":68000,"annual_interest_rate":.075,"loan_term_years":30,
                          "minimum_loan":75000,"lender":"Illustrative CV3 rental; below minimum"}]
    a=dict(price=85000,rehab=25000,closing_costs=4000,holding_costs=6000,other_upfront=0,
           bridge_purchase_draw=0,bridge_rehab_draw=0,bridge_payoff=0,bridge_interest_paid=0)
    e=dict(arv=180000,ltv=100000/180000,annual_interest_rate=.075,loan_term_years=30,minimum_loan=75000,
           refinance_closing_costs=3000,monthly_owner_rent=2400,monthly_taxes=252.83,monthly_insurance=191.67,
           monthly_other_costs=0,required_dscr=1.2,monthly_qualifying_rent=1800,
           arv_source="Nov 26 comp sensitivity: 7335 Gronow $172k, 8518 Superior $205k, 8090 Helen $215k; no appraisal",
           lender="Illustrative refinance, no lender quote",
           terms_source="7.5% / 30 yr / 3% exit cost / 1.2 DSCR / $1800 assumed lender qualifying rent; confirm actual terms",
           rent_source="4 paying rooms x $1500 x 40%; legal fourth room and operator terms unverified")
    p["refinance_scenarios"]=[{"name":"Partial cash to refinance","acquisition":a,"exit_terms":e},
        {"name":"Maximum cash to refinance","acquisition":a,"exit_terms":{**e,"ltv":.75,"refinance_closing_costs":4050}}]
    cfg=json.loads((ROOT/"config.json").read_text())
    result=run({"properties":[p],"run_auxiliary":False},cfg,date(2026,11,26))
    if not result["strategy_comparisons"]:raise ValueError("Fixture was not a candidate: "+str(result["discovery_reasons"]))
    c=result["strategy_comparisons"][0]
    assert len(c["strategies"])==4 and c["pursuit_id"],c
    return c,[finance_row("SMOKE-7594-STEPHENS-48015",p["address"],x,x["id"]==c["pursuit_id"]) for x in c["strategies"]]

if __name__=="__main__":
    c,rows=replay()
    print("STEPHENS_HEADER "+json.dumps(list(FINANCE_HEADER+STRATEGY_HEADER),separators=(",",":")))
    for row in rows:print("STEPHENS_ROW "+json.dumps(row,separators=(",",":")))
    print("STEPHENS_GAPS "+json.dumps(c["gaps"],separators=(",",":")))
