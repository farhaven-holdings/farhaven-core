"""RentCast sale-listing adapter. One explicit request per call, no retries."""
from datetime import date
import json
import os
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from listing_photos import provider_photo

BASE = "https://api.rentcast.io/v1/listings/sale"

def normalize(record, checked_on):
    """Provider status is preliminary; no invented listing link or legal occupancy."""
    raw = str(record.get("status") or "").casefold()
    status = {"active":"active", "inactive":"off_market"}.get(raw, "unknown")
    seen = record.get("lastSeenDate")
    try:
        age = (checked_on - date.fromisoformat(seen[:10])).days
    except (TypeError, ValueError):
        age = None
    # Provider status is not independent MLS verification.
    beds = record.get("bedrooms")
    if type(beds) is float and beds.is_integer():
        beds = int(beds)
    address = " ".join(str(record[k]) for k in ("addressLine1", "addressLine2") if record.get(k))
    identifier = record.get("id")
    p={"address":address, "city":record.get("city"), "state":record.get("state"),
            "zip":record.get("zipCode"), "provider_id":identifier,
            "property_type":record.get("propertyType"), "bedrooms":beds,
            "estimated_paying_beds":beds, "bathrooms":record.get("bathrooms"),
            "square_feet":record.get("squareFootage"), "asking_price":record.get("price"),
            "status":status, "provider_status":raw, "checked_on":checked_on.isoformat(),
            "last_seen":seen, "provider_last_seen_age_days":age,
            "availability_requires_verification":True,
            "description":record.get("description") if isinstance(record.get("description"),str) else None,
            "listing_type":record.get("listingType"),
            "hoa":record.get("hoa"), "days_on_market":record.get("daysOnMarket"),
            "source_url":BASE + "/" + quote(identifier, safe="") if isinstance(identifier,str) and identifier else None,
            "listing_url":None, "source":"RentCast", "mls_number":record.get("mlsNumber")}
    photo=provider_photo(record,p,checked_on)
    if photo:p["photo_evidence"]=photo
    return p

def fetch_page(city, remaining_calls, offset=0, limit=500):
    """Caller must supply actual remaining billing-cycle budget; no auto pagination."""
    if type(remaining_calls) is not int or not 1 <= remaining_calls <= 50:
        raise ValueError("Provide a positive remaining API budget, at most 50")
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError("Invalid pagination")
    if not isinstance(city,str) or not city.strip():
        raise ValueError("City required")
    key = os.environ.get("RENTCAST_API_KEY")
    if not key:
        raise ValueError("RENTCAST_API_KEY is not configured")
    params = {"city":city,"state":"MI","status":"Active","limit":limit,
              "offset":offset,"includeTotalCount":"true"}
    request = Request(BASE + "?" + urlencode(params),
                      headers={"Accept":"application/json","X-Api-Key":key})
    with urlopen(request, timeout=30) as response:
        records = json.load(response)
        total = response.headers.get("X-Total-Count")
    if not isinstance(records,list) or not all(isinstance(r,dict) for r in records):
        raise ValueError("Unexpected listing response")
    total_count = int(total) if total is not None else None
    return {"properties":[normalize(r,date.today()) for r in records],
            "remaining_calls":remaining_calls-1, "offset":offset, "limit":limit,
            "total_count":total_count,
            "has_more":offset+len(records)<total_count if total_count is not None else len(records)==limit,
            "coverage":"RentCast only; verify listing links and status before publication"}
