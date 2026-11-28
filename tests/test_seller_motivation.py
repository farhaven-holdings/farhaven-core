import unittest
import json
from datetime import date
from pathlib import Path
from seller_motivation import query_plan, assess_motivation, rank_key, in_discovery_box

CONFIG=json.loads((Path(__file__).resolve().parents[1]/"config.json").read_text())

class SellerMotivationTests(unittest.TestCase):
    def property(self, **kwargs):
        return dict(address="7503 Orchard Ave", city="Warren", state="MI", zip="48091",
                    property_type="Single Family", bedrooms=3, asking_price=89000,
                    source_url="https://www.zillow.com/homedetails/example", checked_on="2026-11-28", **kwargs)
    def test_keyword_plan_independent_and_all_markets(self):
        plan=query_plan(CONFIG)
        words=[p["arguments"]["request"]["propertyFiltersRequest"].get("keywords") for p in plan]
        self.assertEqual([w for w in words if w],CONFIG["seller_motivation"]["keywords"])
        self.assertTrue(all(p["arguments"]["request"]["propertyFiltersRequest"]["salePrice"]["min"]==10000 for p in plan))
    def test_orchard_expanded_and_auction_rejected(self):
        p=self.property()
        self.assertTrue(in_discovery_box(p,CONFIG))
        self.assertFalse(in_discovery_box(dict(p,asking_price=1000),CONFIG))
        self.assertFalse(in_discovery_box(dict(p,asking_price=115000),CONFIG))
    def test_motivation_not_accepted_terms(self):
        p=self.property(description="Motivated seller. Land contract offered. Price reduced.",days_on_market=120)
        result=assess_motivation(p,CONFIG)
        self.assertEqual(result["rank_bonus"],.02)
        self.assertNotIn("negotiation_evidence",p)
        self.assertEqual(rank_key((False,True,.25,1000),result),(False,True,.25,1000))
        self.assertEqual(rank_key((True,False,.25,1000),result),(True,False,.25,1000))
        self.assertAlmostEqual(rank_key((True,True,.25,1000),result)[2],.27)
    def test_negated_and_unsourced_no_bonus(self):
        self.assertEqual(assess_motivation(self.property(description="No seller financing. Not motivated."),CONFIG)["rank_bonus"],0)
        self.assertEqual(assess_motivation(dict(self.property(description="Motivated"),source_url=None),CONFIG)["rank_bonus"],0)
    def test_generic_match_does_not_count(self):
        self.assertEqual(assess_motivation(self.property(),CONFIG)["rank_bonus"],0)
    def test_price_history(self):
        p=self.property(price_history=[{"date":"2026-10-01","price":125000,"source_url":"https://example.com"},
                {"date":"2026-11-01","price":110000,"source_url":"https://example.com"},
                {"date":"2026-11-25","price":89000,"source_url":"https://example.com"}])
        self.assertEqual(assess_motivation(p,CONFIG)["rank_bonus"],.01)

if __name__=="__main__":
    unittest.main()
