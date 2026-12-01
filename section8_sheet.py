"""Plan Section 8 research persistence in the existing Deals row, column BX.

No direct Sheets mutation, no Best publication and no email. A fresh owner
snapshot, matching ID and ask, and existing production acceptance gates are
required before an authorized caller may apply and verify these requests.
"""
import json
from filter_deals import property_key
from watchlist_plan import owner_snapshot
from watchlist_sync import digest, at

COLUMN=76
HEADER="Section 8 downside research (JSON)"

def plan(report,snapshot,scanned_at):
    def blocked(reason):
        return {"ready":False,"reason":reason,"requests":[],"expected":[],"unmapped":[]}
    if not snapshot or not snapshot.get("complete_ranges"):
        return blocked("complete_canonical_snapshot_required")
    grid=snapshot.get("deals_grid") or []
    if not grid or at(grid[0],COLUMN)!=HEADER:
        return blocked("canonical_deals_bx_header_missing")
    ids,owners=owner_snapshot(snapshot["deals_identity"],snapshot["deals_status"],snapshot["best"],snapshot["read_at"],scanned_at)
    if [r[:5] for r in grid[:len(snapshot["deals_identity"])]]!=snapshot["deals_identity"]:
        return blocked("canonical_identity_mismatch")
    rows={str(at(r,1)):i for i,r in enumerate(grid[1:],2) if at(r,1)}
    expected=[];requests=[];unmapped=[]
    for r in report["records"]:
        if r["status"]=="out_of_scope":continue
        key=r["property_key"];pid=ids.get(key)
        if pid is None:
            unmapped.append({"key":key,"reason":"canonical_candidate_ingestion_required"})
            continue
        if owners[key] in {"Pass","Closed","Owned"}:continue
        i=rows[pid]
        row=grid[i-1]
        if at(row,14)!=r["ask_basis"]:
            unmapped.append({"key":key,"reason":"current_canonical_ask_mismatch"})
            continue
        value=json.dumps({**r,"property_id":pid,"address":at(row,2),"zip":str(at(row,5))},ensure_ascii=False,allow_nan=False,separators=(",",":"))
        if len(value)>49000:
            unmapped.append({"key":key,"reason":"cell_limit"})
            continue
        if at(row,COLUMN)==value:continue
        requests.append({"updateCells":{"start":{"sheetId":101,"rowIndex":i-1,"columnIndex":COLUMN-1},"rows":[{"values":[{"userEnteredValue":{"stringValue":value}}]}],"fields":"userEnteredValue"}})
        expected.append({"row":i,"id":pid,"ask":r["ask_basis"],"value":value})
    return {"ready":True,"snapshot_hash":digest(snapshot),"requests":requests,"expected":expected,"unmapped":unmapped,
            "note":"Research-only plan; preserve A:BW and owner state; no production writes without acceptance. Unmapped rows require ordinary canonical candidate ingestion and a fresh snapshot."}

def verify_precondition(p,snapshot):
    if not p.get("ready") or digest(snapshot)!=p.get("snapshot_hash"):
        raise ValueError("Section 8 snapshot changed; replan")
    return True

def verify_readback(p,grid):
    if not grid or at(grid[0],COLUMN)!=HEADER:return False
    return all(x["row"]<=len(grid) and str(at(grid[x["row"]-1],1))==x["id"] and at(grid[x["row"]-1],14)==x["ask"] and at(grid[x["row"]-1],COLUMN)==x["value"] for x in p["expected"])
