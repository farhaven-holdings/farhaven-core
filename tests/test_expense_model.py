import unittest
from test_pipeline import CONFIG,TODAY,prop
from expense_model import estimate_expenses
from preliminary_screen import screening_inputs
from scenarios import generate
from analyze_deal import analyze
from publication import arithmetic_ok

class ExpenseTests(unittest.TestCase):
    def test_detroit_tax_proxy_includes_admin(self):
        e=estimate_expenses(prop(city="Detroit",asking_price=100000),CONFIG)
        self.assertEqual(e["annual_tax_estimate"],4150.31)
        self.assertEqual(e["monthly_taxes"],345.86)
        self.assertEqual(e["annual_insurance_estimate"],1650)
        self.assertEqual(e["insurance_sample_count"],5)
    def test_exact_sev_and_school_district_override_price_proxy(self):
        p=prop(asking_price=100000,expense_evidence={"sev":60000,"sev_source":"assessor",
                "school_district":"Warren Consolidated","annual_flat_assessments":120,"assessments_source":"bill"})
        e=estimate_expenses(p,CONFIG)
        self.assertEqual(e["annual_tax_estimate"],4230.43)
    def test_actual_prospective_taxes_and_annual_insurance_override(self):
        p=prop(expense_evidence={"annual_post_transfer_tax":4800,"tax_source":"assessor",
               "annual_insurance":1800,"insurance_source":"annual quote"})
        e=estimate_expenses(p,CONFIG)
        self.assertEqual(e["monthly_taxes"],400)
        self.assertEqual(e["monthly_insurance"],150)
        self.assertEqual(e["downside_monthly_insurance"],187.5)
    def test_seller_bill_is_not_post_transfer_tax(self):
        p=prop(city="Detroit",asking_price=100000,seller_annual_tax=1000)
        self.assertEqual(estimate_expenses(p,CONFIG)["annual_tax_estimate"],4150.31)
    def test_thin_suburban_sample_falls_back_to_detroit(self):
        e=estimate_expenses(prop(city="Wyandotte"),CONFIG)
        self.assertEqual(e["annual_insurance_estimate"],1650)
        self.assertIn("fallback",e["insurance_basis"])
    def test_unsourced_expense_is_rejected(self):
        with self.assertRaises(ValueError):
            estimate_expenses(prop(expense_evidence={"annual_post_transfer_tax":0}),CONFIG)
    def test_negotiation_does_not_reduce_tax_or_insurance(self):
        p=screening_inputs(prop(),CONFIG)
        cases=generate(p,CONFIG)
        self.assertEqual(len({s["monthly_taxes"] for s in cases}),1)
        self.assertEqual(len({s["monthly_insurance"] for s in cases}),1)
        for case in cases:
            result=analyze(p,case,CONFIG)
            if "net_monthly_cash_flow" in result:
                self.assertTrue(arithmetic_ok(result,CONFIG))
                self.assertAlmostEqual(result["owner_rent"],3000)
    def test_reserve_components_match_existing_policy(self):
        self.assertAlmostEqual(sum(CONFIG["expense_model"]["master_lease_reserve_breakdown"].values()),CONFIG["reserve_rate"])
