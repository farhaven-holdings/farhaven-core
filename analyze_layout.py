"""Deterministic layout triage and conditional conversion economics.

The caller supplies actual media observations; this module does not inspect images.
"""
import re
from filter_deals import number
from analyze_deal import analyze

# Description cues are leads, not proof of usable or legal space.
CUES = ("bonus room", "office", "den", "study", "family room", "finished attic",
        "finished basement", "loft", "sunroom", "second living room",
        "walk-in closet", "laundry room", "unfinished attic", "former bedroom")

def review_layout(p, config):
    beds, baths = p.get("bedrooms"), p.get("bathrooms")
    full = p.get("full_bathrooms")
    # A fractional total does not prove the number of full baths.
    count = full if number(full) else baths if number(baths) else None
    minimum = config["layout"]["bath_review_min_bedrooms"]
    preferred = config["layout"]["preferred_bathrooms"]
    bath_review = type(beds) is int and beds >= minimum and (count is None or count < preferred)
    description = p.get("description") or ""
    cues = [cue for cue in CUES if re.search(r"\b"+re.escape(cue)+r"\b", description, re.I)]
    plans = p.get("floorplan_refs") or []
    photos = p.get("photo_refs") or []
    return {
        "bathroom_review": bath_review,
        "bathroom_count_basis": "full_bathrooms" if number(full) else "listed_total" if number(baths) else "unknown",
        "description_cues": cues,
        "floorplan_available": bool(plans),
        "photos_available": len(photos),
        "media_inspected_by_this_script": False,
        "layout_review_recommended": bath_review or bool(cues) or bool(plans),
        "sqft":p.get("square_feet"),
        "notes":"Preferences and description cues are not exclusions or verified conversions."
    }

def evaluate_conversion(p, baseline, proposal, config):
    """Price an explicit proposal without changing the as-listed property."""
    def blocked(reason):
        return {"status":"needs_evidence", "reason":reason}
    add_beds, add_baths = proposal.get("added_bedrooms",0), proposal.get("added_full_bathrooms",0)
    if (type(add_beds) is not int or type(add_baths) is not int or
        min(add_beds,add_baths)<0 or add_beds+add_baths==0):
        return blocked("invalid_conversion_counts")
    if not proposal.get("location") or not proposal.get("evidence_refs"):
        return blocked("specific_location_and_media_or_measurement_required")
    cost = proposal.get("incremental_rehab")
    if not number(cost) or not proposal.get("cost_source"):
        return blocked("conversion_cost_and_source_required")
    extra_monthly = proposal.get("incremental_monthly_costs")
    if not number(extra_monthly):
        return blocked("incremental_owner_costs_required")
    before = analyze(p,baseline,config)
    if "net_monthly_cash_flow" not in before:
        return blocked("baseline_underwriting_incomplete")
    if not number(baseline.get("rehab")) or not number(baseline.get("monthly_other_costs")):
        return blocked("baseline_costs_incomplete")
    modified = {**p, "bedrooms":p["bedrooms"]+add_beds}
    # Never claim that a proposed room is already legal or accepted by operator.
    if add_beds:
        modified["legal_paying_beds"] = None
        modified["estimated_paying_beds"] = before["paying_beds"]+add_beds
    new_scenario = {**baseline, "rehab":baseline["rehab"]+cost,
                    "monthly_other_costs":baseline["monthly_other_costs"]+extra_monthly}
    if proposal.get("proposed_fixed_owner_rent") is not None:
        if not number(proposal["proposed_fixed_owner_rent"]) or not proposal.get("rent_source"):
            return blocked("new_fixed_rent_requires_source")
        new_scenario["fixed_owner_rent"] = proposal["proposed_fixed_owner_rent"]
        new_scenario["rent_source"] = proposal["rent_source"]
    after = analyze(modified,new_scenario,config)
    if "net_monthly_cash_flow" not in after:
        return blocked("conversion_underwriting_incomplete")
    return {"status":"conditional_layout_review", "buy_ready":False,
            "location":proposal["location"], "evidence_refs":proposal["evidence_refs"],
            "cost_source":proposal["cost_source"], "incremental_rehab":cost,
            "added_bedrooms":add_beds,"added_full_bathrooms":add_baths,
            "before":before,"after":after,
            "owner_rent_change":round(after["owner_rent"]-before["owner_rent"],2),
            "cash_flow_change":round(after["net_monthly_cash_flow"]-before["net_monthly_cash_flow"],2),
            "coc_change":round(after["cash_on_cash"]-before["cash_on_cash"],6),
            "required_checks":["legal occupancy and egress","room dimensions and common space",
                               "plumbing and structural feasibility","operator acceptance",
                               "contractor scope and cost"],
            "note":"Projected layout only. A new bathroom does not raise rent without a sourced rent change."}
