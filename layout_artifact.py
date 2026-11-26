"""Generate a traceable conceptual overlay from an actual inspected plan.

No URL, screenshot description, or model assertion substitutes for original bytes.
Delivery to Drive remains a separate verified connector action.
"""
import argparse
import hashlib
import json
from pathlib import Path
from annotate_floorplan import annotate
from media_intake import register_image
from analyze_layout import assess_practicality
from layout_geometry import zone_matches_geometry

def digest(data):
    return hashlib.sha256(data).hexdigest()

def render(source, output, spec):
    p=Path(source); out=Path(output)
    if out.resolve()==p.resolve() or out.suffix.lower()!=".svg":
        raise ValueError("Separate SVG output required")
    manifest=register_image(p,source_type=spec["source_type"],source_ref=spec["source_ref"],
                            kind="floorplan",source_url=spec.get("source_url"))
    if spec.get("source_sha256")!=manifest["sha256"]:
        raise ValueError("Original plan hash mismatch")
    obs=spec.get("observation",{})
    if obs.get("basis")!="direct_visual" or obs.get("sha256")!=manifest["sha256"] or not obs.get("observation"):
        raise ValueError("Direct visual observation of original plan required")
    proposals=spec.get("proposals",[])
    if not proposals:
        raise ValueError("No location proposal; document no feasible option separately")
    zones=[]
    for proposal in proposals:
        review=assess_practicality(proposal)
        if review["status"]!="conditional_practical_option":
            raise ValueError("Practicality review not passed")
        if manifest["id"] not in proposal.get("evidence_refs",[]):
            raise ValueError("Proposal lacks matching plan evidence")
        zone=proposal.get("zone")
        if not isinstance(zone,dict) or not proposal.get("location"):
            raise ValueError("Explicit location and normalized geometry required")
        if review["geometry_review"]["status"]=="geometry_passed" and not zone_matches_geometry(zone,proposal["geometry"],review["geometry_review"]):
            raise ValueError("Drawn zone does not match validated room allocation")
        zones.append({**zone,"kind":"bathroom" if proposal.get("added_full_bathrooms",0)>0 else "bedroom"})
    width,height=spec["width"],spec["height"]
    if manifest["width"] is not None and (width,height)!=(manifest["width"],manifest["height"]):
        raise ValueError("Plan dimensions do not match source")
    rendered=annotate(p.read_bytes(),width,height,zones).encode()
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(rendered)
    if out.read_bytes()!=rendered:
        raise ValueError("Annotation readback mismatch")
    return {"status":"local_annotation_verified","source_sha256":manifest["sha256"],
            "source_ref":manifest["source_ref"],"annotation_sha256":digest(rendered),
            "annotation_file":out.name,"byte_count":len(rendered),"options":len(zones),
            "delivery_verified":False,"note":"Concept only; verify layout, dimensions, construction and operator acceptance."}

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source",type=Path)
    ap.add_argument("spec",type=Path)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    report=render(args.source,args.output,json.loads(args.spec.read_text()))
    args.output.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report))
