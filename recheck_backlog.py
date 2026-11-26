"""Derive the historical/current recheck queue from the canonical watchlist."""
from filter_deals import property_key
from watchlist_plan import owner_snapshot
from publication import current_status,instant,PASS,ARCHIVE
from datetime import timedelta

LEAD_HEADER=("Public Listing/Lead Availability","Review Stage")

def recheck_queue(result,snapshot,scanned_at):
    keys,owners=owner_snapshot(snapshot["deals_identity"],snapshot["deals_status"],
                               snapshot["best"],snapshot["read_at"],scanned_at)
    statuses=snapshot.get("listing_status")
    if not statuses or tuple(statuses[0])!=LEAD_HEADER:
        raise ValueError("Canonical listing status range required")
    # Require complete rectangular read bounds from the connector, not only a sample.
    if snapshot.get("complete_ranges") is not True:
        raise ValueError("Full watchlist range coverage must be explicitly established")
    scanned=instant(scanned_at)
    by_key={property_key(r["property"]):r["property"] for r in result["rows"]}
    best_ids={r[15] for r in snapshot["best"][1:] if any(r)}
    queue,checked=[],[]
    for i,row in enumerate(snapshot["deals_identity"][1:],1):
        if not any(row):
            continue
        key=property_key({"address":row[1],"city":row[2],"state":"MI","zip":str(row[4])})
        pid=keys[key]
        if str(owners[key]).casefold() in PASS:
            continue
        values=statuses[i] if i<len(statuses) else []
        state=str(values[0] if values else "").strip().casefold().replace(" ","_")
        if state in ARCHIVE or state=="owned":
            if pid not in best_ids:
                continue
        p=by_key.get(key)
        evidence,error=current_status(p or {},scanned)
        if not error and not (p or {}).get("conflict") and not (p or {}).get("enrichment_conflicts"):
            checked.append({"property_id":pid,"status":evidence["status"],"checked_at":evidence["checked_at"]})
            continue
        queue.append({"property_id":pid,"address":row[1],"city":row[2],"zip":str(row[4]),
                      "prior_status":state or "unknown","priority":"first" if pid in best_ids else "normal",
                      "reason":error or "conflicting_listing_facts",
                      "next_check_by":(scanned+timedelta(days=1)).date().isoformat(),
                      "archive_allowed":False})
    queue.sort(key=lambda r:(r["priority"]!="first",r["city"],r["address"]))
    return {"complete":not queue,"freshly_checked":checked,"recheck_queue":queue,
            "note":"Next-check dates are proposed worklist deadlines, not scheduled automations."}
