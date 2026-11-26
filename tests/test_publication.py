import unittest
from copy import deepcopy
from test_pipeline import CONFIG,TODAY,prop,scenario
from run import run
from publication import plan
from watchlist_plan import sheet_preview,DEALS_HEADER,STATUS_HEADER,BEST_HEADER
from zillow_adapter import normalize_search

STAMP="2026-11-26T14:00:00-05:00"
URL="https://example.com/listing/123"
STATUS={"source_type":"broker","retrieval_method":"live_listing_page","status":"active",
        "checked_at":"2026-11-26T13:55:00-05:00","event_at":"2026-11-25T12:00:00-05:00","price":120000,"url":URL}

def listing(**kw):
    return prop(listing_url=URL,status_evidence=[STATUS.copy()],scenarios=[scenario()])|kw

def snapshot(owner="Interested"):
    return {"read_at":"2026-11-26T13:50:00-05:00",
            "deals_identity":[list(DEALS_HEADER),["old-id","123 Test Ave","Warren","Macomb","48089"]],
            "deals_status":[list(STATUS_HEADER),["",owner]],
            "best":[list(BEST_HEADER)]}

class PublicationTests(unittest.TestCase):
    def test_realistic_preliminary_plan_preserves_id_and_owner(self):
        result=run({"properties":[listing()]},CONFIG,TODAY)
        preview=sheet_preview(result,CONFIG,snapshot(),STAMP)
        self.assertTrue(preview["approved"])
        self.assertFalse(preview["write_performed"])
        self.assertEqual(preview["best_preview"][1][-1],"old-id")
        self.assertEqual(preview["best_preview"][1][1],"Interested")
        self.assertIn("HYPERLINK",preview["best_preview"][1][0])
        self.assertFalse(preview["publish_best"][0]["buy_ready"])
        self.assertFalse(preview["publish_email"])

    def test_pass_is_not_resurrected(self):
        result=run({"properties":[listing()]},CONFIG,TODAY)
        preview=sheet_preview(result,CONFIG,snapshot("Pass"),STAMP)
        self.assertEqual(preview["archive_preview"][0]["existing_id"],"old-id")
        self.assertFalse(preview["publish_best"])

    def test_best_dropdown_overrides_persisted(self):
        sn=snapshot()
        row=[""]*16
        row[0]="123 Test Ave";row[1]="Pass";row[15]="old-id"
        sn["best"].append(row)
        self.assertFalse(sheet_preview(run({"properties":[listing()]},CONFIG,TODAY),CONFIG,sn,STAMP)["publish_best"])

    def test_no_fresh_proof_no_publication(self):
        result=run({"properties":[listing(status_evidence=[])]},CONFIG,TODAY)
        preview=sheet_preview(result,CONFIG,snapshot(),STAMP)
        self.assertEqual(preview["quarantine"][0]["reason"],"no_fresh_status_evidence")

    def test_no_owner_snapshot_fails_closed(self):
        self.assertFalse(plan(run({"properties":[listing()]},CONFIG,TODAY),CONFIG,STAMP)["approved"])

    def test_stale_ask_blocks(self):
        p=listing(status_evidence=[STATUS|{"price":139000}])
        report=sheet_preview(run({"properties":[p]},CONFIG,TODAY),CONFIG,snapshot(),STAMP)
        self.assertFalse(report["publish_best"])

    def test_same_recent_event_price_conflict(self):
        p=listing(status_evidence=[STATUS,STATUS|{"price":139000}])
        report=sheet_preview(run({"properties":[p]},CONFIG,TODAY),CONFIG,snapshot(),STAMP)
        self.assertEqual(report["quarantine"][0]["reason"],"conflicting_latest_price")

    def test_newer_inactive_source_blocks_pretty_math(self):
        old=STATUS|{"event_at":"2026-11-20T12:00:00-05:00"}
        inactive=STATUS|{"status":"off_market","event_at":"2026-11-25T12:00:00-05:00"}
        report=sheet_preview(run({"properties":[listing(status_evidence=[old,inactive])]},CONFIG,TODAY),CONFIG,snapshot(),STAMP)
        self.assertFalse(report["publish_best"])
        self.assertEqual(report["archive_preview"][0]["reason"],"off_market")

    def test_math_tampering_blocks(self):
        result=run({"properties":[listing()]},CONFIG,TODAY)
        result["rows"][0]["scenarios"][0]["net_monthly_cash_flow"]+=1000
        self.assertFalse(sheet_preview(result,CONFIG,snapshot(),STAMP)["publish_best"])

    def test_unconfirmed_inactive_not_archive(self):
        result=run({"properties":[listing(status="off_market",status_evidence=[])]},CONFIG,TODAY)
        report=sheet_preview(result,CONFIG,snapshot(),STAMP)
        self.assertFalse(report["archive"])
        self.assertTrue(report["quarantine"])

    def test_stale_owner_read_stops(self):
        sn=snapshot();sn["read_at"]="2026-11-26T12:00:00-05:00"
        with self.assertRaises(ValueError):
            sheet_preview(run({"properties":[listing()]},CONFIG,TODAY),CONFIG,sn,STAMP)

    def test_schema_change_stops(self):
        sn=snapshot();sn["deals_identity"][0][0]="Wrong"
        with self.assertRaises(ValueError):
            sheet_preview(run({"properties":[listing()]},CONFIG,TODAY),CONFIG,sn,STAMP)

class ZillowAdapterTests(unittest.TestCase):
    def test_connector_response_shape(self):
        payload={"structuredContent":{"results":[{"type":"property","result":{
            "formattedAddress":{"line1":"123 Test Ave","city":"Warren","stateOrProvince":"MI","postalCode":"48089"},
            "homeType":"singleFamily","bedroomCount":5,"bathroomCount":2,"livingAreaSquareFeet":1600,
            "price":{"filteredPrice":120000},"homeDetailsPageUrl":"https://www.zillow.com/homedetails/test/"}}]}}
        p=normalize_search(payload,TODAY,True)["properties"][0]
        self.assertEqual(p["asking_price"],120000)
        self.assertTrue(p["availability_requires_verification"])
        self.assertNotIn("legal_paying_beds",p)
        self.assertNotIn("media_manifest",p)
        self.assertEqual(normalize_search(payload,TODAY)["properties"][0]["status"],"unknown")
        result=run({"zillow_search":payload,"zillow_active_filter":True},CONFIG,TODAY)
        self.assertEqual(result["discovery_counts"],{"candidate":1})
        self.assertTrue(result["screening_shortlist"])
        self.assertFalse(result["shortlist"])

    def test_state_alias_and_zip_plus_four(self):
        from filter_deals import property_key
        self.assertEqual(property_key(prop()),property_key(prop(state="Michigan",zip="48089-1234")))
