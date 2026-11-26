"""Read-only canonical watchlist mapping; never overwrite owner decisions or formulas."""
import hashlib
from filter_deals import property_key
from publication import plan,instant
from datetime import timedelta

DEALS_HEADER=("Property ID","Address","City","Market","ZIP")
STATUS_HEADER=("My Live Status (Best tab)","My Persisted Status")
BEST_HEADER=("Property (open listing)","My Status","Scout Verdict","Operator","Beds","Asking","Target Price","Rehab (est.)","Best Funding","Cash Needed","NET / Mo (est.)","CoC (est.)","Rent Evidence","Next Move","Confidence","Property ID")
VALID_OWNER_STATUS={"New","Interested","Investigating","Offer Sent","Under Contract","Hold","Pass","Closed","Owned"}

def owner_snapshot(deals_identity,deals_status,best,read_at,scanned_at):
    read,scan=instant(read_at),instant(scanned_at)
    if not scan-timedelta(minutes=30)<=read<=scan:
        raise ValueError("Owner snapshot must be read within 30 minutes of scan")
    if not deals_identity or tuple(deals_identity[0])!=DEALS_HEADER or not deals_status or tuple(deals_status[0])!=STATUS_HEADER or not best or tuple(best[0])!=BEST_HEADER:
        raise ValueError("Watchlist schema changed; stop rather than guess columns")
    keys,ids,statuses={}, {},{}
    for i,row in enumerate(deals_identity[1:],1):
        if not any(row):
            continue
        if len(row)<5 or not row[0]:
            raise ValueError("Missing identity in canonical watchlist")
        key=property_key({"address":row[1],"city":row[2],"state":"MI","zip":str(row[4])})
        pid=str(row[0])
        if not key or key in keys or pid in ids:
            raise ValueError("Duplicate or invalid canonical property identity")
        keys[key]=pid;ids[pid]=key
        s=deals_status[i] if i<len(deals_status) else []
        status=s[1] if len(s)>1 and s[1] else "New"
        if status not in VALID_OWNER_STATUS:
            raise ValueError("Unrecognized persisted owner status")
        statuses[key]=status
    for row in best[1:]:
        if not any(row):
            continue
        if len(row)!=16 or row[15] not in ids or row[1] not in VALID_OWNER_STATUS:
            raise ValueError("Best tab identity or status does not match Deals")
        statuses[ids[row[15]]]=row[1]
    return keys,statuses

def sheet_preview(result,config,snapshot,scanned_at):
    keys,statuses=owner_snapshot(snapshot["deals_identity"],snapshot["deals_status"],snapshot["best"],
                                 snapshot["read_at"],scanned_at)
    report=plan(result,config,scanned_at,statuses)
    rows=[]
    for item in report["publish_best"]:
        s=item["scenario"];pid=keys.get(item["key"],"CORE-"+hashlib.sha256(item["key"].encode()).hexdigest()[:16].upper())
        adj=item["execution_adjusted"]
        next_action=item["next_action"]+f'; first-year adjusted CoC {adj["first_year_coc"]:.1%}; setup {adj["setup_months"]:g} mo (sensitivity)'
        label=item["address"].replace('"','""')
        url=item["listing_url"].replace('"','""')
        rows.append([f'=HYPERLINK("{url}","{label}")',item["owner_status"],
                     "PRELIMINARY — "+s["qualification"],s.get("operator_model","independent living"),
                     s.get("paying_beds"),item["asking_price"],s["price"],s["rehab"],s["funding"],
                     s["cash_invested"],s["net_monthly_cash_flow"],s["cash_on_cash"],s["rent_basis"],
                     next_action,item["confidence"],pid])
    report["best_preview"]=[list(BEST_HEADER),*rows]
    report["write_performed"]=False
    report["archive_preview"]=[{**item,"existing_id":keys.get(item["key"])} for item in report["archive"] if item["key"] in keys]
    report["note"]="Dry-run only. No deletion, reordering, publishing, emailing or sheet mutation."
    return report
