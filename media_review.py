"""Validate an agent's media observations; never infer inspection from photo count."""
def review_media(manifest, observations):
    if not isinstance(manifest,list) or not isinstance(observations,list):
        raise ValueError("Manifest and observations must be arrays")
    available = {m["id"]:m for m in manifest if isinstance(m,dict) and m.get("id") and m.get("source_url") and m.get("kind") in {"photo","floorplan","video"}}
    inspected, findings, errors = set(), [], []
    for item in observations:
        ref = item.get("media_id")
        if ref not in available or not item.get("observation") or item.get("basis") != "direct_visual":
            errors.append({"media_id":ref,"reason":"missing_direct_visual_evidence"})
            continue
        inspected.add(ref)
        findings.append({**item,"verification":"agent_reported_visual_observation"})
    return {"available_count":len(available),"inspected_count":len(inspected),
            "review_status":"not_reviewed" if not inspected else "agent_reported_partial" if len(inspected)<len(available) else "agent_reported_complete",
            "findings":findings,"errors":errors,
            "uninspected_ids":sorted(set(available)-inspected),
            "note":"Manifest and agent report do not independently prove pixel inspection. Hidden defects and legal occupancy are unverified."}
