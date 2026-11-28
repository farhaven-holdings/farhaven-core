import unittest
import json
from owner_inputs import HEADER, parse, apply_snapshot
from analyze_deal import analyze
from test_pipeline import CONFIG, TODAY, prop, scenario
from run import run
from candidate_sync import owned_preliminary

def record(**kw):
    return {"v":1,"mode":"operator_quote","amount":2400,"paying":4,"source":"Owner-confirmed operator message","updated_at":"2026-11-28T15:00:00Z",**kw}

def snapshot(raw):
    h=[""]*73
    h[72]=HEADER
    r=[""]*73
    r[:5]=["P1","123 Test Ave","Warren","Warren","48089"]
    r[72]=raw
    return {"deals_grid":[h,r]}

class OwnerInputsTests(unittest.TestCase):
    def test_quote_wins_and_is_not_buy_ready(self):
        p=prop(owner_underwriting_inputs=record(amount=2600))
        a=analyze(p,scenario(),CONFIG)
        self.assertEqual(a["owner_rent"],2600)
        self.assertEqual(a["paying_residents"],4)
        self.assertEqual(a["owner_input_mode"],"operator_quote")
        self.assertFalse(a["buy_ready"])
        self.assertEqual(a["monthly_reserve"],260)

    def test_auto_reset_returns_to_40_percent_model(self):
        p=prop(owner_underwriting_inputs=record(mode="auto",amount=None,paying=4))
        a=analyze(p,scenario(fixed_owner_rent=1000,rent_source="old quote"),CONFIG)
        self.assertEqual(a["owner_rent"],2400)
        p["owner_underwriting_inputs"]["paying"]=None
        self.assertEqual(analyze(p,scenario(),CONFIG)["owner_rent"],3000)

    def test_snapshot_survives_fresh_listing_and_protects_manual_row(self):
        sn=snapshot(json.dumps(record()))
        p=apply_snapshot([prop()],sn)[0]
        self.assertEqual(p["owner_underwriting_inputs"]["amount"],2400)
        result=run({"properties":[prop(scenarios=[scenario()])],"owner_input_snapshot":sn,"run_auxiliary":False},CONFIG,TODAY)
        self.assertEqual(result["rows"][0]["scenarios"][0]["owner_rent"],2400)
        self.assertFalse(owned_preliminary(sn["deals_grid"][1],[],"CORE-P1",set()))

    def test_invalid_override_is_not_silently_ignored(self):
        for x in [record(amount=-1),record(source=""),record(paying=1.5),record(updated_at="2026-11-28"),record(mode="auto")]:
            with self.assertRaises(ValueError):
                parse(json.dumps(x))
        self.assertIsNone(parse(""))
        p=prop(owner_underwriting_inputs=record(paying=6))
        self.assertEqual(analyze(p,scenario(),CONFIG)["reason"],"owner_paying_capacity_needs_review")
