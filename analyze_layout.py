"""Deterministic layout triage and conditional conversion economics.

The caller supplies actual media observations; this module does not inspect images.
"""
import re
from filter_deals import number
from analyze_deal import analyze
from layout_geometry import validate_geometry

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

def assess_practicality(proposal):
    """Agent-supplied design review, not building-code or engineering certification.
    A cheap location is not a useful improvement unless the resulting home works.
    """
    review=proposal.get("practicality")
    if not isinstance(review,dict):
        return {"status":"research_only","reason":"resident_use_review_required"}
    required=("resident_use","access_route","remaining_common_space","remaining_bedrooms",
              "dimensions_and_clearances","construction_approach","alternatives_considered")
    if any(not isinstance(review.get(k),str) or not review[k].strip() for k in required):
        return {"status":"research_only","reason":"incomplete_practicality_review"}
    if review.get("preserves_paying_rooms") is not True or review.get("preserves_essential_common_space") is not True:
        return {"status":"research_only","reason":"lost_capacity_or_common_space_not_modeled"}
    if review.get("usable_resident_access") is not True:
        return {"status":"research_only","reason":"resident_access_not_supported"}
    # Design is agent-led. Optional measured geometry is checked when available.
    geometry = validate_geometry(proposal["geometry"],"bathroom" if proposal.get("added_full_bathrooms",0)>0 else "bedroom") if "geometry" in proposal else {"status":"not_supplied"}
    if geometry["status"]=="research_only" and geometry["reason"] in {"overlapping_allocations","new_space_outside_original_footprint","overlapping_original_footprints","unallocated_residual_space","invalid_geometry"}:
        return {"status":"research_only","reason":geometry["reason"],"geometry_review":geometry}
    if not isinstance(review.get("remaining_space_design"),str) or not review["remaining_space_design"].strip():
        return {"status":"research_only","reason":"describe_resulting_room_shape_and_use"}
    if proposal.get("added_full_bathrooms",0)>0:
        level=review.get("level")
        if level not in {"main_living_level","other_occupied_level","basement"}:
            return {"status":"research_only","reason":"bathroom_level_required"}
        if review.get("shared_access") is not True:
            return {"status":"research_only","reason":"shared_bath_access_not_supported"}
        # Compare occupied levels, not floor numbers. A second-floor bath may serve
        # residents better than another bath on the first floor.
        if not isinstance(review.get("level_comparison"),str) or not review["level_comparison"].strip():
            return {"status":"research_only","reason":"compare_relevant_levels_and_no_change"}
        fit=review.get("resident_fit")
        if fit not in {"preferred","acceptable"} or not isinstance(review.get("fit_rationale"),str) or not review["fit_rationale"].strip():
            return {"status":"research_only","reason":"resident_fit_and_rationale_required"}
        if level=="basement" and (review.get("finished_usable_route") is not True or not review.get("operator_acceptance_source")):
            return {"status":"research_only","reason":"basement_requires_usable_route_and_operator_evidence"}
        return {"status":"conditional_practical_option","preference":2 if fit=="preferred" else 1,
                "resident_fit":fit,"fit_rationale":review["fit_rationale"],"level":level,
                "level_comparison":review["level_comparison"],"geometry_review":geometry}
    return {"status":"conditional_practical_option","preference":1,"geometry_review":geometry}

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
            "practicality":assess_practicality(proposal),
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
