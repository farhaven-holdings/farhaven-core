"""Generate test-only write plan from frozen native snapshot. Never writes directly."""
import json
from pathlib import Path
from datetime import date
from run import run
from end_to_end import make_snapshot, TEST_ID, SHEETS
from candidate_sync import plan_candidate_writes,plan_candidate_finance
from watchlist_sync import batch_requests

ROOT=Path(__file__).resolve().parent
STAMP="2026-11-26T16:30:00-05:00"

def prepare_test_replay():
    raw=json.loads((ROOT/"tests/fixtures/test_workbook_snapshot_2026-11-26.json").read_text())
    if raw["test_workbook_id"]!=TEST_ID:raise ValueError("Test-only workbook mismatch")
    fixture=json.loads((ROOT/"tests/fixtures/smoke_2026-11-26.json").read_text())
    cfg=json.loads((ROOT/"config.json").read_text())
    snapshot=make_snapshot(raw["deals"],raw["best"],raw["finance"],STAMP)
    # Replay the dated condition summaries, not new listing status or a live ask.
    props=[{**p,"evidence_observed_on":fixture["as_of"]} if p.get("condition_notes") else p for p in fixture["properties"]]
    result=run({"properties":props,"run_auxiliary":False},cfg,date.fromisoformat(fixture["as_of"]))
    plan=plan_candidate_writes(result,cfg,snapshot,STAMP)
    assert plan["ready"],plan
    plan_candidate_finance(plan,result,snapshot)
    assert all(x["existing"] for x in plan["expected_candidates"])
    assert not any(u["sheet"]=="BEST OPPORTUNITIES" or (u["sheet"]=="Deals" and u["column"] in {1,12,41,70}) for u in plan["updates"])
    assert len(plan["expected_candidates"])>0
    requests=batch_requests(plan,SHEETS,snapshot)
    by_key={x["key"]:x for x in result["candidate_ledger"]}
    return {"test_workbook_id":TEST_ID,"historical_replay":True,"live_apply_allowed":False,"plan":plan,"requests":requests,
            "refreshed":[{"address":by_key[e["key"]]["address"],"condition":by_key[e["key"]]["execution_risk"]["condition"],"stage":by_key[e["key"]]["stage"],"expected":e} for e in plan["expected_candidates"]]}

if __name__=="__main__":
    report=prepare_test_replay()
    print("TEST_SHEET_SUMMARY "+json.dumps({"id":report["test_workbook_id"],"refreshed":report["refreshed"],"requests":len(report["requests"]),"retained":len(report["plan"]["retained_existing"])},separators=(",",":")))
    # Individual records keep CI log lines small; consumer must verify entire frozen snapshot matches.
    for r in report["requests"]:print("TEST_SHEET_REQUEST "+json.dumps(r,separators=(",",":")))
    for e in report["plan"]["expected_finance"]:print("TEST_SHEET_FINANCE "+json.dumps(e,separators=(",",":")))
