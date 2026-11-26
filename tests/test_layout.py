import unittest
from analyze_layout import review_layout, evaluate_conversion
from test_pipeline import CONFIG, TODAY, prop, scenario
from run import run

def layout(**kw):
    return prop(bedrooms=4, legal_paying_beds=4, bathrooms=1, square_feet=1800) | kw

def proposal(**kw):
    return dict(added_bedrooms=1, location="Existing bonus room",
                evidence_refs=["floorplan-example"], incremental_rehab=5000,
                cost_source="illustrative contractor estimate", incremental_monthly_costs=0) | kw

class LayoutTests(unittest.TestCase):
    def test_three_one_not_flagged(self):
        self.assertFalse(review_layout(layout(bedrooms=3),CONFIG)["bathroom_review"])

    def test_four_one_flagged_not_excluded(self):
        p=layout()
        self.assertTrue(review_layout(p,CONFIG)["bathroom_review"])
        r=run({"properties":[p]},CONFIG,TODAY)["rows"][0]
        self.assertEqual(r["status"],"candidate")

    def test_four_two_preferred(self):
        self.assertFalse(review_layout(layout(bathrooms=2),CONFIG)["bathroom_review"])

    def test_description_cues_not_verified_capacity(self):
        r=review_layout(layout(description="Includes a bonus room and finished attic"),CONFIG)
        self.assertEqual(r["description_cues"],["bonus room","finished attic"])
        self.assertFalse(r["media_inspected_by_this_script"])

    def test_no_image_review_claim(self):
        r=review_layout(layout(photo_refs=["photo1","photo2"],floorplan_refs=["plan1"]),CONFIG)
        self.assertTrue(r["floorplan_available"])
        self.assertEqual(r["photos_available"],2)
        self.assertFalse(r["media_inspected_by_this_script"])

    def test_add_bedroom_economics(self):
        p=layout()
        r=evaluate_conversion(p,scenario(),proposal(),CONFIG)
        self.assertEqual(r["before"]["owner_rent"],2400)
        self.assertEqual(r["after"]["owner_rent"],3000)
        self.assertEqual(r["cash_flow_change"],540)
        self.assertEqual(r["after"]["cash_invested"]-r["before"]["cash_invested"],5000)
        self.assertEqual(r["after"]["bed_basis"],"estimated_capacity_unverified")
        self.assertFalse(r["buy_ready"])
        self.assertEqual(p["bedrooms"],4)

    def test_bath_does_not_invent_rent(self):
        r=evaluate_conversion(layout(),scenario(),proposal(added_bedrooms=0,added_full_bathrooms=1),CONFIG)
        self.assertEqual(r["owner_rent_change"],0)
        self.assertEqual(r["cash_flow_change"],0)
        self.assertLess(r["coc_change"],0)

    def test_bath_with_sourced_operator_increase(self):
        r=evaluate_conversion(layout(),scenario(),proposal(added_bedrooms=0,added_full_bathrooms=1,
                              proposed_fixed_owner_rent=2600,rent_source="illustrative operator quote"),CONFIG)
        self.assertEqual(r["owner_rent_change"],200)
        self.assertEqual(r["cash_flow_change"],180)

    def test_no_evidence_no_conversion(self):
        r=evaluate_conversion(layout(),scenario(),proposal(evidence_refs=[]),CONFIG)
        self.assertEqual(r["status"],"needs_evidence")

    def test_no_cost_no_conversion(self):
        r=evaluate_conversion(layout(),scenario(),proposal(incremental_rehab=None),CONFIG)
        self.assertEqual(r["status"],"needs_evidence")

    def test_fixed_rent_not_automatically_increased(self):
        r=evaluate_conversion(layout(),scenario(fixed_owner_rent=2400,rent_source="illustrative lease"),proposal(),CONFIG)
        self.assertEqual(r["owner_rent_change"],0)

    def test_pipeline_separates_projected_layout(self):
        p=layout(scenarios=[scenario()],layout_proposals=[proposal(baseline_scenario_index=0)])
        row=run({"properties":[p]},CONFIG,TODAY)["rows"][0]
        self.assertEqual(row["scenarios"][0]["owner_rent"],2400)
        self.assertEqual(row["layout_scenarios"][0]["after"]["owner_rent"],3000)
        self.assertEqual(row["layout_scenarios"][0]["status"],"conditional_layout_review")
