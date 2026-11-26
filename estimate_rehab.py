"""Price a supplied itemized scope with explicit units and provenance."""
from filter_deals import number

def estimate_rehab(items, catalog, contingency_rate):
    if not number(contingency_rate) or contingency_rate > 1:
        raise ValueError("Explicit contingency fraction from 0 to 1 required")
    rates = {r["id"]:r for r in catalog["rates"]}
    tasks = {t["id"]:t for t in catalog.get("tasks",[])}
    contractors = {c["id"]:c for c in catalog.get("contractors",[])}
    priced, gaps = [], []
    for item in items:
        if not isinstance(item,dict):
            raise ValueError("Each scope item must be an object")
        name, qty, unit = item.get("name"), item.get("quantity"), item.get("unit")
        task = tasks.get(item.get("task_id"))
        if item.get("rate_id"):
            rate = rates.get(item["rate_id"])
        elif task and item.get("contractor_id"):
            matches = [r for r in rates.values() if r.get("task_id")==task["id"] and r.get("contractor_id")==item["contractor_id"] and r.get("eligible_for_estimate",True)]
            rate = matches[0] if len(matches)==1 else None
        else:
            rate = rates.get(task.get("default_rate_id")) if task else None
        if rate and ((item.get("task_id") and rate.get("task_id") != item["task_id"]) or (item.get("contractor_id") and rate.get("contractor_id") != item["contractor_id"])):
            rate = None
        if not name or not number(qty) or qty <= 0 or not item.get("evidence_refs"):
            gaps.append({"item":item,"reason":"scope_quantity_or_evidence_missing"})
            continue
        if item.get("unit_price") is not None:
            if not number(item["unit_price"]) or not item.get("cost_source"):
                gaps.append({"item":item,"reason":"unit_price_or_source_invalid"})
                continue
            low = high = item["unit_price"]
            basis = item["cost_source"]
        elif rate and not rate.get("eligible_for_estimate",True):
            gaps.append({"item":item,"reason":"contractor_rate_not_eligible_unit_or_scope_unconfirmed"})
            continue
        elif rate and unit and unit == rate["unit"]:
            low, high = rate["low"],rate["high"]
            basis = rate["evidence"]
        else:
            gaps.append({"item":item,"reason":"matching_unit_rate_unavailable"})
            continue
        if not number(low) or not number(high) or low>high:
            raise ValueError("Invalid price range")
        priced.append({**item,"low":round(qty*low,2),"high":round(qty*high,2),
                       "price_basis":basis,"price_status":"supplied_estimate" if item.get("unit_price") is not None else rate["status"],
                       "selected_rate_id":rate["id"] if rate and item.get("unit_price") is None else None,
                       "contractor":contractors.get(rate.get("contractor_id"),{}).get("name") if rate and item.get("unit_price") is None else None,
                       "rate_scope_notes":rate.get("scope_notes") if rate and item.get("unit_price") is None else None})
    low = sum(i["low"] for i in priced)
    high = sum(i["high"] for i in priced)
    return {"status":"incomplete" if gaps or not items else "preliminary",
            "priced_items":priced,"unpriced_items":gaps,
            "priced_subtotal_low":round(low,2),"priced_subtotal_high":round(high,2),
            "contingency_rate":contingency_rate,
            "total_low":round(low*(1+contingency_rate),2) if not gaps and items else None,
            "total_high":round(high*(1+contingency_rate),2) if not gaps and items else None,
            "note":"Estimates, not bids. Hidden conditions, code and unobserved rooms require separate verification."}
