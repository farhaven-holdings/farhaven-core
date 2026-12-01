"""Complete, bounded Section 8 query plan; caller executes authorized connector requests.

Start with each ZIP's full active residential inventory. If the provider truncates,
subdivide by non-overlapping inclusive integer-dollar price intervals, including
an unbounded upper interval. Never report coverage from an unresolved split.
"""
import argparse
import json
from pathlib import Path
from datetime import date
from filter_deals import property_key
from zillow_adapter import normalize_search

def roots(policy):
    return [{"zip": z, "low": 0, "high": None, "depth": 0} for z in policy["zips"]]

def request(q, policy):
    low,high,depth=q["low"],q["high"],q["depth"]
    if q["zip"] not in policy["zips"] or type(low) is not int or low<0 or (high is not None and (type(high) is not int or high<low)) or type(depth) is not int or not 0<=depth<=policy["max_split_depth"]:
        raise ValueError("Invalid Section 8 discovery interval")
    region=q["zip"]+", MI"
    filters={"forSaleListingStatuses":["active"],"homeTypes":policy["property_types"]}
    if low or high is not None:
        filters["salePrice"]={"min":low}
        if high is not None:filters["salePrice"]["max"]=high
    return {"request":{"propertyFiltersRequest":filters,"propertySearchRegionFiltersRequest":{"propertySearchRegions":[{"name":region,"regionDisplayName":q["zip"]}],"userSpecifiedPivotArea":region}}}

def accept(q,response,policy,as_of,observed_at=None):
    request(q,policy)
    body=response.get("structuredContent",response)
    raw=body.get("results")
    if not isinstance(raw,list):raise ValueError("Missing Zillow results")
    total=body.get("resultCounts",{}).get("totalMatchingCount")
    properties=normalize_search(body,as_of,True)["properties"]
    good=[]; rejected=[]
    for p in properties:
        price=p.get("asking_price")
        if p.get("zip")==q["zip"] and property_key(p) and type(price) in (int,float) and price>=q["low"] and (q["high"] is None or price<=q["high"]) and p.get("property_type") in {"Single Family","Multi-Family","Townhouse"}:
            if observed_at:
                p["search_observation"]={"source":"Zillow connector search","status":"active","url":p["listing_url"],"ask":price,"property_key":property_key(p),"observed_on":as_of.isoformat(),"observed_at":observed_at}
            good.append(p)
        else:rejected.append(p.get("address"))
    capped=type(total) is not int or total!=len(raw) or len(raw)>=policy["provider_cap"]
    children=[]
    if capped and q["depth"]<policy["max_split_depth"] and (q["high"] is None or q["low"]<q["high"]):
        mid=max(policy["discovery_split_at"],q["low"]*2) if q["high"] is None else (q["low"]+q["high"])//2
        children=[{**q,"high":mid,"depth":q["depth"]+1},{**q,"low":mid+1,"depth":q["depth"]+1}]
    status="split_required" if children else "capped_unresolved" if capped else "provider_filter_mismatch" if rejected or len(properties)!=len(raw) else "provider_complete"
    return {"query":q,"reported_total":total,"returned":len(raw),"accepted":len(good),"rejected":rejected,"status":status,"children":children,"properties":good}

def coverage(policy, observations):
    """A ZIP is complete only if its root or every required descendant is complete."""
    index={}
    for o in observations:
        q=o["query"]
        k=(q["zip"],q["low"],q["high"],q["depth"])
        if k in index:raise ValueError("Duplicate discovery observation")
        index[k]=o
    def complete(q):
        o=index.get((q["zip"],q["low"],q["high"],q["depth"]))
        if not o:return False
        if o["status"]=="provider_complete":return True
        if o["status"]!="split_required":return False
        children=o.get("children",[])
        return len(children)==2 and all(complete(c) for c in children)
    done=[q["zip"] for q in roots(policy) if complete(q)]
    return {"complete_zips":done,"incomplete_zips":[z for z in policy["zips"] if z not in done],"complete":len(done)==len(policy["zips"]),"scope":"authorized provider returned inventory; not full MLS"}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config",type=Path,default=Path(__file__).with_name("config.json"))
    args=ap.parse_args()
    policy=json.loads(args.config.read_text())["section8"]
    print(json.dumps([{"query":q,"arguments":request(q,policy)} for q in roots(policy)],indent=2))
