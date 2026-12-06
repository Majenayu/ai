import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import ToolError, create_registry
from tools import maps


class MapToolTests(unittest.TestCase):
    def setUp(self):
        maps._last_nominatim_request = 0.0

    def test_geocode_uses_descriptive_user_agent_and_rate_limits(self):
        response = Mock()
        response.json.return_value = [{
            "lat": "47.6",
            "lon": "-122.3",
            "display_name": "Seattle, Washington, USA",
        }]
        with (
            patch.object(maps.requests, "get", return_value=response) as get,
            patch.object(maps.time, "monotonic", side_effect=[10.0, 10.0, 10.3, 11.0]),
            patch.object(maps.time, "sleep") as sleep,
        ):
            first = maps.geocode("Seattle")
            second = maps.geocode("Seattle")

        self.assertIn("47.60000, -122.30000", first)
        self.assertIn("Seattle", second)
        self.assertEqual(get.call_count, 2)
        self.assertIn("SundayAssistant", get.call_args.kwargs["headers"]["User-Agent"])
        sleep.assert_called_once()
        self.assertAlmostEqual(sleep.call_args.args[0], 0.7)

    def test_directions_geocode_both_ends_and_returns_osrm_summary(self):
        with (
            patch.object(
                maps, "_nominatim_search",
                side_effect=[
                    {"lat": 47.6, "lon": -122.3, "name": "Start"},
                    {"lat": 47.7, "lon": -122.4, "name": "End"},
                ],
            ),
            patch.object(
                maps, "_get_json",
                return_value={"code": "Ok", "routes": [{"distance": 12345, "duration": 1800}]},
            ) as get_json,
        ):
            result = maps.directions("Start", "End")

        self.assertEqual(result, "The driving route is about 12.3 kilometers and 30 minutes.")
        self.assertIn("-122.3,47.6;-122.4,47.7", get_json.call_args.args[0])

    def test_nearby_search_sends_bounded_overpass_query_and_user_agent(self):
        response = Mock()
        response.json.return_value = {
            "elements": [
                {"tags": {"name": "Cafe One"}},
                {"tags": {"name": "Cafe Two"}},
            ]
        }
        with (
            patch.object(
                maps, "_nominatim_search",
                return_value={"lat": 47.6, "lon": -122.3, "name": "Seattle"},
            ),
            patch.object(maps.requests, "post", return_value=response) as post,
        ):
            result = maps.nearby_search("Seattle", "cafe", radius_m=500)

        self.assertEqual(result, "Nearby cafes: Cafe One, Cafe Two.")
        query = post.call_args.kwargs["data"]["data"]
        self.assertIn("around:500,47.6,-122.3", query)
        self.assertIn("[amenity=cafe]", query)
        self.assertIn("SundayAssistant", post.call_args.kwargs["headers"]["User-Agent"])

    def test_registry_rejects_unbounded_or_unknown_nearby_arguments(self):
        registry = create_registry()
        with self.assertRaises(ToolError):
            registry.run("find_nearby", {"place": "Seattle", "category": "cafe", "radius_m": 9000})
        with self.assertRaises(ToolError):
            registry.run("find_nearby", {"place": "Seattle", "category": "private_home"})


if __name__ == "__main__":
    unittest.main()
