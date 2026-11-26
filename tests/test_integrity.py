import copy
import json
import tempfile
import unittest
from pathlib import Path
from test_pipeline import CONFIG,TODAY,prop,scenario
from validate_config import validate_config,validate_catalog
from analyze_deal import analyze
from refinance import refinance
from scan_market import scan
from run import run

CATALOG=json.loads((Path(__file__).resolve().parents[1]/"rehab_rates.json").read_text())

class IntegrityTests(unittest.TestCase):
    def test_catalog_link_integrity(self):
        validate_catalog(CATALOG)
        bad=copy.deepcopy(CATALOG)
        bad["rates"][0]["contractor_id"]="not-a-contractor"
        with self.assertRaises(ValueError):
            validate_catalog(bad)

    def test_duplicate_rate_id_rejected(self):
        bad=copy.deepcopy(CATALOG)
        bad["rates"].append(bad["rates"][0].copy())
        with self.assertRaises(ValueError):
            validate_catalog(bad)

    def test_incompatible_default_rejected(self):
        bad=copy.deepcopy(CATALOG)
        bad["tasks"][0]["default_rate_id"]="joe_lvp_installed"
        with self.assertRaises(ValueError):
            validate_catalog(bad)

    def test_config_invalid_share_rejected(self):
        with self.assertRaises(ValueError):
            validate_config(CONFIG|{"owner_share":1.1})

    def test_two_lender_products_are_not_same_funding(self):
        p=prop()
        worse=scenario(annual_interest_rate=.09)
        best=scenario(annual_interest_rate=.06,price=115000,loan_amount=92000)
        ask_match=scenario(annual_interest_rate=.06)
        from scenarios import shortlist
        cases=[analyze(p,s,CONFIG) for s in (worse,best,ask_match)]
        # Select the cheaper rate at asking price, never the 9% product.
        pick=shortlist([{"property":p,"status":"candidate","scenarios":cases}],CONFIG)[0]
        self.assertEqual(pick["asking_price_scenario"]["annual_interest_rate"],.06)

    def test_tiny_interest_rate_is_stable(self):
        r=analyze(prop(),scenario(annual_interest_rate=1e-20),CONFIG)
        self.assertAlmostEqual(r["monthly_debt"],96000/360,places=2)

    def test_explicit_sober_living_capacity_and_terms(self):
        p=prop(city="Detroit",zip="48221",legal_paying_residents=10,legal_capacity_source="test occupancy evidence")
        s=scenario(operator_model="sober_living_explicit",paying_residents=10,resident_rate=750,operator_share=.4,operator_terms_source="test operator quote")
        r=analyze(p,s,CONFIG)
        self.assertEqual(r["owner_rent"],3000)
        self.assertEqual(r["paying_residents"],10)
        self.assertFalse(r["buy_ready"])

    def test_sober_living_never_infers_density(self):
        p=prop(city="Detroit",zip="48221")
        s=scenario(operator_model="sober_living_explicit",paying_residents=10,resident_rate=750,operator_share=.4,operator_terms_source="test operator quote")
        self.assertEqual(analyze(p,s,CONFIG)["reason"],"sober_living_capacity_unverified")

class RefinanceTests(unittest.TestCase):
    def setUp(self):
        self.acq=dict(price=80000,rehab=20000,closing_costs=4000,holding_costs=2000,other_upfront=0,
                      bridge_purchase_draw=64000,bridge_rehab_draw=20000,bridge_payoff=85000,bridge_interest_paid=3000)
        self.exit=dict(arv=150000,ltv=.75,annual_interest_rate=.07,loan_term_years=30,minimum_loan=75000,
                       refinance_closing_costs=4000,monthly_owner_rent=2400,monthly_taxes=250,monthly_insurance=150,
                       monthly_other_costs=0,required_dscr=1.2,monthly_qualifying_rent=2000,
                       arv_source="test appraisal",lender="test lender",terms_source="test terms",rent_source="test quote")

    def test_refi_net_recovery(self):
        r=refinance(self.acq,self.exit,CONFIG)
        self.assertEqual(r["cash_before_refinance"],25000)
        self.assertEqual(r["net_refinance_proceeds"],23500)
        self.assertEqual(r["cash_left_in_deal"],1500)
        self.assertGreater(r["net_monthly_cash_flow"],1000)
        self.assertFalse(r["buy_ready"])

    def test_zero_or_negative_capital_is_not_infinite_coc(self):
        r=refinance(self.acq,self.exit|{"arv":160000},CONFIG)
        self.assertTrue(r["cash_recovered"])
        self.assertIsNone(r["cash_on_cash"])

    def test_unverified_arv_blocked(self):
        self.assertEqual(refinance(self.acq,self.exit|{"arv_source":None},CONFIG)["status"],"incomplete")

    def test_lender_minimum(self):
        self.assertEqual(refinance(self.acq,self.exit|{"arv":80000},CONFIG)["reason"],"loan_below_lender_minimum")

    def test_dscr_failure(self):
        self.assertEqual(refinance(self.acq,self.exit|{"monthly_qualifying_rent":500},CONFIG)["reason"],"dscr_below_lender_requirement")

class QuotaTests(unittest.TestCase):
    def test_budget_persists_even_if_request_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"quota.json"
            path.write_text(json.dumps({"billing_cycle":"fixture","remaining_calls":2}))
            def fail(*args,**kwargs): raise TimeoutError()
            r=scan(["Warren"],path,"fixture",1,fetch=fail)
            self.assertEqual(r["attempted_calls"],1)
            self.assertEqual(json.loads(path.read_text())["remaining_calls"],1)
            self.assertFalse(r["complete"])

    def test_pagination_bounded_and_no_false_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"quota.json"
            path.write_text(json.dumps({"billing_cycle":"fixture","remaining_calls":1}))
            calls=[]
            def fetch(city,**kw):
                calls.append(kw)
                return {"properties":[prop()],"total_count":2,"has_more":True}
            r=scan(["Warren","Detroit"],path,"fixture",2,fetch=fetch)
            self.assertEqual(len(calls),1)
            self.assertFalse(r["complete"])
            self.assertEqual(r["remaining_calls"],0)

    def test_wrong_cycle_does_not_call_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"quota.json"
            path.write_text(json.dumps({"billing_cycle":"old","remaining_calls":1}))
            with self.assertRaises(ValueError):
                scan(["Warren"],path,"new",1,fetch=lambda *a,**k:self.fail("unexpected request"))
