"""Bounded, resumable local market discovery. No automatic retries."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
from rentcast import fetch_page

def write_atomic(path, value):
    path = Path(path)
    temp = path.with_name(path.name+".tmp")
    temp.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n")
    os.replace(temp,path)

def scan(cities, ledger_path, cycle, max_calls, fetch=fetch_page):
    """Ledger lives on persistent storage; record a call BEFORE attempting it.
    One process at a time; a crashed process leaves a lock requiring inspection.
    """
    ledger_path=Path(ledger_path)
    if type(max_calls) is not int or not 1<=max_calls<=50:
        raise ValueError("Explicit run budget of 1–50 required")
    if not cities or any(not isinstance(c,str) or not c.strip() for c in cities):
        raise ValueError("At least one city required")
    if len({c.strip().casefold() for c in cities})!=len(cities):
        raise ValueError("Duplicate cities")
    lock=ledger_path.with_name(ledger_path.name+".lock")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        ledger=json.loads(ledger_path.read_text())
        remaining=ledger.get("remaining_calls")
        if ledger.get("billing_cycle")!=cycle or type(remaining) is not int or not 0<=remaining<=50:
            raise ValueError("Ledger cycle/budget not verified")
        records,coverage=[],[]
        attempts=0
        for city in cities:
            offset=0
            status="budget_exhausted"
            total=None
            count=0
            while remaining and attempts<max_calls:
                remaining-=1
                attempts+=1
                ledger["remaining_calls"]=remaining
                ledger["attempted_calls"]=ledger.get("attempted_calls",0)+1
                write_atomic(ledger_path,ledger)
                try:
                    page=fetch(city,remaining_calls=remaining+1,offset=offset,limit=500)
                except Exception as exc:
                    # Provider request may have consumed quota; never refund blindly.
                    status="request_failed:"+type(exc).__name__
                    break
                rows=page["properties"]
                total=page["total_count"]
                records.extend(rows)
                count+=len(rows)
                if not page["has_more"]:
                    status="provider_complete"
                    break
                if not rows:
                    status="inconsistent_pagination"
                    break
                offset+=len(rows)
            coverage.append({"city":city,"returned":count,"reported_total":total,"status":status})
        return {"properties":records,"coverage":coverage,"attempted_calls":attempts,
                "remaining_calls":remaining,"billing_cycle":cycle,
                "complete":all(x["status"]=="provider_complete" for x in coverage)}
    finally:
        os.close(fd)
        lock.unlink()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--city",action="append",required=True)
    parser.add_argument("--ledger",type=Path,required=True)
    parser.add_argument("--cycle",required=True,help="Actual provider billing-cycle identifier")
    parser.add_argument("--max-calls",type=int,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    output=scan(args.city,args.ledger,args.cycle,args.max_calls)
    write_atomic(args.output,output)
    print(json.dumps({k:v for k,v in output.items() if k!="properties"}))
