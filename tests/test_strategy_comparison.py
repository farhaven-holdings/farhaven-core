import unittest
from copy import deepcopy
from test_pipeline import CONFIG,TODAY,prop,scenario
from run import run
from strategy_comparison import compare,finance_row,STRATEGY_HEADER,WIDTH,START_ROW
from candidate_sync import plan_strategy_rows,verify_strategy_readback
from watchlist_sync import FINANCE_HEADER

def stephens(**kw):
    p=prop(address="7594 Stephens Rd",city="Center Line",zip="48015",asking_price=85000,
           bedrooms=4,legal_paying_beds=4,square_feet=1384,bathrooms=2,description="Needs substantial work; cleanout")
    base=scenario(price=85000,rehab=25000,closing_costs=2550,holding_costs=2000,
                  monthly_taxes=252.83,monthly_insurance=191.67,annual_interest_rate=0,loan_amount=0,loan_term_years=0)
    finance={**base,"loan_amount":68000,"annual_interest_rate":.075,"loan_term_years":30}
    a=dict(price=85000,rehab=25000,closing_costs=4000,holding_costs=6000,other_upfront=0,
           bridge_purchase_draw=0,bridge_rehab_draw=0,bridge_payoff=0,bridge_interest_paid=0)
    e=dict(arv=180000,ltv=100000/180000,annual_interest_rate=.075,loan_term_years=30,minimum_loan=75000,
           refinance_closing_costs=3000,monthly_owner_rent=2400,monthly_taxes=252.83,monthly_insurance=191.67,
           monthly_other_costs=0,required_dscr=1.2,monthly_qualifying_rent=1600,
           arv_source="Historical comparable sales sensitivity",lender="Illustrative exit, not a quote",
           terms_source="Illustrative terms",rent_source="Conditional rent")
    return {**p,"scenarios":[base,finance],"refinance_scenarios":[{"name":"Partial cash to refinance","acquisition":a,"exit_terms":e,"months_to_refinance":4},
             {"name":"Maximum cash to refinance","acquisition":a,"exit_terms":{**e,"ltv":.75,"refinance_closing_costs":4050,"monthly_qualifying_rent":2000},"months_to_refinance":4}],**kw}

