import unittest
from analyze_layout import assess_practicality
from optimize_deal import improvement_queue
from test_pipeline import CONFIG

def geometry(kind="bathroom"):
    return {"units":"ft","measurement_source":"synthetic fixture","before":[[0,0,10,10]],"new_room":"new",
            "after":[{"name":"new","kind":kind,"rectangles":[[0,0,10,5]],"access":"shared hall"},
                     {"name":"remaining","kind":"living","rectangles":[[0,5,10,5]],"access":"living entry"}],
            "image_frame":{"x":.1,"y":.1,"width":.3,"height":.6}}

def bath(level,fit="acceptable",**kw):
    return {"added_full_bathrooms":1,"geometry":geometry(),"practicality":{
        "resident_use":"shared home","access_route":"shared corridor",
        "remaining_common_space":"living and dining retained","remaining_bedrooms":"four retained",
        "dimensions_and_clearances":"concept dimensions; verify actual clearances",
        "remaining_space_design":"rectangular retained living room, shared door access and seating; no leftover recess",
        "construction_approach":"partition near plumbing","alternatives_considered":"no change and other levels",
        "preserves_paying_rooms":True,"preserves_essential_common_space":True,"usable_resident_access":True,
        "shared_access":True,"level":level,"level_comparison":"two bedrooms each floor; compare both floors and no change",
        "resident_fit":fit,"fit_rationale":"balanced resident access" if fit=="preferred" else "usable but less convenient",**kw}}

class PracticalLayoutTests(unittest.TestCase):
    def test_upstairs_can_be_preferred_without_rejecting_downstairs(self):
        main=assess_practicality(bath("main_living_level"))
        upper=assess_practicality(bath("other_occupied_level","preferred"))
        self.assertEqual(main["status"],"conditional_practical_option")
        self.assertEqual(upper["status"],"conditional_practical_option")
        self.assertGreater(upper["preference"],main["preference"])
    def test_basement_not_accepted_just_for_plumbing(self):
        self.assertEqual(assess_practicality(bath("basement"))["status"],"research_only")
    def test_usable_basement_is_not_categorically_excluded(self):
        self.assertEqual(assess_practicality(bath("basement","preferred",finished_usable_route=True,operator_acceptance_source="fixture operator confirmation"))["status"],"conditional_practical_option")
    def test_no_lost_bedroom_or_common_space_without_modeling(self):
        for field in ("preserves_paying_rooms","preserves_essential_common_space","usable_resident_access","shared_access"):
            self.assertEqual(assess_practicality(bath("other_occupied_level",**{field:False}))["status"],"research_only")
    def test_requires_comparison(self):
        self.assertEqual(assess_practicality(bath("other_occupied_level",level_comparison=""))["status"],"research_only")
    def test_prospect_style_preferred_upstairs_survives_cheaper_main(self):
        def option(level,fit,coc):
            return {"kind":"layout_conversion","case":"conditional","added_full_bathrooms":1,
                    "practicality":assess_practicality(bath(level,fit)),
                    "after":{"qualification":"qualified","discount_required":0,"net_monthly_cash_flow":1200,"cash_on_cash":coc}}
        main=option("main_living_level","acceptable",.40)
        upper=option("other_occupied_level","preferred",.35)
        row={"status":"candidate","property":{"address":"fixture Prospect","city":"Warren","zip":"48089","asking_price":105000},
             "improvement_scenarios":[main,upper]}
        result=improvement_queue([row],CONFIG)[0]
        self.assertEqual(result["improvement"],upper)
        self.assertEqual(result["bathroom_alternatives"],[main,upper])
    def test_no_practicality_remains_research_only(self):
        self.assertEqual(assess_practicality({"added_full_bathrooms":1})["status"],"research_only")

    def test_good_design_does_not_require_digitized_geometry(self):
        proposal=bath("other_occupied_level","preferred")
        del proposal["geometry"]
        self.assertEqual(assess_practicality(proposal)["status"],"conditional_practical_option")

    def test_remaining_room_design_must_be_explained(self):
        proposal=bath("main_living_level",remaining_space_design="")
        self.assertEqual(assess_practicality(proposal)["reason"],"describe_resulting_room_shape_and_use")

    def test_optional_geometry_catches_unallocated_space(self):
        proposal=bath("main_living_level")
        proposal["geometry"]["after"][0]["rectangles"]=[[0,0,7,5]]
        self.assertEqual(assess_practicality(proposal)["reason"],"unallocated_residual_space")
