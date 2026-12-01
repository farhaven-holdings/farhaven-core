import unittest
from copy import deepcopy
from test_pipeline import CONFIG,TODAY,prop
from test_publication import STAMP
from test_audit_sync import full_snapshot
from watchlist_sync import DEALS_FORMULA_COLUMNS,batch_requests
from candidate_sync import plan_candidate_writes,verify_candidate_readback
from run import run
from prepare_run import prepare

class CandidateSyncTests(unittest.TestCase):
    def snapshot(self):
        sn=full_snapshot()
        for i in range(12):
            row=[""]*70
            for c in DEALS_FORMULA_COLUMNS:row[c-1]='=IF(TRUE,0,"")'
            sn["deals_grid"].append(row)
        return sn

    def result(self):
        return run({"properties":[prop(address="7594 Stephens Rd",city="Center Line",zip="48015",asking_price=85000,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,bathrooms=2,square_feet=1384),prop(address="14725 Agnes Ave",city="Eastpointe",zip="48021",asking_price=114999,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,bathrooms=2,square_feet=1395),prop(address="22454 Pleasant Ave",city="Eastpointe",zip="48021",asking_price=139000,bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4,bathrooms=2,square_feet=2082)],"run_auxiliary":False},CONFIG,TODAY)

    def test_candidates_not_limited_to_shortlist(self):
        sn=self.snapshot()
        result=self.result()
        plan=plan_candidate_writes(result,CONFIG,sn,STAMP)
        self.assertTrue(plan["ready"],plan)
        self.assertEqual(len(plan["expected_candidates"]),3)
        self.assertTrue(all(x["modeled"] for x in plan["expected_candidates"]))
        self.assertTrue(all(u["sheet"]=="Deals" and u["column"] not in DEALS_FORMULA_COLUMNS for u in plan["updates"]))
        self.assertTrue(batch_requests(plan,{"Deals":101},sn))
        for u in plan["updates"]:
            sn["deals_grid"][u["row"]-1][u["column"]-1]=u["value"]
        for x in plan["expected_candidates"]:
            row=sn["deals_grid"][x["row"]-1]
            row[28],row[30],row[31]=x["cash"],x["cf"],x["coc"]
        self.assertTrue(verify_candidate_readback(plan,sn["deals_grid"]))

    def test_repeat_preserves_existing(self):
        sn=self.snapshot();r=self.result();p=plan_candidate_writes(r,CONFIG,sn,STAMP)
        for u in p["updates"]:sn["deals_grid"][u["row"]-1][u["column"]-1]=u["value"]
        sn["deals_identity"]=[x[:5] for x in sn["deals_grid"]]
        sn["deals_status"] += [["","New"]]*(len(sn["deals_grid"])-len(sn["deals_status"]))
        q=plan_candidate_writes(r,CONFIG,sn,STAMP)
        self.assertTrue(q["ready"],q)
        self.assertFalse(q["updates"])
        self.assertEqual(len(q["retained_existing"]),3)

    def test_prepare_core_only_and_ingest_first(self):
        sn=self.snapshot()
        r=prepare({"properties":[prop(address="123 New St",bedrooms=4,legal_paying_beds=None,estimated_paying_beds=4)],"watchlist_snapshot":sn,"scanned_at":STAMP},CONFIG,__import__("json").loads(__import__("pathlib").Path(__file__).resolve().parents[1].joinpath("rehab_rates.json").read_text()))
        self.assertTrue(r["candidate_write_plan"]["ready"])
        self.assertTrue(r["candidate_requests"])
        self.assertFalse(r["write_plan"]["ready"])
        self.assertFalse(r["result"]["layout_research_queue"])

    def test_capacity_beyond_legacy_500_and_template_protection(self):
        from watchlist_sync import free_deals_rows, linked_rent_formula
        sn=full_snapshot()
        header=sn["deals_grid"][0]+[""]*6
        header[73:76]=["Resident slots (before caretaker)","Live-in caretaker","Section 8 downside research (JSON)"]
        sn["deals_grid"][0]=header
        # Synthetic gap rows without formula templates must not be used.
        sn["deals_grid"].extend([[""]*76 for _ in range(1353)])
        for j in range(4):
            row=[""]*76
            for c in DEALS_FORMULA_COLUMNS|{9,50}:row[c-1]='=IF(TRUE,0,"")'
            row[74]=False
            sn["deals_grid"].append(row)
        sn["deals_grid"][1355][75]="protected research"
        self.assertEqual(free_deals_rows(sn["deals_grid"]),[1357,1358,1359])
        plan=plan_candidate_writes(self.result(),CONFIG,sn,STAMP)
        self.assertTrue(plan["ready"],plan)
        self.assertEqual([x["row"] for x in plan["expected_candidates"]],[1357,1358,1359])
        self.assertEqual(len([u for u in plan["updates"] if u["column"]==75 and u["value"] is True]),3)
        self.assertNotIn("$500",linked_rent_formula(4))
        self.assertIn("Deals!$A$2:$A",linked_rent_formula(4))
        self.assertTrue(batch_requests(plan,{"Deals":101},sn))
