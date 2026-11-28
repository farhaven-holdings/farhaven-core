import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from run import run
from execution_risk import assess,rehab_tier,execution_adjusted,preference_key
from analyze_deal import analyze
from replay_smoke import replay
from publication import plan
from test_publication import STAMP,listing

class OwnerExecutionPreferenceTests(unittest.TestCase):
    def test_low_rehab_beats_higher_paper_return(self):
        ready=prop(address="123 Ready St",description="Move-in ready",square_feet=1100,scenarios=[scenario(rehab=1000)])
        work=prop(address="124 Work St",description="Needs work",square_feet=1800,scenarios=[scenario(rehab=18000,monthly_taxes=0,monthly_insurance=0)])
        r=run({"properties":[work,ready]},CONFIG,TODAY)
        self.assertEqual(r["candidate_ledger"][0]["address"],"123 Ready St")
        self.assertEqual(r["shortlist"][0]["address"],"123 Ready St")
        self.assertEqual(r["candidate_ledger"][0]["rehab_tier"],0)

    def test_modest_extra_work_does_not_erase_superior_returns(self):
        light=analyze(prop(city="Southfield",bedrooms=4,legal_paying_beds=4,asking_price=162000),scenario(price=162000,loan_amount=129600,rehab=8000,monthly_taxes=478.02,monthly_insurance=166.67,closing_costs=4860,holding_costs=2000,annual_interest_rate=.075),CONFIG)
        stronger=analyze(prop(city="Taylor",bedrooms=4,legal_paying_beds=4,asking_price=124900),scenario(price=124900,loan_amount=99920,rehab=10000,monthly_taxes=350,monthly_insurance=160,closing_costs=3747,holding_costs=2000,annual_interest_rate=.075),CONFIG)
        lr=assess(prop(description="Beautifully renovated"),CONFIG);ur=assess(prop(),CONFIG)
        self.assertTrue(light["financial_thresholds_met"] and stronger["financial_thresholds_met"])
        self.assertGreater(preference_key(stronger,ur,CONFIG),preference_key(light,lr,CONFIG))
        self.assertGreater(execution_adjusted(stronger,ur,CONFIG)["first_year_coc"],execution_adjusted(light,lr,CONFIG)["first_year_coc"])

    def test_carry_not_double_counted_and_delay_costs_cash(self):
        a=analyze(prop(),scenario(holding_costs=1000),CONFIG)
        risk=assess(prop(),CONFIG);x=execution_adjusted(a,risk,CONFIG)
        self.assertEqual(x["setup_months"],2)
        self.assertAlmostEqual(x["incremental_carry"],max(0,(a["monthly_debt"]+a["monthly_other_expenses"])*2-1000),places=2)
        self.assertAlmostEqual(x["adjusted_cash_at_risk"],a["cash_invested"]+x["additional_rehab_contingency"]+x["incremental_carry"],places=2)
        self.assertLess(x["first_year_coc"],a["cash_on_cash"])

    def test_unknown_not_rewarded_as_turnkey_even_with_zero_heuristic(self):
        p=prop()
        a=analyze(p,scenario(rehab=0),CONFIG)
        self.assertEqual(rehab_tier(assess(p,CONFIG),a,CONFIG),3)

    def test_full_gut_is_hard_pass_even_with_huge_apparent_return(self):
        p=listing(description="Down to the studs; full gut rehab")
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(r["candidate_ledger"][0]["disposition"],"PASS_FULL_GUT")
        self.assertIn("full_gut_owner_hard_pass",r["candidate_ledger"][0]["execution_risk"]["promotion_blockers"])
        self.assertFalse(r["shortlist"])
        self.assertFalse(plan(r,CONFIG,STAMP,{})["publish_best"])

    def test_test_best_is_separate_and_filled(self):
        r=replay()
        self.assertEqual(len(r["test_best_preview"]),2)  # One caretaker reduces historical research qualifiers.
        self.assertEqual(r["validated_counts"]["shortlisted"],0)
        self.assertTrue(all(not x["blocks"] for x in r["test_best_preview"]))
        self.assertNotIn("505 Forest St",[x["address"] for x in r["test_best_preview"]])
