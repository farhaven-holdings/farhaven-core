import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from test_publication import STAMP,STATUS,listing,snapshot
from recheck_backlog import recheck_queue,LEAD_HEADER
from run import run

def observation(**kw):
    return prop(status_evidence=[STATUS|kw])

class ReconciliationTests(unittest.TestCase):
    def test_newer_price_reunderwritten_not_reuse_manual_scenario(self):
        p=listing(asking_price=145000,scenarios=[scenario(price=145000)],status_evidence=[])
        o=observation(price=139000)
        r=run({"properties":[p],"listing_observations":[o],"scanned_at":STAMP},CONFIG,TODAY)
        row=r["rows"][0]
        self.assertEqual(row["property"]["asking_price"],139000)
        self.assertEqual(row["property"]["prior_asking_price"],145000)
        self.assertEqual(row["scenarios"],[])
        self.assertTrue(row["property"]["superseded_scenarios"])
        self.assertTrue(row["screening_scenarios"])
    def test_newer_offmarket_blocks_underwriting(self):
        old=listing(status_evidence=[STATUS|{"event_at":"2026-11-20T12:00:00-05:00"}])
        r=run({"properties":[old],"listing_observations":[observation(status="off_market")],"scanned_at":STAMP},CONFIG,TODAY)
        self.assertEqual(r["rows"][0]["status"],"archived")
        self.assertFalse(r["shortlist"])
    def test_bedroom_conflict_not_assumed(self):
        p=listing(status_evidence=[])
        r=run({"properties":[p],"listing_observations":[observation(bedrooms=4)],"scanned_at":STAMP},CONFIG,TODAY)
        self.assertEqual(r["rows"][0]["status"],"review")
        self.assertFalse(r["shortlist"])
    def test_stale_observation_does_not_change_ask(self):
        p=listing(status_evidence=[])
        r=run({"properties":[p],"listing_observations":[observation(price=10000,checked_at="2026-11-20T12:00:00-05:00",event_at="2026-11-19T12:00:00-05:00")],"scanned_at":STAMP},CONFIG,TODAY)
        self.assertEqual(r["rows"][0]["property"]["asking_price"],120000)
        self.assertEqual(r["rows"][0]["status"],"review")

class BacklogTests(unittest.TestCase):
    def snap(self):
        s=snapshot()
        s["listing_status"]=[list(LEAD_HEADER),["Unverified","Historical - Reverify"]]
        s["complete_ranges"]=True
        return s
    def test_unexamined_legacy_record_stays_in_queue(self):
        s=self.snap()
        r=run({"properties":[],"watchlist_snapshot":s,"scanned_at":STAMP},CONFIG,TODAY)
        self.assertFalse(r["recheck_coverage"]["complete"])
        self.assertFalse(r["watchlist_preview"]["safe_to_replace_best"])
        self.assertEqual(r["recheck_coverage"]["recheck_queue"][0]["property_id"],"old-id")
        self.assertFalse(r["recheck_coverage"]["recheck_queue"][0]["archive_allowed"])
    def test_verified_record_complete(self):
        r=run({"properties":[listing()],"watchlist_snapshot":self.snap(),"scanned_at":STAMP},CONFIG,TODAY)
        self.assertTrue(r["recheck_coverage"]["complete"])
        self.assertTrue(r["watchlist_preview"]["safe_to_replace_best"])
    def test_missing_full_range_assertion_blocks(self):
        s=self.snap()
        s.pop("complete_ranges")
        with self.assertRaises(ValueError):
            recheck_queue(run({"properties":[]},CONFIG,TODAY),s,STAMP)
    def test_closed_not_rechecked_unless_still_in_best(self):
        s=self.snap()
        s["listing_status"][1][0]="Sold"
        r=recheck_queue(run({"properties":[]},CONFIG,TODAY),s,STAMP)
        self.assertTrue(r["complete"])