class StrategyTests(unittest.TestCase):
    def test_finance_beats_cash_on_capital_efficiency_not_raw_cash_flow(self):
        p=prop(city="Southfield",bedrooms=4,legal_paying_beds=4,description="Move in ready",
               scenarios=[scenario(loan_amount=0,annual_interest_rate=0,loan_term_years=0,rehab=0),
                          scenario(loan_amount=96000,rehab=0)])
        x=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        winner=next(s for s in x["strategies"] if s["id"]==x["pursuit_id"])
        self.assertEqual(winner["type"],"purchase_financing")
        self.assertLess(winner["cf"],next(s["cf"] for s in x["strategies"] if s["type"]=="all_cash"))
    def test_small_turnkey_cash_when_loan_below_minimum(self):
        p=prop(city="Southfield",asking_price=40000,description="Move in ready",bedrooms=4,legal_paying_beds=4,
               scenarios=[scenario(price=40000,rehab=0,loan_amount=0,annual_interest_rate=0,loan_term_years=0),
                          scenario(price=40000,rehab=0,loan_amount=32000)])
        x=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        self.assertEqual(x["strategies"][0]["type"],"all_cash")
    def test_stephens_refinance_core_only_with_separate_denominators(self):
        p=stephens()
        result=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)
        c=result["strategy_comparisons"][0]
        partial=next(s for s in c["strategies"] if s["name"]=="Partial cash to refinance")
        full=next(s for s in c["strategies"] if s["name"]=="Maximum cash to refinance")
        self.assertAlmostEqual(partial["upfront"],120000)
        self.assertAlmostEqual(partial["remaining"],23000)
        self.assertAlmostEqual(partial["cf"],1016.29,places=1)
        self.assertAlmostEqual(partial["retained_coc"],.5302,places=3)
        self.assertAlmostEqual(partial["upfront_coc"],.101629,places=4)
        self.assertLess(full["remaining"],0)
        self.assertIsNone(full["retained_coc"])
        self.assertFalse(full["passes"])
        self.assertFalse(c["publication_allowed"])
        self.assertEqual(c,run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0])
    def test_unverified_refi_cannot_displace_modeled_qualifying_purchase(self):
        p=stephens()
        p["scenarios"][1]["minimum_loan"]=0
        c=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        self.assertEqual(c["strategies"][0]["type"],"purchase_financing")
        self.assertEqual(c["strategies"][0]["feasibility"],"modeled")
    def test_missing_evidence_or_different_rent_fails_closed(self):
        p=stephens()
        p["refinance_scenarios"][0]["exit_terms"]["arv_source"]=""
        p["refinance_scenarios"][1]["exit_terms"]["monthly_owner_rent"]=8000
        c=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        self.assertFalse(any(s["type"]=="cash_to_refi" for s in c["strategies"]))
    def test_full_gut_has_no_pursuit(self):
        p=stephens(description="Down to the studs full gut rehab")
        c=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        self.assertIsNone(c["pursuit_id"])
    def test_shadow_rows_only_after_legacy_range_and_no_manual_overwrite(self):
        r=run({"properties":[stephens()],"run_auxiliary":False},CONFIG,TODAY)
        k=r["candidate_ledger"][0]["key"]
        plan={"expected_candidates":[{"id":"TEST","key":k,"modeled":True}],"updates":[]}
        grid=[list(FINANCE_HEADER+STRATEGY_HEADER)]+[[""]*WIDTH for _ in range(220)]
        plan_strategy_rows(plan,r,{"strategy_grid":grid})
        self.assertGreater(len(plan["expected_strategy_rows"]),1)
        self.assertTrue(all(x["row"]>=START_ROW for x in plan["updates"]))
        self.assertEqual(sum(x["values"][25]=="PURSUE" for x in plan["expected_strategy_rows"]),1)
        for e in plan["expected_strategy_rows"]:grid[e["row"]-1]=deepcopy(e["values"])
        self.assertTrue(verify_strategy_readback(plan,grid))
        next_plan={"expected_candidates":plan["expected_candidates"],"updates":[]}
        plan_strategy_rows(next_plan,r,{"strategy_grid":grid})
        self.assertFalse(next_plan["updates"])
        self.assertEqual(next_plan["expected_strategy_rows"],[])
        # Manual comparison rows remain protected, even on an engine-owned candidate.
        grid[START_ROW-1][19]="MANUAL - PRELIMINARY"
        manual={"expected_candidates":plan["expected_candidates"],"updates":[]}
        plan_strategy_rows(manual,r,{"strategy_grid":grid})
        self.assertEqual(manual["strategy_retained"],["TEST"])
        self.assertFalse(manual["updates"])
        grid[START_ROW-1][19]="CORE STRATEGY - PRELIMINARY"
        grid[START_ROW-1][16]+=1
        with self.assertRaises(ValueError):verify_strategy_readback(plan,grid)

    def test_documented_bridge_can_win_over_purchase_financing(self):
        p=stephens(description="Needs cosmetic work")
        p["scenarios"][1]["minimum_loan"]=0
        case=p["refinance_scenarios"][0]
        # Synthetic, complete evidence: funded purchase, rehab reimbursed, explicit costs.
        case["acquisition"].update(bridge_purchase_draw=68000,bridge_rehab_draw=25000,bridge_payoff=93000)
        case["exit_terms"].update(ltv=125000/180000,refinance_closing_costs=3750,monthly_qualifying_rent=2200,monthly_owner_rent=2400)
        # Use a lower exit rate to create a modeled qualifying path, not a lender quote.
        case["exit_terms"]["annual_interest_rate"]=.05
        case["months_to_refinance"]=3
        case["execution_evidence"]={k:"https://example.com/"+k for k in ("value_source","lender_quote","capital_plan","rehab_scope","timeline_source","rent_source")}
        c=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)["strategy_comparisons"][0]
        b=next(x for x in c["strategies"] if x["type"]=="brrrr")
        self.assertEqual(b["feasibility"],"modeled")
        self.assertEqual(b["upfront"],52000)
        self.assertEqual(b["remaining"],-1250)
        self.assertIsNone(b["retained_coc"])
        self.assertTrue(b["passes"])
        self.assertEqual(c["pursuit_id"],b["id"])
        self.assertFalse(b["publication_allowed"])
