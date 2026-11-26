import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from enrich_listings import merge_evidence
from run import run

def evidence(**kw):
    return dict(address="123 Test Ave",city="Warren",state="MI",zip="48089",
                evidence_source="test connector",observed_on=TODAY.isoformat(),
                description="Bonus room off hall") | kw

class EnrichTests(unittest.TestCase):
    def test_joins_and_preserves_source_facts(self):
        p=prop(owner_status="Interested",cost_estimates={"rehab":123})
        r=merge_evidence([p],[evidence(asking_price=1,bedrooms=9,status="sold",
                                       owner_status="Pass",cost_estimates={"rehab":0})],TODAY)
        self.assertFalse(r["errors"])
        a=r["properties"][0]
        self.assertEqual(a["description"],"Bonus room off hall")
        self.assertEqual(a["asking_price"],p["asking_price"])
        self.assertEqual(a["bedrooms"],p["bedrooms"])
        self.assertEqual(a["status"],p["status"])
        self.assertEqual(a["owner_status"],"Interested")
        self.assertEqual(a["cost_estimates"],{"rehab":123})

    def test_conflict_blocks_enrichment(self):
        r=merge_evidence([prop(bathrooms=1)],[evidence(bathrooms=2)],TODAY)
        self.assertEqual(r["errors"][0]["reason"],"conflicting_facts")
        self.assertNotIn("description",r["properties"][0])

    def test_stale_evidence_not_merged(self):
        r=merge_evidence([prop()],[evidence(observed_on="2026-11-01")],TODAY)
        self.assertEqual(r["errors"][0]["reason"],"evidence_requires_current_review")
        self.assertNotIn("description",r["properties"][0])

    def test_duplicate_evidence_quarantined(self):
        r=merge_evidence([prop()],[evidence(),evidence(description="Different")],TODAY)
        self.assertEqual(r["errors"][0]["reason"],"duplicate_evidence_record")
        self.assertNotIn("description",r["properties"][0])

    def test_missing_identity_no_match(self):
        r=merge_evidence([prop()],[evidence(address="99 Other St")],TODAY)
        self.assertEqual(r["errors"][0]["reason"],"no_matching_listing")

    def test_pipeline_description_triggers_research(self):
        p=prop(bedrooms=4,legal_paying_beds=4,scenarios=[scenario(rehab=20000)])
        r=run({"properties":[p],"evidence":[evidence()]},CONFIG,TODAY)
        self.assertFalse(r["enrichment_errors"])
        self.assertTrue(r["capacity_research_queue"])
        self.assertFalse(r["shortlist"])
