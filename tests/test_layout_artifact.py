import tempfile
import unittest
from pathlib import Path
from copy import deepcopy
from test_media_rehab import PNG
from test_practical_layout import bath
from layout_artifact import render,digest

class LayoutArtifactTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source=Path(self.tmp.name)/"original.png"
        self.source.write_bytes(PNG)
        h=digest(PNG)
        self.output=Path(self.tmp.name)/"annotated.svg"
        self.spec={"source_type":"upload","source_ref":"test fixture","source_sha256":h,
                   "width":1,"height":1,"observation":{"basis":"direct_visual","sha256":h,"observation":"fixture"},
                   "proposals":[{**bath("main_living_level"),"location":"fixture shared hall",
                    "evidence_refs":["image-"+h],"zone":{"x":.1,"y":.1,"width":.3,"height":.3,"label":"Option A"}}]}
    def test_local_verified_not_delivered(self):
        result=render(self.source,self.output,self.spec)
        self.assertTrue(self.output.is_file())
        self.assertEqual(digest(self.output.read_bytes()),result["annotation_sha256"])
        self.assertFalse(result["delivery_verified"])
        self.assertEqual(result["status"],"local_annotation_verified")
    def test_missing_visual_hash_rejected(self):
        self.spec["observation"]["sha256"]="wrong"
        with self.assertRaises(ValueError): render(self.source,self.output,self.spec)
    def test_impractical_proposal_rejected(self):
        self.spec["proposals"][0]["practicality"]["preserves_paying_rooms"]=False
        with self.assertRaises(ValueError): render(self.source,self.output,self.spec)
    def test_wrong_source_rejected(self):
        self.spec["source_sha256"]="wrong"
        with self.assertRaises(ValueError): render(self.source,self.output,self.spec)
    def test_missing_output_cannot_be_claimed(self):
        self.spec["proposals"]=[]
        with self.assertRaises(ValueError): render(self.source,self.output,self.spec)
        self.assertFalse(self.output.exists())
