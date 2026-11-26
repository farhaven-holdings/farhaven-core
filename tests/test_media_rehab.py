import json
import unittest
import base64
from pathlib import Path
from media_review import review_media
from estimate_rehab import estimate_rehab
from annotate_floorplan import annotate
from test_pipeline import prop, scenario, TODAY, CONFIG
from run import run

RATES = json.loads((Path(__file__).resolve().parents[1]/"rehab_rates.json").read_text())
MANIFEST = [{"id":"p1","source_url":"https://example.com/photo","kind":"photo"},
            {"id":"p2","source_url":"https://example.com/plan","kind":"floorplan"}]
ITEM = {"name":"Paint rooms","quantity":3,"unit":"room","rate_id":"paint_room","evidence_refs":["p1"]}
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aLxkAAAAASUVORK5CYII=")
ZONE = {"x":.1,"y":.2,"width":.3,"height":.4,"label":"Proposed bath","kind":"bathroom"}

class MediaRehabTests(unittest.TestCase):
    def test_available_not_inspected(self):
        r=review_media(MANIFEST,[])
        self.assertEqual(r["available_count"],2)
        self.assertEqual(r["inspected_count"],0)
        self.assertEqual(r["review_status"],"not_reviewed")

    def test_description_is_not_visual(self):
        r=review_media(MANIFEST,[{"media_id":"p1","basis":"description","observation":"needs paint"}])
        self.assertEqual(r["inspected_count"],0)

    def test_partial_and_duplicate_observations(self):
        obs={"media_id":"p1","basis":"direct_visual","observation":"wall scuffs"}
        r=review_media(MANIFEST,[obs,obs])
        self.assertEqual(r["inspected_count"],1)
        self.assertEqual(r["uninspected_ids"],["p2"])

    def test_paint_by_room_and_contingency(self):
        r=estimate_rehab([ITEM],RATES,.1)
        self.assertEqual((r["total_low"],r["total_high"]),(594,660))
        self.assertEqual(r["priced_items"][0]["price_status"],"historical_quote")

    def test_blinds_material_and_labor_separate(self):
        items=[dict(ITEM,quantity=6,unit="blind",rate_id=rate) for rate in ("blind_material","blind_labor")]
        r=estimate_rehab(items,RATES,0)
        self.assertEqual((r["total_low"],r["total_high"]),(180,240))

    def test_no_whole_house_flooring_from_scope_comparable(self):
        r=estimate_rehab([dict(ITEM,unit="sqft",quantity=1200,rate_id="flooring")],RATES,.1)
        self.assertEqual(r["status"],"incomplete")
        self.assertIsNone(r["total_high"])

    def test_partial_total_not_rehab_budget(self):
        r=estimate_rehab([ITEM,dict(ITEM,rate_id="unknown")],RATES,.1)
        self.assertEqual(r["priced_subtotal_low"],540)
        self.assertIsNone(r["total_low"])

    def test_patch_scope_requires_actual_quantity_and_evidence(self):
        r=estimate_rehab([dict(ITEM,evidence_refs=[])],RATES,.1)
        self.assertEqual(r["status"],"incomplete")

    def test_annotation_preserves_original_bytes(self):
        svg=annotate(PNG,1,1,[ZONE])
        self.assertIn(base64.b64encode(PNG).decode(),svg)
        self.assertIn("Conceptual proposal",svg)
        self.assertIn("Proposed bath",svg)

    def test_invalid_overlay_bounds(self):
        with self.assertRaises(ValueError):
            annotate(PNG,1,1,[dict(ZONE,x=.9)])

    def test_annotation_escapes_label(self):
        self.assertIn("&lt;script&gt;",annotate(PNG,1,1,[dict(ZONE,label="<script>")]))

    def test_pipeline_does_not_replace_baseline_rehab(self):
        p=prop(scenarios=[scenario()],media_manifest=MANIFEST,rehab_scope=[ITEM],rehab_contingency_rate=.1)
        row=run({"properties":[p]},CONFIG,TODAY)["rows"][0]
        self.assertEqual(row["rehab_estimate"]["total_low"],594)
        self.assertEqual(row["scenarios"][0]["rehab"],10000)
        self.assertEqual(row["media_review"]["inspected_count"],0)
