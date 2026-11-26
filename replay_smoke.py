"""Offline 58-row historical replay: no provider, spreadsheet write, or alert."""
import json
import tempfile
from pathlib import Path
from datetime import date
from run import run
from end_to_end import run_validator
from execution_risk import stress
from collections import Counter

ROOT=Path(__file__).resolve().parent
def replay():
    fixture=json.loads((ROOT/"tests/fixtures/smoke_2026-11-26.json").read_text())
    config=json.loads((ROOT/"config.json").read_text())
    props=fixture["properties"]
    result=run({"properties":props,"run_auxiliary":False},config,date.fromisoformat(fixture["as_of"]))
    old={p["address"]:p["original"] for p in props}
    assert len(props)==len(result["candidate_ledger"])==58
    with tempfile.TemporaryDirectory() as directory:
        validated=run_validator(result,fixture["as_of"]+"T16:30:00-05:00",Path(directory),ROOT/"scripts/validate_watchlist.py")
    assert validated["approved"] and not validated["publish_best"] and not validated["publish_email"]
    out=[]
    for x in result["candidate_ledger"]:
        s=x.get("asking_price_scenario") or {}
        r=x["execution_risk"]
        out.append({"address":x["address"],"stage":x["stage"],"rank":x["rank"],"condition":r["condition"],"blocks":r["promotion_blockers"],
                    "old_rehab":old[x["address"]]["rehab"],"new_rehab":s.get("rehab"),
                    "old_rent":old[x["address"]]["owner_rent"],"new_rent":s.get("owner_rent"),
                    "cash":s.get("cash_invested"),"cf":s.get("net_monthly_cash_flow"),"coc":s.get("cash_on_cash"),
                    "disposition":x["disposition"],"rehab_tier":x["rehab_tier"],"id":old[x["address"]]["id"],
                    "execution_adjusted":x["execution_adjusted"],"downside":stress(s,config,r) if s else {}})
    preview=[x for x in out if x["stage"] in {"qualifies_at_ask","negotiation_review","near_target"} and not x["blocks"] and x["cash"] is not None][:config["shortlist_limit"]]
    return {"test_best_preview":preview,"historical_replay":True,"source":fixture["source"],"config":config["version"],"count":len(out),
            "stages":dict(Counter(x["stage"] for x in out)),"conditions":dict(Counter(x["condition"] for x in out)),
            "validated_counts":validated["counts"],"rows":out}
if __name__=="__main__":
    report=replay()
    print("REPLAY_SUMMARY "+json.dumps({k:v for k,v in report.items() if k!="rows"},sort_keys=True))
    for x in report["test_best_preview"]:print("TEST_BEST_PREVIEW "+json.dumps(x,separators=(",",":")))
    for x in report["rows"]:
        print("REPLAY_ROW "+json.dumps(x,separators=(",",":")))
