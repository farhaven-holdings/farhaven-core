"""Normalize the structured ChatGPT Zillow search response; no Zillow network client."""
from datetime import date
from urllib.parse import urlparse
from listing_photos import provider_photo

def normalize_search(payload, checked_on, active_filter=False):
    body=payload.get("structuredContent",payload)
    records=body.get("results")
    if not isinstance(records,list):
        raise ValueError("Zillow structured results array required")
    properties,skipped=[],0
    for entry in records:
        if entry.get("type")!="property" or not isinstance(entry.get("result"),dict):
            skipped+=1
            continue
        r=entry["result"]
        a=r.get("formattedAddress") or {}
        url=r.get("homeDetailsPageUrl")
        parsed=urlparse(url) if isinstance(url,str) else None
        if not parsed or parsed.scheme!="https" or parsed.hostname not in {"www.zillow.com","zillow.com"}:
            url=None
        beds=r.get("bedroomCount")
        if type(beds) is float and beds.is_integer():
            beds=int(beds)
        price=(r.get("price") or {}).get("filteredPrice")
        kind={"singleFamily":"Single Family","multiFamily":"Multi-Family","townhome":"Townhouse"}.get(r.get("homeType"),r.get("homeType"))
        p={"address":a.get("line1"),"city":a.get("city"),
                           "state":a.get("stateOrProvince"),"zip":a.get("postalCode"),
                           "bedrooms":beds,"estimated_paying_beds":beds,
                           "bathrooms":r.get("bathroomCount"),"square_feet":r.get("livingAreaSquareFeet"),
                           "property_type":kind,"asking_price":price,
                           "checked_on":checked_on.isoformat(),
                           "status":"active" if active_filter is True else "unknown",
                           "source":"Zillow connector search","source_url":url,"listing_url":url,
                           "description":r.get("description") if isinstance(r.get("description"),str) else None,
                           "listing_type":r.get("listingType") or r.get("listingSubType"),
                           "listing_terms":r.get("listingTerms"),
                           "days_on_market":r.get("daysOnMarket") if r.get("daysOnMarket") is not None else r.get("daysOnZillow"),
                           "condition_source":url,
                           "availability_requires_verification":True,
                           "geo": [(r.get("geoRegion") or {}).get("latLong",{}).get("latitude"),(r.get("geoRegion") or {}).get("latLong",{}).get("longitude")] if not (r.get("geoRegion") or {}).get("isBadGeocode") and all(type((r.get("geoRegion") or {}).get("latLong",{}).get(k)) in (int,float) for k in ("latitude","longitude")) else None}
        photo=provider_photo(r,p,checked_on)
        if photo:p["photo_evidence"]=photo
        properties.append(p)
    return {"properties":properties,"skipped":skipped,
            "coverage":"returned connector results only, not complete market coverage",
            "media_status":"display photo extracted only when present; gallery not retrieved"}
