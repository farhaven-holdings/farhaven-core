"""Price a supplied itemized scope with explicit units and provenance."""
from filter_deals import number

def estimate_rehab(items, catalog, contingency_rate):
    if not number(contingency_rate) or contingency_rate > 1:
        raise ValueError("Explicit contingency fraction from 0 to 1 required")
    rates = {r["id"]:r for r in catalog["rates"]}
    priced, gaps = [], []
    for item in items:
        if not isinstance(item,dict):
            raise ValueError("Each scope item must be an object")
        name, qty, unit = item.get("name"), item.get("quantity"), item.get("unit")
        rate = rates.get(item.get("rate_id"))
        if not name or not number(qty) or qty <= 0 or not item.get("evidence_refs"):
            gaps.append({"item":item,"reason":"scope_quantity_or_evidence_missing"})
            continue
        if item.get("unit_price") is not None:
            if not number(item["unit_price"]) or not item.get("cost_source"):
                gaps.append({"item":item,"reason":"unit_price_or_source_invalid"})
                continue
            low = high = item["unit_price"]
            basis = item["cost_source"]
        elif rate and unit == rate["unit"]:
            low, high = rate["low"],rate["high"]
            basis = rate["evidence"]
        else:
            gaps.append({"item":item,"reason":"matching_unit_rate_unavailable"})
            continue
        if not number(low) or not number(high) or low>high:
            raise ValueError("Invalid price range")
        priced.append({**item,"low":round(qty*low,2),"high":round(qty*high,2),
                       "price_basis":basis,"price_status":"supplied_estimate" if item.get("unit_price") is not None else rate["status"]})
    low = sum(i["low"] for i in priced)
    high = sum(i["high"] for i in priced)
    return {"status":"incomplete" if gaps or not items else "preliminary",
            "priced_items":priced,"unpriced_items":gaps,
            "priced_subtotal_low":round(low,2),"priced_subtotal_high":round(high,2),
            "contingency_rate":contingency_rate,
            "total_low":round(low*(1+contingency_rate),2) if not gaps and items else None,
            "total_high":round(high*(1+contingency_rate),2) if not gaps and items else None,
            "note":"Estimates, not bids. Hidden conditions, code and unobserved rooms require separate verification."}
