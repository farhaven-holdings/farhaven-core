import unittest
from test_pipeline import CONFIG,TODAY,prop
from run import run

class FundingResearchTests(unittest.TestCase):
    def test_stephens_minimum_does_not_hide_opportunity(self):
        p=prop(address="7594 Stephens Rd",city="Center Line",zip="48015",asking_price=85000,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,square_feet=1384,bathrooms=2)
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertFalse(r["screening_shortlist"])
        q=r["funding_research_queue"][0]
        self.assertEqual(q["conditional_alternative"]["loan_gap"],7000)
        self.assertEqual(q["conditional_alternative"]["target_loan"],68000)
        self.assertGreater(q["cash_scenario"]["net_monthly_cash_flow"],1000)
        self.assertGreater(q["conditional_alternative"]["illustrative_scenario"]["cash_on_cash"],.30)
        self.assertFalse(q["publication_allowed"])
        self.assertFalse(q["buy_ready"])

    def test_ordinary_qualified_deal_not_duplicated(self):
        p=prop(address="20777 Gentner St",asking_price=115000,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,square_feet=1061)
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertTrue(r["screening_shortlist"])
        self.assertFalse(r["funding_research_queue"])

    def test_expensive_or_unknown_price_not_an_unverified_financing_lead(self):
        p=prop(asking_price=0)
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["funding_research_queue"])
