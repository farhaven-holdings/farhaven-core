"""2026-11-26 external smoke-test feedback: fixtures, not live listing assertions."""
import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from test_publication import listing,STAMP
from analyze_deal import analyze
from execution_risk import assess,stress
from run import run
from publication import plan

class ExternalFeedback(unittest.TestCase):
    def test_forest_gut_is_retained_not_promoted(self):
        p=prop(address="505 Forest St",city="Wyandotte",zip="48192",asking_price=189900,
               description="Gutted to the studs. Full reconstruction required.",square_feet=1900)
        r=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)
        x=r["candidate_ledger"][0]
        self.assertEqual(x["stage"],"execution_risk_review")
        self.assertGreater(x["best_scenario"]["rehab"],10000)
        self.assertFalse(r["screening_shortlist"])
        self.assertEqual(len(r["candidate_ledger"]),1)

    def test_cruse_stoepel_and_cornell(self):
        for description,block in [
            ("Major structural repairs and redevelopment","major_rehab_scope_and_funding_review"),
            ("Needs extensive renovations","major_rehab_scope_and_funding_review"),
            ("Auction, cash only, no inspection contingencies","auction_or_restricted_funding_review")]:
            with self.subTest(description=description):
                p=listing(description=description)
                r=run({"properties":[p]},CONFIG,TODAY)
                self.assertFalse(r["shortlist"])
                report=plan(r,CONFIG,STAMP,{})
                self.assertFalse(report["publish_best"])
                self.assertIn(block,report["quarantine"][0]["blockers"])

    def test_toepfer_counts_only_non_suspect_rooms_until_verified(self):
        p=prop(address="17410 Toepfer Dr",city="Eastpointe",zip="48021",
               bedrooms=5,legal_paying_beds=None,estimated_paying_beds=5,
               description="Two basement bedrooms")
        r=run({"properties":[p]},CONFIG,TODAY)
        x=r["candidate_ledger"][0]
        self.assertEqual(x["best_scenario"]["paying_residents"],3)
        self.assertEqual(x["best_scenario"]["owner_rent"],1800)
        self.assertFalse(r["screening_shortlist"])
        self.assertFalse(assess({**p,"legal_paying_beds":5,"legal_capacity_source":"inspection evidence"},CONFIG)["promotion_blockers"])

    def test_cooper_lincoln_wiegand_reserve_and_cash_stress(self):
        for city,beds,rent,loss in [("Taylor",4,3200,720),("Wyandotte",5,4000,720),("Center Line",5,3000,540)]:
            with self.subTest(city=city):
                p=prop(city=city,bedrooms=beds,legal_paying_beds=beds)
                s=analyze(p,scenario(),CONFIG)
                self.assertEqual(s["owner_rent"],rent)
                v=stress(s,CONFIG,{"rehab_high":25000})
                self.assertAlmostEqual(s["net_monthly_cash_flow"]-v["one_fewer_resident_cf"],loss,places=2)
                self.assertAlmostEqual(v["high_rehab_cash"],s["cash_invested"]+15000,places=2)
                self.assertAlmostEqual(v["high_rehab_coc"],s["net_monthly_cash_flow"]*12/v["high_rehab_cash"],places=5)

    def test_unknown_condition_kept_and_not_promoted_on_heuristic(self):
        p=listing(scenarios=[],description=None)
        r=run({"properties":[p],"run_auxiliary":False},CONFIG,TODAY)
        self.assertTrue(r["candidate_ledger"])
        self.assertEqual(r["candidate_ledger"][0]["execution_risk"]["condition"],"unknown")
        self.assertFalse(plan(r,CONFIG,STAMP,{})["publish_best"])
        self.assertEqual(assess(prop(square_feet=1000),CONFIG)["rehab_base"],10000)
        self.assertGreater(assess(prop(square_feet=3000),CONFIG)["rehab_base"],10000)

    def test_condition_signals_take_priority_over_marketing(self):
        self.assertEqual(assess(prop(description="Turnkey potential, gutted to studs"),CONFIG)["condition"],"major")
