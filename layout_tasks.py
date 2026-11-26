"""Explicit media/layout handoff for promising leads, including already-qualified houses."""
from filter_deals import property_key
from filter_deals import number
from pathlib import Path

DESIGN_PROMPT=Path(__file__).with_name('LAYOUT_REVIEW_PROMPT.md').read_text()

def layout_tasks(rows, picks, config):
    selected={(x["address"],x["city"],x["zip"]) for x in picks}
    tasks=[]
    for row in rows:
        if row["status"]!="candidate":
            continue
        p=row["property"]
        review=row["layout_review"]
        key=(p["address"],p["city"],p["zip"])
        priority=key in selected or bool(row.get("funding_research") or row.get("capacity_research"))
        if not priority:
            continue
        manifests=[m for m in p.get("media_manifest",[]) if isinstance(m,dict) and m.get("kind")=="floorplan" and m.get("id")]
        refs=sorted({m["id"] for m in manifests})
        findings={f["media_id"] for f in row.get("media_review",{}).get("findings",[])}
        seen=sorted(set(refs)&findings)
        bath=review["bathroom_review"]
        if not (bath or review["layout_review_recommended"] or refs):
            continue
        # A financial pass is not evidence that layout diligence is complete.
        valid=[x for x in row.get("improvement_scenarios",[]) if x.get("kind")=="layout_conversion" and (not bath or x.get("added_full_bathrooms",0)>0) and set(x.get("evidence_refs",[]))&set(seen)]
        plan_refs=p.get("floorplan_refs") or []
        status=("conditional_proposal_modeled" if valid else "inspect_materialized_plan" if refs and set(refs)-findings else
                "develop_proposal_or_document_no_feasible_location" if seen else "retrieve_known_floorplan" if plan_refs else "search_listing_gallery_for_floorplan")
        tasks.append({"property_key":property_key(p),"address":p["address"],"city":p["city"],"zip":p["zip"],
                      "listing_url":p.get("listing_url"),"bathroom_review_required":bath,
                      "listed_bedrooms":p.get("bedrooms"),"listed_bathrooms":p.get("bathrooms"),
                      "floorplan_refs":plan_refs,"registered_floorplans":refs,"visually_reviewed_floorplans":seen,
                      "status":status,"design_review_prompt":DESIGN_PROMPT,"annotation_required_if_feasible":True,"annotation_verified":False,
                      "next_action":("Second full bath: " if bath else "Layout: ")+status.replace("_"," ")+
                      "; compare feasible locations across all relevant levels and no change; prefer the best resident experience, not a fixed floor or the cheapest plumbing. Preserve bedrooms, circulation and essential common space. Check access, privacy, room dimensions, wet walls, total cost and financial impact. Basement requires a usable finished route and operator evidence. Use the whole-house design brief before proposing a location; review the remaining rooms and annotate only a sensible concept. Optional measured geometry checks support the design.",
                      "publication_allowed":False,"buy_ready":False})
    return tasks
