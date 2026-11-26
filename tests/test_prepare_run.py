import unittest
from test_pipeline import CONFIG,TODAY,prop,scenario
from test_publication import STAMP,listing
from test_audit_sync import full_snapshot
from test_media_rehab import RATES
from prepare_run import prepare

class RunnerTests(unittest.TestCase):
    def test_full_shadow_package(self):
        sn=full_snapshot()
        payload={"scanned_at":STAMP,"properties":[listing()],"watchlist_snapshot":sn,
                 "source_coverage":[{"source":"synthetic fixture","count":1}]}
        r=prepare(payload,CONFIG,RATES)
        self.assertEqual(r["mode"],"shadow_only")
        self.assertTrue(r["write_plan"]["ready"],r["write_plan"])
        self.assertTrue(r["requests"])
        self.assertFalse(r["published"])
        self.assertFalse(r["email_sent"])
        self.assertEqual(r["scan_id"],prepare(payload,CONFIG,RATES)["scan_id"])
        self.assertEqual(len(r["calculation_records"]),1)
    def test_no_sheet_snapshot_no_write(self):
        r=prepare({"scanned_at":STAMP,"properties":[prop()]},CONFIG,RATES)
        self.assertTrue(r["calculation_records"])
        self.assertFalse(r["write_plan"]["ready"])
        self.assertFalse(r["requests"])
    def test_missing_scan_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            prepare({"properties":[]},CONFIG,RATES)
