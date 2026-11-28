"""Merge ChatGPT/connector evidence into normalized listings without changing facts."""
from filter_deals import property_key
from datetime import date

FIELDS = {"listing_url","description","condition_notes","condition_source","full_gut_required","listing_type","listing_terms","days_on_market","price_history","square_feet","bathrooms","full_bathrooms",
          "photo_evidence","photo_refs","floorplan_refs","media_manifest","media_observations","media_inventory_complete",
          "rehab_scope","rehab_contingency_rate","rent_ready_scope_complete",
          "layout_proposals","cost_estimates","financing_options","negotiation_evidence",
          "expense_evidence","status_evidence","legal_capacity_source","legal_paying_beds","legal_paying_residents","refinance_scenarios"}
FACTS = {"square_feet","bathrooms","full_bathrooms","legal_paying_beds","legal_paying_residents"}

def merge_evidence(listings, evidence, as_of):
    updates, errors = {}, []
    for record in evidence:
        key = property_key(record)
        if key is None or not record.get("evidence_source") or not record.get("observed_on"):
            errors.append({"reason":"identity_or_provenance_missing"})
            continue
        try:
            observed = date.fromisoformat(record["observed_on"])
        except (ValueError,TypeError):
            errors.append({"property_key":key,"reason":"invalid_observation_date"})
            continue
        if observed != as_of:
            errors.append({"property_key":key,"reason":"evidence_requires_current_review"})
            continue
        if key in updates:
            errors.append({"property_key":key,"reason":"duplicate_evidence_record"})
            updates[key] = None
            continue
        updates[key] = record
    merged, matched = [], set()
    for p in listings:
        key = property_key(p)
        e = updates.get(key)
        if e is None:
            merged.append(p.copy())
            continue
        matched.add(key)
        conflict = [name for name in FACTS if p.get(name) is not None and
                    e.get(name) is not None and p[name] != e[name]]
        if conflict:
            errors.append({"property_key":key,"reason":"conflicting_facts","fields":sorted(conflict)})
            merged.append({**p,"enrichment_conflicts":sorted(conflict)})
            continue
        # Never overwrite price/status/bedroom count/owner decision or actual underwriting.
        additions = {k:v for k,v in e.items() if k in FIELDS and k not in conflict and v is not None}
        for field in ("cost_estimates","financing_options"):
            if p.get(field) is not None:
                additions.pop(field,None)
        merged.append({**p,**additions,"evidence_source":e["evidence_source"],
                       "evidence_observed_on":e["observed_on"],"enrichment_conflicts":sorted(conflict)})
    for key, e in updates.items():
        if e is not None and key not in matched:
            errors.append({"property_key":key,"reason":"no_matching_listing"})
    return {"properties":merged,"errors":errors}
