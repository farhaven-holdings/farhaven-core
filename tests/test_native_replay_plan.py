import unittest
from replay_sheet_plan import prepare_test_replay
class NativeReplayPlanTest(unittest.TestCase):
    def test_native_snapshot_plan_is_test_only_and_preserves_existing_rows(self):
        r=prepare_test_replay()
        self.assertTrue(r["historical_replay"])
        rows={x["address"]:x for x in r["refreshed"]}
        self.assertIn("505 Forest St",rows)
        self.assertIn("17410 Toepfer Dr",rows)
        self.assertTrue(all(x["expected"]["existing"] for x in r["refreshed"]))
        self.assertFalse(any(u["sheet"]=="BEST OPPORTUNITIES" for u in r["plan"]["updates"]))
