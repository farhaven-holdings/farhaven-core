import unittest
import json
from pathlib import Path
from datetime import date
from filter_deals import screen, filter_listings
from analyze_deal import analyze
from run import run

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config.json").read_text())
# Historical no-caretaker test scenarios explicitly retain their original assumption.
CONFIG["default_live_in_caretaker"] = False
TODAY = date(2026, 11, 26)

def prop(**kw):
    return dict(address="123 Test Ave", city="Warren", state="MI", zip="48089",
                bedrooms=5, legal_paying_beds=5, asking_price=120000,
                status="active", checked_on=TODAY.isoformat(),
                source_url="https://example.com/test", **{}) | kw

def scenario(**kw):
    return dict(price=120000, rehab=10000, closing_costs=4000, holding_costs=1000,
                other_upfront=0, monthly_taxes=250, monthly_insurance=100,
                monthly_other_costs=0, loan_amount=96000, annual_interest_rate=.07,
                loan_term_years=30, minimum_loan=75000, lender="test lender") | kw

class Regression(unittest.TestCase):
    def test_weigand(self):
        r = analyze(prop(), scenario(), CONFIG)
        self.assertEqual(r["owner_rent"], 3000)
        self.assertEqual(r["monthly_reserve"], 300)
        self.assertEqual(r["operator_gross"], 7500)

    def test_four_paying(self):
        self.assertEqual(analyze(prop(legal_paying_beds=4), scenario(), CONFIG)["owner_rent"], 2400)

    def test_agnes(self):
        r = screen(prop(city="Eastpointe", bedrooms=4, asking_price=114999), CONFIG, TODAY)
        self.assertEqual((r["status"], r["price_tier"]), ("candidate", "stretch"))

    def test_offmarket(self):
        self.assertEqual(screen(prop(status="off_market"), CONFIG, TODAY)["status"], "archived")

    def test_historical(self):
        self.assertEqual(screen(prop(status="Historical - Reverify"), CONFIG, TODAY)["status"], "review")

    def test_pending(self):
        self.assertEqual(screen(prop(status="pending"), CONFIG, TODAY)["status"], "pending")

    def test_stale(self):
        self.assertEqual(screen(prop(checked_on="2026-10-01"), CONFIG, TODAY)["status"], "review")

    def test_owner_pass(self):
        self.assertEqual(screen(prop(owner_status="Pass"), CONFIG, TODAY)["status"], "excluded")

    def test_conflict(self):
        r = filter_listings([prop(), prop(asking_price=100000)], CONFIG, TODAY)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["status"], "review")

    def test_duplicate(self):
        r = filter_listings([prop(), prop(address="123 Test Avenue")], CONFIG, TODAY)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["duplicate_count"], 1)

    def test_lender_min(self):
        r = analyze(prop(), scenario(loan_amount=30000), CONFIG)
        self.assertEqual(r["reason"], "loan_below_lender_minimum")

    def test_missing_insurance(self):
        self.assertEqual(analyze(prop(), scenario(monthly_insurance=None), CONFIG)["qualification"], "incomplete")

    def test_unknown_rooms(self):
        self.assertEqual(analyze(prop(legal_paying_beds=None), scenario(), CONFIG)["qualification"], "incomplete")

    def test_fixed_rent(self):
        r = analyze(prop(), scenario(fixed_owner_rent=2500, rent_source="operator quote"), CONFIG)
        self.assertEqual(r["owner_rent"], 2500)

    def test_config_change(self):
        r = analyze(prop(), scenario(), CONFIG | {"owner_share":.45})
        self.assertEqual(r["owner_rent"], 3375)

    def test_cash_flow_math(self):
        r = analyze(prop(), scenario(loan_amount=0), CONFIG)
        self.assertEqual(r["net_monthly_cash_flow"], 2350)
        self.assertEqual(r["cash_invested"], 135000)
        self.assertAlmostEqual(r["cash_on_cash"], 2350*12/135000, places=6)
        self.assertEqual(r["qualification"], "failed")

    def test_qualified(self):
        r = analyze(prop(), scenario(), CONFIG)
        self.assertEqual(r["qualification"], "qualified")
        self.assertFalse(r["buy_ready"])

    def test_proposed_offer(self):
        r = analyze(prop(), scenario(price=115000, negotiation_evidence="documented seller flexibility"), CONFIG)
        self.assertEqual(r["qualification"], "near_hit")
        self.assertEqual(r["price_status"], "proposed_not_accepted")

    def test_unconfirmed_bounded_offer_is_review_not_accepted(self):
        r = analyze(prop(), scenario(price=115000), CONFIG)
        self.assertEqual(r["qualification"], "negotiation_review")
        self.assertEqual(r["price_status"], "proposed_not_accepted")
        self.assertFalse(r["buy_ready"])

    def test_price_hints_not_rejection(self):
        self.assertEqual(screen(prop(asking_price=300000), CONFIG, TODAY)["status"], "candidate")

    def test_pipeline(self):
        r = run({"properties":[prop(scenarios=[scenario()]), prop(address="456 Test Ave", status="sold")]}, CONFIG, TODAY)
        self.assertEqual(r["discovery_counts"], {"candidate":1, "archived":1})
        self.assertEqual(r["qualification_counts"], {"qualified":1})


    def test_caretaker_default_toggle_and_quote(self):
        config = CONFIG | {"default_live_in_caretaker": True}
        on = analyze(prop(), scenario(), config)
        self.assertEqual((on["resident_slots"], on["paying_residents"], on["owner_rent"]), (5,4,2400))
        off = analyze(prop(occupancy_inputs={"capacity": None, "caretaker": False}), scenario(), config)
        self.assertEqual((off["paying_residents"],off["owner_rent"]), (5,3000))
        self.assertAlmostEqual(off["net_monthly_cash_flow"]-on["net_monthly_cash_flow"],540)
        fewer = analyze(prop(occupancy_inputs={"capacity":3,"caretaker":True}), scenario(), config)
        self.assertEqual((fewer["resident_slots"],fewer["paying_residents"],fewer["owner_rent"]),(3,2,1200))
        quote={"mode":"operator_quote","amount":2400,"paying":4,"source":"Operator feedback","updated_at":"2026-11-28T16:00:00Z"}
        for checked in (True,False):
            quoted=analyze(prop(owner_underwriting_inputs=quote,occupancy_inputs={"capacity":None,"caretaker":checked}),scenario(),config)
            self.assertEqual(quoted["owner_rent"],2400)
            self.assertEqual(quoted["paying_residents"],4 if checked else 5)
        self.assertEqual(analyze(prop(owner_underwriting_inputs=quote),scenario(),config)["paying_residents"],4)
