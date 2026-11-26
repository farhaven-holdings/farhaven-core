import io
import json
import unittest
from datetime import date
from unittest.mock import patch
from rentcast import normalize, fetch_page
from filter_deals import screen
from test_pipeline import CONFIG, TODAY

RAW = {"id":"123-Test-Ave,-Warren,-MI-48089", "addressLine1":"123 Test Ave",
       "city":"Warren","state":"MI","zipCode":"48089","bedrooms":5,
       "bathrooms":2,"propertyType":"Single Family","price":120000,
       "status":"Active","lastSeenDate":"2026-11-26T10:00:00Z"}

class Response(io.StringIO):
    headers = {"X-Total-Count":"501"}

class RentCastTests(unittest.TestCase):
    def test_normalization(self):
        p = normalize(RAW, TODAY)
        self.assertEqual(p["estimated_paying_beds"],5)
        self.assertNotIn("legal_paying_beds",p)
        self.assertIsNone(p["listing_url"])
        self.assertEqual(screen(p, CONFIG, TODAY)["status"],"candidate")

    def test_stale_provider_status_is_discovery_only(self):
        p = normalize(RAW | {"lastSeenDate":"2026-11-01T10:00:00Z"}, TODAY)
        self.assertEqual(screen(p,CONFIG,TODAY)["status"],"candidate")
        self.assertEqual(p["provider_last_seen_age_days"],25)
        self.assertTrue(p["availability_requires_verification"])
        self.assertEqual(screen(p,CONFIG,TODAY)["reason"],"provider_active_requires_verification")

    def test_inactive_not_sold(self):
        p = normalize(RAW | {"status":"Inactive"},TODAY)
        self.assertEqual(p["status"],"off_market")

    def test_unit_identity(self):
        self.assertEqual(normalize(RAW | {"addressLine2":"Unit B"}, TODAY)["address"],"123 Test Ave Unit B")

    def test_land_not_qualified(self):
        p = normalize(RAW | {"propertyType":"Land"},TODAY)
        self.assertEqual(screen(p,CONFIG,TODAY)["status"],"review")

    @patch("rentcast.urlopen")
    def test_zero_budget_no_network(self, opener):
        with self.assertRaises(ValueError):
            fetch_page("Warren",0)
        opener.assert_not_called()

    @patch("rentcast.urlopen")
    def test_missing_secret_no_network(self, opener):
        with patch.dict("os.environ",{},clear=True):
            with self.assertRaises(ValueError):
                fetch_page("Warren",1)
        opener.assert_not_called()

    @patch("rentcast.urlopen")
    def test_single_request_no_auto_pagination(self, opener):
        opener.return_value = Response(json.dumps([RAW]))
        with patch.dict("os.environ",{"RENTCAST_API_KEY":"mock-key"}):
            result = fetch_page("Warren",2,limit=500)
        self.assertEqual(result["remaining_calls"],1)
        self.assertTrue(result["has_more"])
        self.assertEqual(result["total_count"],501)
        opener.assert_called_once()
        request = opener.call_args.args[0]
        self.assertIn("city=Warren",request.full_url)
        self.assertIn("status=Active",request.full_url)
        self.assertEqual(request.get_header("X-api-key"),"mock-key")
