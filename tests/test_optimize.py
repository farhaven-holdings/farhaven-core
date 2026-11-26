import unittest
from test_pipeline import CONFIG, TODAY, prop, scenario
from run import run
from test_practical_layout import geometry

MANIFEST=[{"id":"plan","kind":"floorplan","source_url":"https://example.com/plan"},
          {"id":"photo","kind":"photo","source_url":"https://example.com/photo"}]
OBS=[{"media_id":m["id"],"basis":"direct_visual","observation":"synthetic test evidence"} for m in MANIFEST]
PROPOSAL={"location":"bonus room","evidence_refs":["plan"],"added_bedrooms":1,
          "incremental_rehab":5000,"cost_source":"test estimate",
          "incremental_monthly_costs":0,"baseline_scenario_index":0,
          "geometry":geometry("bedroom"),
          "practicality":{"resident_use":"fixture shared housing",
              "access_route":"existing hall","remaining_common_space":"separate living and dining",
              "remaining_bedrooms":"all existing rooms retained","dimensions_and_clearances":"fixture room measurements",
              "remaining_space_design":"retained rectangular living room and dining room remain usable",
              "construction_approach":"partition existing nonessential bonus room","alternatives_considered":"no change versus bonus room",
              "preserves_paying_rooms":True,"preserves_essential_common_space":True,"usable_resident_access":True}}
SCOPE=[{"name":"Paint rooms","quantity":3,"unit":"room","rate_id":"paint_room","evidence_refs":["photo"]}]

def test_property(**kwargs):
    return prop(bedrooms=4,legal_paying_beds=4,asking_price=120000,
                scenarios=[scenario(rehab=20000)],media_manifest=MANIFEST,media_observations=OBS,media_inventory_complete=True) | kwargs

class OptimizeTests(unittest.TestCase):
    def test_conversion_can_rescue_failed_baseline(self):
        p=test_property(layout_proposals=[PROPOSAL])
        out=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(out["rows"][0]["scenarios"][0]["qualification"],"failed")
        self.assertFalse(out["shortlist"])
        pick=out["improvement_queue"][0]["improvement"]
        self.assertEqual(pick["before"]["owner_rent"],2400)
        self.assertEqual(pick["after"]["owner_rent"],3000)
        self.assertTrue(pick["after"]["financial_thresholds_met"])
        self.assertFalse(pick["publication_allowed"])
        self.assertEqual(p["bedrooms"],4)

    def test_uninspected_plan_cannot_promote_conversion(self):
        p=test_property(layout_proposals=[PROPOSAL],media_observations=[])
        out=run({"properties":[p]},CONFIG,TODAY)
        self.assertFalse(out["improvement_queue"])

    def test_complete_scope_can_rescue_failed_baseline(self):
        p=test_property(rehab_scope=SCOPE,rehab_contingency_rate=.1,rent_ready_scope_complete=True)
        out=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(out["rows"][0]["scenarios"][0]["rehab"],20000)
        best=out["improvement_queue"][0]["improvement"]
        self.assertEqual(best["kind"],"supported_scope")
        self.assertEqual(best["case"],"downside")
        self.assertEqual(best["after"]["rehab"],660)
        self.assertFalse(best["publication_allowed"])

    def test_partial_scope_does_not_replace_rehab(self):
        p=test_property(rehab_scope=SCOPE,rehab_contingency_rate=.1)
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["improvement_queue"])

    def test_partial_gallery_does_not_replace_rehab(self):
        p=test_property(rehab_scope=SCOPE,rehab_contingency_rate=.1,
                        rent_ready_scope_complete=True,media_observations=OBS[1:])
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["improvement_queue"])

    def test_unknown_repair_price_does_not_replace_rehab(self):
        p=test_property(rehab_scope=SCOPE+[dict(SCOPE[0],rate_id="unknown")],
                        rehab_contingency_rate=.1,rent_ready_scope_complete=True)
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["improvement_queue"])

    def test_offmarket_no_optimization(self):
        p=test_property(status="off_market",layout_proposals=[PROPOSAL])
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["improvement_queue"])

    def test_large_house_enters_capacity_research_without_claiming_extra_bed(self):
        p=test_property(square_feet=1800)
        out=run({"properties":[p]},CONFIG,TODAY)
        pick=out["capacity_research_queue"][0]
        self.assertEqual(pick["scenario"]["owner_rent_if_extra_paying_room"],3000)
        self.assertGreater(pick["scenario"]["maximum_extra_cash_spend_at_target_coc"],5000)
        self.assertFalse(pick["publication_allowed"])
        self.assertFalse(out["improvement_queue"])
        self.assertFalse(out["shortlist"])

    def test_small_house_no_unsourced_capacity_research(self):
        p=test_property(square_feet=1000)
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["capacity_research_queue"])

    def test_description_can_trigger_capacity_research(self):
        p=test_property(square_feet=1000,description="Bonus room off the hall")
        self.assertTrue(run({"properties":[p]},CONFIG,TODAY)["capacity_research_queue"])

    def test_fixed_rent_no_speculative_increase(self):
        p=test_property(square_feet=1800,scenarios=[scenario(rehab=20000,
                 fixed_owner_rent=2400,rent_source="test master lease")])
        self.assertFalse(run({"properties":[p]},CONFIG,TODAY)["capacity_research_queue"])
