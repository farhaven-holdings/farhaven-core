import unittest
from test_pipeline import CONFIG,TODAY,prop
from run import run

def gentner(**kw):
    return prop(address="20777 Gentner St",asking_price=115000,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,bathrooms=1,square_feet=1061)|kw

class LayoutTaskTests(unittest.TestCase):
    def test_qualified_four_one_requires_layout_research(self):
        r=run({"properties":[gentner()]},CONFIG,TODAY)
        self.assertTrue(r["screening_shortlist"])
        task=r["layout_research_queue"][0]
        self.assertTrue(task["bathroom_review_required"])
        self.assertEqual(task["status"],"search_listing_gallery_for_floorplan")
        self.assertIn("Second full bath",r["screening_shortlist"][0]["next_action"])
        self.assertFalse(task["annotation_verified"])
    def test_known_plan_is_not_inspected(self):
        r=run({"properties":[gentner(floorplan_refs=["broker plan"])]},CONFIG,TODAY)
        self.assertEqual(r["layout_research_queue"][0]["status"],"retrieve_known_floorplan")
    def test_materialized_plan_needs_visual_review(self):
        p=gentner(media_manifest=[{"id":"fp","kind":"floorplan","source_ref":"fixture"}])
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(r["layout_research_queue"][0]["status"],"inspect_materialized_plan")
    def test_observed_plan_without_proposal_needs_decision(self):
        p=gentner(media_manifest=[{"id":"fp","kind":"floorplan","source_ref":"fixture"}],
                  media_observations=[{"media_id":"fp","basis":"direct_visual","observation":"fixture plan"}])
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(r["layout_research_queue"][0]["status"],"develop_proposal_or_document_no_feasible_location")
    def test_two_baths_no_layout_task_without_cues(self):
        r=run({"properties":[gentner(bathrooms=2)]},CONFIG,TODAY)
        self.assertFalse(r["layout_research_queue"])
