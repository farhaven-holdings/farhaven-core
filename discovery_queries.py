"""Authoritative Zillow connector query plan. No network access in Python.
Execute emitted requests verbatim with the connected provider, feed responses
back into accept_response, and execute any emitted subdivisions. Never widen.
"""
import argparse,json
from pathlib import Path
from filter_deals import property_key
from zillow_adapter import normalize_search
from datetime import date

def queries(config):
    d=config["discovery"]
    out=[]
    for group,market in config["market_groups"].items():
        tiers=sorted((int(k),v) for k,v in market[d["price_tier"]].items())
        for region in market.get("discovery_zips",market["cities"]):
            for i,(beds,cap) in enumerate(tiers):
                out.append({"group":group,"region":region,"bed_min":beds,
                    "bed_max":tiers[i+1][0]-1 if i+1<len(tiers) else None,
                    "min_price":d["minimum_price"],"max_price":cap,"depth":0})
    return out

def request(q,config):
    # Verify every query is a subset of an approved root, including split queries.
    roots=[x for x in queries(config) if all(q[k]==x[k] for k in ("group","region","bed_min","bed_max"))]
    if len(roots)!=1 or not roots[0]["min_price"]<=q["min_price"]<=q["max_price"]<=roots[0]["max_price"]:
        raise ValueError("Query outside configured buy box")
    if not 0<=q["depth"]<=config["discovery"]["max_split_depth"]:
        raise ValueError("Invalid subdivision depth")
    beds={"min":q["bed_min"]}
    if q["bed_max"] is not None:beds["max"]=q["bed_max"]
    region=q["region"]+", MI"
    return {"request":{"propertySearchRegionFiltersRequest":{"propertySearchRegions":[{"name":region,"regionDisplayName":q["region"]}],"userSpecifiedPivotArea":region},
        "propertyFiltersRequest":{"bedrooms":beds,"salePrice":{"min":q["min_price"],"max":q["max_price"]},"forSaleListingStatuses":["active"],"homeTypes":config["discovery"]["property_types"]}}}

def accept_response(q,response,config,checked_on):
    request(q,config)
    body=response.get("structuredContent",response)
    raw=body.get("results")
    if not isinstance(raw,list):raise ValueError("Missing provider results")
    total=body.get("resultCounts",{}).get("totalMatchingCount")
    normalized=normalize_search(body,checked_on,True)["properties"]
    good=[];rejected=[]
    for p in normalized:
        b=p.get("bedrooms");price=p.get("asking_price")
        region_ok=p.get("zip")==q["region"] if q["region"].isdigit() else str(p.get("city","")).casefold() in ({q["region"].casefold(),"brownstown","brownstown township"} if q["region"] in ("Brownstown","Brownstown Township") else {q["region"].casefold()})
        ok=region_ok and type(b) is int and b>=q["bed_min"] and (q["bed_max"] is None or b<=q["bed_max"]) and type(price) in (int,float) and q["min_price"]<=price<=q["max_price"] and p.get("property_type") in {"Single Family","Multi-Family","Townhouse"}
        if ok and property_key(p):good.append(p)
        else:rejected.append({"address":p.get("address"),"reason":"provider_result_outside_query_or_invalid_identity"})
    capped=type(total) is not int or total>len(raw) or len(raw)>=config["discovery"]["provider_cap"]
    children=[]
    if capped and q["depth"]<config["discovery"]["max_split_depth"] and q["min_price"]<q["max_price"]:
        mid=(q["min_price"]+q["max_price"])//2
        children=[{**q,"max_price":mid,"depth":q["depth"]+1},{**q,"min_price":mid+1,"depth":q["depth"]+1}]
    return {"query":q,"reported_total":total,"returned":len(raw),"accepted":len(good),"rejected":rejected,"properties":good,
            "children":children,"status":"split_required" if children else "capped_unresolved" if capped else "provider_complete" if not rejected else "provider_filter_mismatch"}

if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--config",type=Path,default=Path(__file__).with_name("config.json"));args=ap.parse_args()
    c=json.loads(args.config.read_text());print(json.dumps([{"query":q,"arguments":request(q,c)} for q in queries(c)],indent=2))
