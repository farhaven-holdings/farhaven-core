"""Offline batch backfill for the master. Outputs a photo-only plan; never writes.

Input JSON: {"observed_on":"YYYY-MM-DD","targets":[{id,address,city,state,zip,
photo_value,owner_status,availability,stage}],"pages":[{address,city,state,zip,
source_url,observed_on,html}],"properties":[normalized provider records]}.
Pages are already fetched through authorized sources. No blind automated scraping.
"""
import argparse
import json
from pathlib import Path
from datetime import date
from filter_deals import property_key
from listing_photos import valid_photo, from_listing_html

def plan(doc):
    today=date.fromisoformat(doc["observed_on"])
    targets=doc["targets"]
    keys=[property_key(t) for t in targets];ids=[t.get("id") for t in targets]
    if None in keys or any(not i for i in ids) or len(set(keys))!=len(keys) or len(set(ids))!=len(ids):
        raise ValueError("Missing or duplicate target identity; refuse batch")
    evidence={}
    for p in doc.get("properties",[]):
        e=valid_photo(p,today)
        if e:evidence.setdefault(property_key(p),e)
    for page in doc.get("pages",[]):
        if page.get("observed_on")!=today.isoformat():continue
        key=property_key(page)
        if not key or key not in keys or key in evidence:continue
        e=from_listing_html(page,page.get("html"),page.get("source_url"),page["observed_on"])
        if e:evidence[key]=e
    updates=[];missing=[];skipped=[]
    for t,k in zip(targets,keys):
        pid=t["id"]
        if t.get("photo_value") not in (None,"") or str(t.get("owner_status","")).casefold() in {"pass","closed","owned"} or str(t.get("availability","")).casefold() in {"sold","off market","withdrawn","expired","owned","pending","under contract"} or str(t.get("stage","")).casefold() in {"pass","off market","sold","owned","pending"}:
            skipped.append(pid);continue
        if k not in evidence:
            missing.append({"id":pid,"reason":"no_matched_photo_from_authorized_source"});continue
        updates.append({"id":pid,**evidence[k],"column":"AR","expected_prior_value":""})
    return {"mode":"photo_only_plan_no_live_writes","updates":updates,"missing":missing,"skipped":skipped,
            "note":"Re-read canonical ID/address and blank AR before applying; preserve existing notes, formulas, status and financials. Store source/date in cell note only when blank, otherwise append without erasing previous notes. No implication of live availability, visual inspection or rent-ready condition."}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path);ap.add_argument("--out",type=Path,required=True)
    a=ap.parse_args()
    report=plan(json.loads(a.input.read_text()))
    a.out.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:len(report[k]) for k in ("updates","missing","skipped")}))
