import unittest
from test_pipeline import CONFIG, TODAY, prop, scenario
from preliminary_screen import screening_inputs
from rentcast import normalize
from run import run

class PreliminaryTests(unittest.TestCase):
    def test_proxy_inputs_are_explicit(self):
        p=prop(asking_price=120000,square_feet=1000)
        result=screening_inputs(p,CONFIG)
        self.assertEqual(result["cost_estimates"]["monthly_taxes"],368.66)
        self.assertEqual(result["cost_estimates"]["monthly_insurance"],137.5)
        self.assertEqual(result["financing_options"][0]["minimum_loan"],75000)
        self.assertIn("not actual",result["screening_assumptions"])
        self.assertNotIn("cost_estimates",p)

    def test_preliminary_never_enters_normal_shortlist(self):
        p=prop(availability_requires_verification=True)
        out=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(out["shortlist"],[])
        self.assertEqual(out["screening_candidate_count"],1)
        self.assertTrue(out["screening_shortlist"])
        pick=out["screening_shortlist"][0]
        self.assertFalse(pick["publication_allowed"])
        self.assertTrue(pick["availability_requires_verification"])
        self.assertEqual(pick["scenario"]["owner_rent"],3000)
        self.assertEqual(out["discovery_reasons"],{"provider_active_requires_verification":1})
        self.assertEqual(out["rows"][0]["scenarios"],[])

    def test_actual_inputs_not_overridden(self):
        out=run({"properties":[prop(scenarios=[scenario()])]},CONFIG,TODAY)
        self.assertEqual(out["screening_candidate_count"],0)
        self.assertTrue(out["shortlist"])

    def test_placeholder_auction_price_not_modeled(self):
        self.assertIsNone(screening_inputs(prop(asking_price=1000),CONFIG))

    def test_hoa_preserved(self):
        p=prop(hoa={"fee":150})
        self.assertEqual(screening_inputs(p,CONFIG)["cost_estimates"]["monthly_other_costs"],150)

    def test_normalization_type_alias_and_age(self):
        p=normalize({"id":"fixture","addressLine1":"123 Test Ave","city":"Warren","state":"MI",
                     "zipCode":"48089","bedrooms":5,"propertyType":"Single-Family",
                     "status":"Active","price":120000,"lastSeenDate":"2026-11-01T00:00:00Z"},TODAY)
        result=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(result["discovery_counts"],{"candidate":1})
        self.assertEqual(result["screening_shortlist"][0]["scenario"]["owner_rent"],3000)
        self.assertFalse(result["screening_shortlist"][0]["publication_allowed"])
