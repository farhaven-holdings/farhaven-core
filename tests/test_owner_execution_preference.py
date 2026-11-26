import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from run import run
from execution_risk import assess,rehab_tier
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
        self.assertEqual(len(r["test_best_preview"]),5)
        self.assertEqual(r["validated_counts"]["shortlisted"],0)
        self.assertTrue(all(not x["blocks"] for x in r["test_best_preview"]))
        self.assertNotIn("505 Forest St",[x["address"] for x in r["test_best_preview"]])
