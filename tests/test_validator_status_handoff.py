import unittest
from datetime import datetime
from test_pipeline import CONFIG,TODAY,prop,scenario
from test_publication import STATUS,STAMP,snapshot,listing
from run import run
from end_to_end import validation_input
from scripts.validate_watchlist import validate,execution_adjustment
from execution_risk import execution_adjusted

class ValidatorStatusHandoffTests(unittest.TestCase):
    def test_discovered_is_not_verified_but_real_status_survives(self):
        p=listing(description="Move-in ready")
        r=run({"properties":[p],"watchlist_snapshot":snapshot(),"scanned_at":STAMP},CONFIG,TODAY)
        doc=validation_input(r,STAMP,snapshot())
        item=doc["properties"][0]
        self.assertEqual(item["id"],"old-id")
        self.assertEqual(item["owner_status"],"Interested")
        self.assertEqual(item["status_evidence"],[STATUS])
        report=validate(doc)
        self.assertEqual(len(report["publish_best"]),1)
        core=r["watchlist_preview"]["publish_best"][0]["execution_adjusted"]
        independent=report["publish_best"][0]["execution_adjusted"]
        self.assertAlmostEqual(core["first_year_coc"],independent["first_year_coc"],places=5)
        self.assertAlmostEqual(core["adjusted_cash_at_risk"],independent["adjusted_cash_at_risk"],places=1)
        item["status_evidence"]=[]
        self.assertFalse(validate(doc)["publish_best"])

    def test_conflicting_availability_and_price_are_not_publishable(self):
        r=run({"properties":[listing(description="Move-in ready")]},CONFIG,TODAY)
        d=validation_input(r,STAMP)
        item=d["properties"][0]
        for second in [dict(STATUS,status="off_market"),dict(STATUS,price=140000)]:
            item["status_evidence"]=[STATUS,second]
            self.assertFalse(validate(d)["publish_best"])

    def test_historical_search_replay_cannot_publish(self):
        r=run({"properties":[prop(availability_requires_verification=True,description="Move-in ready",scenarios=[scenario()])]},CONFIG,TODAY)
        self.assertFalse(validate(validation_input(r,STAMP))["publish_best"])
