import json
import unittest
from test_pipeline import CONFIG,TODAY,prop
from test_candidate_sync import CandidateSyncTests
from test_publication import STAMP
from filter_deals import property_key
from listing_photos import from_listing_html,provider_photo,valid_photo,photo_url
from photo_backfill import plan
from run import run
from candidate_sync import plan_candidate_writes,verify_candidate_readback
from zillow_adapter import normalize_search

IMG="https://images.example.com/listings/home.webp"
SOURCE="https://listings.example.com/property/123"
def html(address="123 Test Ave"):
    return '<script type="application/ld+json">'+json.dumps({"@type":"SingleFamilyResidence","address":{"streetAddress":address,"addressLocality":"Warren","addressRegion":"MI","postalCode":"48089"},"image":[IMG]})+'</script>'
def pictured(p):
    p={**p,"listing_url":SOURCE}
    p["photo_evidence"]=provider_photo({"photos":[{"url":IMG}]},p,TODAY)
    return p

class ListingPhotoTests(unittest.TestCase):
    def test_zillow_field_preservation_and_missing(self):
        record={"formattedAddress":{"line1":"123 Test Ave","city":"Warren","stateOrProvince":"MI","postalCode":"48089"},"bedroomCount":5,"homeDetailsPageUrl":"https://www.zillow.com/homedetails/test/","primaryPhotoUrl":IMG}
        def norm():return normalize_search({"results":[{"type":"property","result":record}]},TODAY,True)["properties"][0]
        self.assertEqual(valid_photo(norm(),TODAY)["image_url"],IMG)
        del record["primaryPhotoUrl"]
        self.assertNotIn("photo_evidence",norm())
    def test_exact_structured_identity_not_og_or_wrong_address(self):
        p=prop()
        self.assertEqual(from_listing_html(p,html(),SOURCE,TODAY.isoformat())["image_url"],IMG)
        self.assertIsNone(from_listing_html(p,html("124 Test Ave"),SOURCE,TODAY.isoformat()))
        self.assertIsNone(from_listing_html(p,'<meta property="og:image" content="'+IMG+'">',SOURCE,TODAY.isoformat()))
        for url in ("http://images.example.com/home.jpg","https://images.example.com/placeholder.jpg","https://images.example.com/home.jpg?token=secret","https://example.com/page"):
            self.assertIsNone(photo_url(url))
    def test_backfill_only_missing_and_identity_matched(self):
        p=pictured(prop())
        target={**p,"id":"old-id","photo_value":"","availability":"Unverified","stage":"BEST","owner_status":"Interested"}
        doc={"observed_on":TODAY.isoformat(),"targets":[target],"properties":[p]}
        result=plan(doc)
        self.assertEqual(result["updates"][0]["id"],"old-id")
        self.assertEqual(result["updates"][0]["column"],"AR")
        target["photo_value"]="Manual gallery note"
        self.assertFalse(plan(doc)["updates"])
        target["photo_value"]="";target["owner_status"]="Pass"
        self.assertFalse(plan(doc)["updates"])
    def test_existing_best_or_manual_financials_still_accept_only_photo(self):
        sn=CandidateSyncTests().snapshot();sn["deals_grid"][0][43]="Photos / Video"
        p=pictured(prop())
        result=run({"properties":[p]},CONFIG,TODAY)
        a=plan_candidate_writes(result,CONFIG,sn,STAMP)
        self.assertEqual([(u["row"],u["column"],u["value"]) for u in a["updates"]],[(2,44,IMG)])
        self.assertEqual(a["expected_photos"][0]["id"],"old-id")
        sn["deals_grid"][1][43]=IMG
        self.assertTrue(verify_candidate_readback(a,sn["deals_grid"]))
        self.assertFalse(plan_candidate_writes(result,CONFIG,sn,STAMP)["updates"])
    def test_new_candidate_photo_and_no_gallery_claim(self):
        sn=CandidateSyncTests().snapshot();sn["deals_grid"][0][43]="Photos / Video"
        p=pictured(prop(address="124 Test Ave"))
        r=run({"properties":[p]},CONFIG,TODAY)
        a=plan_candidate_writes(r,CONFIG,sn,STAMP)
        self.assertEqual(r["listing_photo_report"]["with_photo"],1)
        self.assertTrue(any(u["column"]==44 and u["value"]==IMG for u in a["updates"]))
        self.assertTrue(any(u["column"]==61 and u["value"]=="Not reviewed" for u in a["updates"]))
