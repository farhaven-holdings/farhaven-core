import tempfile
import unittest
from pathlib import Path
from test_media_rehab import PNG
from test_optimize import test_property,SCOPE,OBS
from test_pipeline import CONFIG,TODAY
from media_intake import register_image
from media_review import review_media
from run import run

class MediaIntakeTests(unittest.TestCase):
    def test_register_bytes_from_authorized_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"image.png";p.write_bytes(PNG)
            m=register_image(p,source_type="drive",source_ref="fixture-image-id",kind="photo")
            self.assertEqual(m["width"],1);self.assertEqual(m["height"],1)
            self.assertTrue(m["id"].endswith(m["sha256"]))
            self.assertEqual(m["byte_count"],len(PNG))
            obs={"media_id":m["id"],"basis":"direct_visual","observation":"synthetic test","sha256":m["sha256"]}
            self.assertEqual(review_media([m],[obs])["review_status"],"agent_reported_partial")
            self.assertEqual(review_media([m],[obs],True)["review_status"],"agent_reported_complete")
            self.assertEqual(review_media([m],[{**obs,"sha256":"wrong"}],True)["inspected_count"],0)
    def test_html_error_page_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"image.png";p.write_text("<html>Forbidden</html>")
            with self.assertRaises(ValueError):
                register_image(p,source_type="listing_gallery",source_ref="fixture",kind="photo")
    def test_single_screenshot_never_implies_complete_scope(self):
        p=test_property(rehab_scope=SCOPE,rehab_contingency_rate=.1,rent_ready_scope_complete=True,media_inventory_complete=False)
        r=run({"properties":[p]},CONFIG,TODAY)
        self.assertEqual(r["rows"][0]["media_review"]["review_status"],"agent_reported_partial")
        self.assertFalse(r["improvement_queue"])
