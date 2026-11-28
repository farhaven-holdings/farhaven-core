import unittest
from test_pipeline import prop, scenario, CONFIG, TODAY
from analyze_deal import analyze
from filter_deals import filter_listings, screen
from run import run
from scenarios import generate

def costs(**kw):
    return dict(rehab=15000, cash_closing_costs=3000, holding_costs=1000,
                other_upfront=0, monthly_taxes=300, monthly_insurance=180,
                monthly_other_costs=0) | kw

def financing(**kw):
    return dict(lender="illustrative lender", ltv=.8, minimum_loan=75000,
                annual_interest_rate=.075, loan_term_years=30, closing_costs=4000) | kw

class Extensions(unittest.TestCase):
    def test_fresh_offmarket_overrides_stale(self):
        rows = filter_listings([prop(checked_on="2026-10-01"), prop(status="off_market")], CONFIG, TODAY)
        self.assertEqual(rows[0]["status"], "archived")

    def test_fresh_price_overrides_stale(self):
        rows = filter_listings([prop(checked_on="2026-10-01"), prop(asking_price=110000)], CONFIG, TODAY)
        self.assertEqual(rows[0]["status"], "candidate")
        self.assertEqual(rows[0]["property"]["asking_price"], 110000)

    def test_yesterday_needs_recheck(self):
        self.assertEqual(screen(prop(checked_on="2026-11-25"), CONFIG, TODAY)["status"], "review")

    def test_occupancy_estimate_not_verified(self):
        r = analyze(prop(legal_paying_beds=None, estimated_paying_beds=5), scenario(), CONFIG)
        self.assertEqual(r["owner_rent"], 3000)
        self.assertEqual(r["bed_basis"], "estimated_capacity_unverified")
        self.assertFalse(r["buy_ready"])

    def test_near_target_at_asking(self):
        p = prop(asking_price=30000, bedrooms=3, legal_paying_beds=3)
        s = scenario(price=30000, rehab=0, closing_costs=0, holding_costs=0,
                     loan_amount=0, monthly_taxes=300, monthly_insurance=100,
                     fixed_owner_rent=1500, rent_source="illustrative quote")
        r = analyze(p, s, CONFIG)
        self.assertEqual(r["net_monthly_cash_flow"], 950)
        self.assertAlmostEqual(r["cash_on_cash"], .38)
        self.assertEqual(r["qualification"], "near_target")
        self.assertFalse(r["financial_thresholds_met"])

    def test_generate_cash_and_finance(self):
        p = prop(cost_estimates=costs(), financing_options=[financing()])
        options = generate(p, CONFIG)
        self.assertEqual(len(options), 42)
        self.assertEqual([s["price"] for s in options[::2]], list(range(120000,109999,-500)))
        self.assertEqual(options[1]["loan_amount"],96000)
        self.assertEqual(options[0]["closing_costs"],3000)
        self.assertEqual(options[1]["closing_costs"],4000)

    def test_agnes_near_hit_sensitivity(self):
        # Historical asking price, illustrative costs and lender terms, not a live analysis.
        p = prop(city="Eastpointe", address="14725 Agnes Ave", zip="48021",
                 asking_price=114999, bedrooms=4, legal_paying_beds=4,
                 cost_estimates=costs(), financing_options=[financing()],
                 negotiation_evidence="illustrative documented flexibility")
        out = run({"properties":[p]}, CONFIG, TODAY)
        self.assertEqual(len(out["shortlist"]),1)
        best = out["shortlist"][0]["scenario"]
        self.assertEqual(best["qualification"],"near_hit")
        self.assertEqual(best["owner_rent"],2400)
        self.assertEqual(best["price_status"],"proposed_not_accepted")
        self.assertLessEqual(p["asking_price"]-best["price"],10000)

    def test_no_evidence_discount_enters_investigation(self):
        p = prop(city="Eastpointe", asking_price=114999, bedrooms=4, legal_paying_beds=4,
                 cost_estimates=costs(), financing_options=[financing()])
        out = run({"properties":[p]}, CONFIG, TODAY)
        self.assertEqual(len(out["shortlist"]),1)
        pick = out["shortlist"][0]
        self.assertEqual(pick["scenario"]["qualification"],"negotiation_review")
        self.assertFalse(pick["scenario"]["seller_flexibility_evidence"])
        self.assertFalse(pick["scenario"]["buy_ready"])
        self.assertEqual(pick["asking_price_scenario"]["qualification"],"failed")
        self.assertFalse(pick["asking_price_scenario"]["financial_thresholds_met"])
        self.assertEqual(pick["highest_tested_qualifying_price"],pick["scenario"]["price"])
        self.assertEqual(pick["scenario"]["discount_required"],min(s["discount_required"] for s in out["rows"][0]["scenarios"] if s.get("financial_thresholds_met")))

    def test_missing_costs_explicit(self):
        r = run({"properties":[prop()]}, CONFIG, TODAY)["rows"][0]
        self.assertEqual(r["underwriting_status"], "missing_cost_or_financing_inputs")

    def test_predebt_yield_uses_noi(self):
        r = analyze(prop(), scenario(), CONFIG)
        self.assertAlmostEqual(r["pre_debt_noi_yield"], 2650*12/135000, places=6)
        self.assertAlmostEqual(r["pre_debt_yield_after_reserve"], 2350*12/135000, places=6)

    def test_pass_stays_out_of_shortlist(self):
        out = run({"properties":[prop(owner_status="Pass", scenarios=[scenario()])]}, CONFIG, TODAY)
        self.assertFalse(out["shortlist"])

    def test_one_property_one_pick(self):
        out = run({"properties":[prop(scenarios=[scenario(),scenario()])]}, CONFIG, TODAY)
        self.assertEqual(len(out["shortlist"]),1)

    def test_owner_interested_survives_refresh(self):
        rows = filter_listings([prop(checked_on="2026-10-01", owner_status="Interested"),prop()], CONFIG, TODAY)
        self.assertEqual(rows[0]["property"]["owner_status"],"Interested")

    def test_owner_closed_survives_refresh(self):
        rows = filter_listings([prop(checked_on="2026-10-01", owner_status="Closed"),prop()], CONFIG, TODAY)
        self.assertEqual(rows[0]["property"]["owner_status"],"Closed")
        self.assertEqual(rows[0]["status"],"excluded")

    def test_shortlist_maximum_preserves_all_candidates(self):
        records = [prop(address=f"{i} Test Ave",scenarios=[scenario()]) for i in range(1,8)]
        out = run({"properties":records}, CONFIG, TODAY)
        self.assertEqual(len(out["shortlist"]),5)
        self.assertEqual(len(out["rows"]),7)

    def test_cli_roundtrip(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            src, dest = Path(directory)/"input.json", Path(directory)/"result.json"
            src.write_text(json.dumps({"properties":[prop(scenarios=[scenario()])]}))
            subprocess.run([sys.executable,"run.py",str(src),"--as-of",TODAY.isoformat(),
                            "--output",str(dest)],check=True)
            result = json.loads(dest.read_text())
            self.assertEqual(result["shortlist"][0]["scenario"]["owner_rent"],2400)
            self.assertEqual(result["config_version"],CONFIG["version"])

    def test_discount_outside_budget_not_automatic_shortlist(self):
        r = analyze(prop(), scenario(price=109999), CONFIG)
        self.assertTrue(r["financial_thresholds_met"])
        self.assertEqual(r["qualification"],"conditional")
        self.assertEqual(r["discount_required"],10001)
        self.assertFalse(run({"properties":[prop(scenarios=[scenario(price=109999)])]},CONFIG,TODAY)["shortlist"])

    def test_unviable_at_max_discount_not_shortlisted(self):
        p = prop(bedrooms=3,legal_paying_beds=3,cost_estimates=costs(),financing_options=[financing()])
        out = run({"properties":[p]},CONFIG,TODAY)
        self.assertFalse(out["shortlist"])
        self.assertFalse(any(s.get("financial_thresholds_met") for s in out["rows"][0]["scenarios"]))

    def test_all_cash_discount_does_not_invent_cash_flow_gain(self):
        p = prop(asking_price=40000,bedrooms=3,legal_paying_beds=3,
                 cost_estimates=costs(rehab=0,monthly_taxes=250,monthly_insurance=100,
                                      fixed_owner_rent=1500,rent_source="illustrative quote"))
        out = run({"properties":[p]},CONFIG,TODAY)
        cases = out["rows"][0]["scenarios"]
        self.assertTrue(all(s["net_monthly_cash_flow"]==1000 for s in cases))
        self.assertGreater(cases[-1]["cash_on_cash"],cases[0]["cash_on_cash"])

    def test_rehab_not_a_rejection_if_economics_work(self):
        p = prop(asking_price=120000,bedrooms=5,legal_paying_beds=5)
        r = analyze(p,scenario(rehab=20000,loan_amount=96000),CONFIG)
        self.assertEqual(r["qualification"],"qualified")

    def test_asking_qualification_not_overridden_by_discount(self):
        p = prop(cost_estimates=costs(rehab=0),financing_options=[financing()])
        pick = run({"properties":[p]},CONFIG,TODAY)["shortlist"][0]
        self.assertEqual(pick["scenario"]["qualification"],"qualified")
        self.assertEqual(pick["scenario"]["discount_required"],0)

    def test_discount_can_close_cash_flow_gap(self):
        p = prop(bedrooms=4, legal_paying_beds=4,
                 cost_estimates=costs(rehab=5000,monthly_taxes=320,monthly_insurance=180),
                 financing_options=[financing()])
        out = run({"properties":[p]},CONFIG,TODAY)
        pick = out["shortlist"][0]
        self.assertLess(pick["asking_price_scenario"]["net_monthly_cash_flow"],1000)
        self.assertGreaterEqual(pick["scenario"]["net_monthly_cash_flow"],1000)
        self.assertGreater(pick["scenario"]["discount_required"],0)
        self.assertLessEqual(pick["scenario"]["discount_required"],10000)
        self.assertEqual(pick["scenario"]["qualification"],"negotiation_review")
        self.assertIsNotNone(pick["preferred_return_scenario"])
