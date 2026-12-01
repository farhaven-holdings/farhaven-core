import json
import unittest
from datetime import date,datetime,timezone
from pathlib import Path
from section8_underwriting import screen,scan,pair
from section8_discovery import roots,request,accept,coverage
from filter_deals import property_key

POLICY=json.loads((Path(__file__).resolve().parents[1]/"config.json").read_text())["section8"]
DAY=date(2026,11,30)
NOW=datetime(2026,11,30,18,tzinfo=timezone.utc)
def property():
    return dict(address="123 Test St",city="Detroit",state="MI",zip="48235",property_type="Single Family",asking_price=20000,status="active",checked_on=DAY.isoformat(),source_url="https://example.com/test",status_evidence=[dict(source_type="broker",retrieval_method="live_listing_page",status="active",price=20000,url="https://example.com/test",checked_at="2026-11-30T17:00:00+00:00",event_at="2026-11-30T16:00:00+00:00")])
def evidence():
    e=dict(rent=1800,rehab=5000,annual_taxes=3000,annual_insurance=1200,monthly_other=25,closing_cost=1500,monthly_hold=400,arv=90000,refi_fee=3000,observed_on=DAY.isoformat(),lender=dict(minimum_loan=40000,maximum_loan=60000,minimum_value=70000,ltv=.75,rate=.075,term_years=30,dscr=1.2,seasoning_months=3,source="synthetic lender",eligible=True))
    for k in ("rent_source","rehab_source","tax_source","insurance_source","cost_source","arv_source"):e[k]="synthetic "+k
    for k in ("scope_verified","rent_verified","tax_verified","insurance_verified","legal_verified","title_verified","arv_verified"):e[k]=True
    return e

class Section8Tests(unittest.TestCase):
    def test_brrrr_downside_and_recovery(self):
        r=screen(property(),evidence(),POLICY,DAY,NOW)
        self.assertEqual(r["status"],"verified_model_pass")
        self.assertEqual(r["winner"]["strategy"],"cash_brrrr")
        s=r["winner"]["stress"]; a=r["winner"]["expected"]
        self.assertEqual(s["rehab"],10000)
        self.assertEqual(s["rent"],1620)
        self.assertGreaterEqual(s["net_cf"],150)
        self.assertLessEqual(s["retained"],10000)
        self.assertAlmostEqual(s["all_in"]-s["loan"],s["retained"])
        self.assertGreaterEqual(s["peak_cash"],s["cash_before_refi"])
        self.assertGreaterEqual(r["max_safe_offer"],20000)
        self.assertGreaterEqual(a["net_cf"],350)
        self.assertIn("all_cash",[x["strategy"] for x in r["alternatives"]])
    def test_missing_evidence_and_stale_status(self):
        self.assertEqual(screen(property(),None,POLICY,DAY,NOW)["status"],"needs_evidence")
        p=property();p["status_evidence"]=[]
        r=screen(p,evidence(),POLICY,DAY,NOW)
        self.assertNotEqual(r["status"],"verified_model_pass")
        self.assertIn("fresh_direct_availability_required",r["blockers"])
        e=evidence();e["lender"]["eligible"]=False
        self.assertNotEqual(screen(property(),e,POLICY,DAY,NOW)["status"],"verified_model_pass")
    def test_lower_appraisal_and_all_cash(self):
        e=evidence();e["arv"]=50000
        r=screen(property(),e,POLICY,DAY,NOW)
        self.assertFalse(any(x["pass"] for x in r["alternatives"] if x["strategy"]!="all_cash"))
        e=evidence();e.pop("lender")
        r=screen(property(),e,POLICY,DAY,NOW)
        self.assertNotEqual(r["status"],"verified_model_pass")
    def test_expensive_or_excluded(self):
        p=property();p["asking_price"]=120000
        r=screen(p,evidence(),POLICY,DAY,NOW)
        self.assertIsNone(r["winner"])
        self.assertLess(r["max_safe_offer"],p["asking_price"])
        self.assertEqual(r["negotiation_case"]["price"],r["max_safe_offer"])
        self.assertTrue(r["negotiation_case"]["pass"])
        self.assertIn(r["max_offer_strategy"],r["max_safe_offer_by_strategy"])
        p["owner_status"]="Pass"
        self.assertEqual(screen(p,evidence(),POLICY,DAY,NOW)["status"],"excluded")
    def test_modeled_pass_is_rankable_and_not_verified(self):
        p=property();e=evidence();e["rent_verified"]=False
        result=scan([p],{property_key(p):e},POLICY,DAY,NOW)
        self.assertEqual(result["records"][0]["status"],"modeled_pass_needs_proof")
        self.assertEqual(len(result["winners"]),1)
        p["status_evidence"]=[]
        self.assertFalse(scan([p],{property_key(p):e},POLICY,DAY,NOW)["winners"])
    def test_bridge_ceiling_recomputed(self):
        p=property();e=evidence();e["bridge"]=dict(purchase_ltv=.7,rehab_ltv=1,rate=.08,points=.01,fee=500,term_months=12,minimum_loan=10000,maximum_loan=100000,source="synthetic",eligible=False)
        r=screen(p,e,POLICY,DAY,NOW)
        offers=[o for o in r["offer_cases"] if o["strategy"]=="bridge_brrrr"]
        self.assertTrue(offers)
        self.assertTrue(offers[0]["pass"])
        self.assertFalse(pair(e,offers[0]["price"]+1,POLICY,e["lender"],offers[0]["target_loan"],e["bridge"])["pass"])
    def test_discovery_no_implicit_price_cap(self):
        q=roots(POLICY)[0]
        self.assertNotIn("salePrice",request(q,POLICY)["request"]["propertyFiltersRequest"])
        r=accept(q,{"results":[],"resultCounts":{"totalMatchingCount":100}},POLICY,DAY)
        self.assertEqual(r["status"],"split_required")
        self.assertIsNone(r["children"][1]["high"])
        self.assertFalse(coverage(POLICY,[r])["complete"])
        a=accept(q,{"results":[],"resultCounts":{"totalMatchingCount":0}},POLICY,DAY)
        self.assertIn(q["zip"],coverage(POLICY,[a])["complete_zips"])
        self.assertEqual(len(roots(POLICY)),11)
    def test_duplicate_conflict(self):
        p=property();q={**p,"asking_price":21000};key=property_key(p)
        r=scan([p,q,p],{key:evidence()},POLICY,DAY,NOW)
        self.assertEqual(len(r["records"]),1)
        self.assertFalse(r["winners"])
