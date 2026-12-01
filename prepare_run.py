"""One agent entry point for a read-only scan package; no connector writes or paid requests."""
import argparse
import json
from pathlib import Path
from datetime import date
from zoneinfo import ZoneInfo
from run import run
from watchlist_sync import plan_writes,batch_requests
from candidate_sync import plan_candidate_writes, plan_candidate_finance
from audit_trail import fingerprint
from publication import instant
from scan_market import write_atomic
from end_to_end import validation_input
from section8_sheet import plan as section8_plan

SHEET_IDS={"Deals":101,"BEST OPPORTUNITIES":106,"Financing Options":104}

def prepare(payload,config,catalog):
    if not isinstance(payload,dict) or "scanned_at" not in payload:
        raise ValueError("Scan requires offset-aware scanned_at")
    as_of=instant(payload["scanned_at"]).astimezone(ZoneInfo("America/Detroit")).date()
    # Core-only is the default. Enrichment can be run later without affecting discovery.
    result=run({**payload,"run_auxiliary":payload.get("run_auxiliary",False)},config,as_of,catalog)
    records={r["calculation_id"]:r for row in result["rows"] for r in row.get("calculation_records",[])}
    report={"scan_id":fingerprint({"payload":payload,"config":config,"catalog":catalog}),
            "as_of":as_of.isoformat(),"config_version":config["version"],"catalog_version":catalog["version"],
            "source_coverage":payload.get("source_coverage",[]),"calculation_records":list(records.values()),
            "result":result,"candidate_write_plan":{"ready":False,"reason":"complete_live_snapshot_required","updates":[]},"candidate_requests":[],"write_plan":{"ready":False,"reason":"complete_live_snapshot_required","updates":[]},"requests":[],
            "mode":"shadow_only","published":False,"email_sent":False}
    snapshot=payload.get("watchlist_snapshot")
    if snapshot and all(k in snapshot for k in ("deals_grid","financing_values","best_formulas","listing_status")):
        candidate_plan=plan_candidate_writes(result,config,snapshot,payload["scanned_at"])
        report["candidate_write_plan"]=candidate_plan
        if candidate_plan.get("ready"):
            # Stage financing and candidate data atomically; no stale recommended formula.
            plan_candidate_finance(candidate_plan,result,snapshot)
            report["candidate_requests"]=batch_requests(candidate_plan,SHEET_IDS,snapshot)
        if candidate_plan.get("ready") and not candidate_plan["updates"]:
            plan=plan_writes(result,config,snapshot,payload["scanned_at"])
            report["write_plan"]=plan
            if plan.get("ready"):
                report["requests"]=batch_requests(plan,SHEET_IDS,snapshot)
        else:
            report["write_plan"]={"ready":False,"reason":"apply_candidate_plan_and_refresh_snapshot_first" if candidate_plan.get("ready") else candidate_plan["reason"],"updates":[]}
    if "section8" in result:
        report["section8_write_plan"]=section8_plan(result["section8"],snapshot,payload["scanned_at"])
    report["validator_input"]=validation_input(result,payload["scanned_at"],snapshot if snapshot and all(k in snapshot for k in ("deals_identity","deals_status","best","read_at")) else None)
    report["note"]="Shadow package only. Candidate ingestion is independent of Best; apply candidate_requests and verify candidate readback before refreshing snapshot and preparing Best. Re-read native workbook, independently validate listing evidence and all publication rules, verify plan precondition and actual rendered readback before any production write or alert."
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--config",type=Path,default=Path(__file__).with_name("config.json"))
    parser.add_argument("--catalog",type=Path,default=Path(__file__).with_name("rehab_rates.json"))
    args=parser.parse_args()
    report=prepare(json.loads(args.input.read_text()),json.loads(args.config.read_text()),json.loads(args.catalog.read_text()))
    write_atomic(args.output,report)
    print(json.dumps({"scan_id":report["scan_id"],"mode":report["mode"],"calculation_count":len(report["calculation_records"]),
                      "discovery":report["result"]["discovery_counts"],"write_plan_ready":report["write_plan"]["ready"],"reason":report["write_plan"].get("reason"),"published":False}))

if __name__=="__main__":
    main()
