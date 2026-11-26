import unittest
from unittest.mock import patch
from run import run
from test_pipeline import CONFIG,TODAY,prop

class CoreWorkflowTests(unittest.TestCase):
    def fixture(self):
        return [prop(address=a,city=c,zip=z,bedrooms=b,legal_paying_beds=None,estimated_paying_beds=b,bathrooms=ba,square_feet=s,asking_price=p)
            for a,c,z,b,ba,s,p in [
                ("14725 Agnes Ave","Eastpointe","48021",4,2,1395,114999),
                ("22454 Pleasant Ave","Eastpointe","48021",4,2,2082,139000),
                ("7594 Stephens Rd","Center Line","48015",4,2,1384,85000),
                ("7335 Wiegand Blvd","Center Line","48015",5,2,1838,174000),
                ("20777 Gentner St","Warren","48089",4,1,1061,115000),
                ("11289 Packard Ave","Warren","48089",4,1,1004,120000)]]
    def test_all_named_leads_persist_independent_of_shortlist(self):
        r=run({"properties":self.fixture(),"run_auxiliary":False},CONFIG,TODAY)
        self.assertEqual(len(r["candidate_ledger"]),6)
        self.assertEqual({x["address"] for x in r["candidate_ledger"]},{x["address"] for x in self.fixture()})
        self.assertTrue(all(x["best_scenario"] for x in r["candidate_ledger"]))
        self.assertEqual(next(x for x in r["candidate_ledger"] if x["address"]=="7594 Stephens Rd")["stage"],"financing_research")
    def test_aux_failure_cannot_change_core_ledger(self):
        p={"properties":self.fixture()}
        base=run({**p,"run_auxiliary":False},CONFIG,TODAY)
        with patch("run.review_media",side_effect=RuntimeError("gallery unavailable")):
            r=run(p,CONFIG,TODAY)
        self.assertEqual(base["candidate_ledger"],r["candidate_ledger"])
        self.assertEqual(len(r["auxiliary_errors"])>=6,True)
    def test_partial_search_reports_missing_markets(self):
        r=run({"properties":self.fixture(),"run_auxiliary":False,"source_coverage":[{"city":"Warren","status":"capped"}]},CONFIG,TODAY)
        self.assertIn("Eastpointe",r["coverage_report"]["missing_markets"])
        self.assertIn("Warren",r["coverage_report"]["incomplete_markets"])
        self.assertFalse(r["coverage_report"]["provider_coverage_complete"])
    def test_no_rows_is_valid_but_not_complete_market(self):
        r=run({"properties":[],"run_auxiliary":False},CONFIG,TODAY)
        self.assertEqual(r["candidate_ledger"],[])
        self.assertFalse(r["coverage_report"]["provider_coverage_complete"])
