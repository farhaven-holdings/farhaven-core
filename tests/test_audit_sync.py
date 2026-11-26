import unittest
from copy import deepcopy
from test_pipeline import CONFIG,TODAY,prop,scenario
from test_publication import STAMP,listing,snapshot
from recheck_backlog import LEAD_HEADER
from watchlist_sync import (plan_writes,batch_requests,verify_readback,verify_precondition,
                            DEALS_EXPECTED,DEALS_FORMULA_COLUMNS,BEST_FORMULA_COLUMNS,FINANCE_HEADER)
from watchlist_plan import BEST_HEADER
from analyze_deal import analyze
from audit_trail import fingerprint
from run import run

def full_snapshot():
    sn=snapshot()
    header=[""]*70
    for col,name in DEALS_EXPECTED.items(): header[col-1]=name
    header[:5]=sn["deals_identity"][0]
    old=[""]*70
    old[:5]=sn["deals_identity"][1]
    for c in DEALS_FORMULA_COLUMNS: old[c-1]='=IF(TRUE,0,"")'
    best=[""]*16
    for c in BEST_FORMULA_COLUMNS: best[c-1]='=IF(TRUE,0,"")'
    sn.update(deals_grid=[header,old],financing_values=[list(FINANCE_HEADER)]+[[""]*23 for _ in range(10)],
              best_formulas=[list(BEST_HEADER),best],complete_ranges=True,
              listing_status=[list(LEAD_HEADER),["Active","REVIEW"]])
    return sn

def make_result(sn):
    return run({"properties":[listing()],"watchlist_snapshot":sn,"scanned_at":STAMP},CONFIG,TODAY)

class AuditAndSyncTests(unittest.TestCase):
    def test_replay_exact_record(self):
        result=run({"properties":[prop(scenarios=[scenario()])]},CONFIG,TODAY)
        row=result["rows"][0]
        record=row["calculation_records"][0]
        self.assertEqual(record["results"],analyze(record["inputs"]["property"],record["inputs"]["scenario"],CONFIG))
        self.assertEqual(record["calculation_id"],fingerprint({k:v for k,v in record.items() if k!="calculation_id"}))
        self.assertEqual(record["calculation_id"],row["scenarios"][0]["calculation_id"])
        self.assertEqual(record,run({"properties":[prop(scenarios=[scenario()])]},CONFIG,TODAY)["rows"][0]["calculation_records"][0])

    def test_changed_input_changes_fingerprint(self):
        a=run({"properties":[prop(scenarios=[scenario()])]},CONFIG,TODAY)["rows"][0]["calculation_records"][0]
        b=run({"properties":[prop(scenarios=[scenario(monthly_insurance=101)])]},CONFIG,TODAY)["rows"][0]["calculation_records"][0]
        self.assertNotEqual(a["calculation_id"],b["calculation_id"])

    def test_screening_has_expense_provenance(self):
        p=prop(square_feet=1600)
        row=run({"properties":[p]},CONFIG,TODAY)["rows"][0]
        self.assertEqual(row["calculation_records"][0]["expense_basis"],row["expense_estimate"])
        self.assertIn("insurance_details",row["expense_estimate"])

    def test_plan_safe_writes_and_readback(self):
        sn=full_snapshot()
        result=make_result(sn)
        plan=plan_writes(result,CONFIG,sn,STAMP)
        self.assertTrue(plan["ready"],plan)
        req=batch_requests(plan,{"Deals":101,"BEST OPPORTUNITIES":106,"Financing Options":104},sn)
        self.assertTrue(req)
        self.assertTrue(all(u["column"] not in DEALS_FORMULA_COLUMNS for u in plan["updates"] if u["sheet"]=="Deals"))
        self.assertTrue(all(u["column"] in {2,16} for u in plan["updates"] if u["sheet"]=="BEST OPPORTUNITIES"))
        evidence=next(u["value"] for u in plan["updates"] if u["sheet"]=="Financing Options" and u["column"]==23)
        self.assertIn("Core "+CONFIG["version"],evidence)
        self.assertIn("Insurance:",evidence)
        e=plan["expected_best"][0]
        row=[""]*16;row[1]=e["status"];row[9]=e["cash"];row[10]=e["net_cf"];row[11]=e["coc"];row[15]=e["id"]
        self.assertTrue(verify_readback(plan,[list(BEST_HEADER),row]))
        row[10]+=1
        with self.assertRaises(ValueError): verify_readback(plan,[list(BEST_HEADER),row])

    def test_snapshot_change_blocks(self):
        sn=full_snapshot();plan=plan_writes(make_result(sn),CONFIG,sn,STAMP)
        changed=deepcopy(sn);changed["deals_status"][1][1]="Pass"
        with self.assertRaises(ValueError): verify_precondition(plan,changed)

    def test_record_tampering_blocks(self):
        sn=full_snapshot();result=make_result(sn)
        result["rows"][0]["calculation_records"][0]["inputs"]["scenario"]["monthly_insurance"]=1
        self.assertFalse(plan_writes(result,CONFIG,sn,STAMP)["ready"])

    def test_incomplete_backlog_stops_writes(self):
        sn=full_snapshot()
        result=run({"properties":[],"watchlist_snapshot":sn,"scanned_at":STAMP},CONFIG,TODAY)
        self.assertFalse(plan_writes(result,CONFIG,sn,STAMP)["ready"])
