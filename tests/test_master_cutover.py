import unittest
from end_to_end import GoogleSheets, MASTER_ID, TEST_ID
from replay_sheet_plan import prepare_test_replay

class MasterCutoverTests(unittest.TestCase):
    def test_master_writer_locked(self):
        client=GoogleSheets(MASTER_ID,"offline_test_token")
        with self.assertRaises(PermissionError):client.apply([])
        with self.assertRaises(PermissionError):client.log(["test"])
        with self.assertRaises(ValueError):GoogleSheets("1OTdmnO-JEY3KsLXBw1_OFsAbKOkkAY50nZJq4j4UqQw","offline_test_token")
    def test_historical_replay_not_applyable(self):
        self.assertEqual(MASTER_ID,TEST_ID)
        self.assertFalse(prepare_test_replay()["live_apply_allowed"])
