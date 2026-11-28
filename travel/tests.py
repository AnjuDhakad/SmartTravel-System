import re
from html import unescape
from urllib.parse import parse_qs, urlparse
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from .routes import RouteAPIError, calculate_google_route
from .views import RAILRADAR_RATE_LIMIT_CACHE_KEY, railradar_get


class GoogleRoutesTests(SimpleTestCase):
    @override_settings(GOOGLE_MAPS_API_KEY="test-key")
    @patch("travel.routes.requests.post")
    def test_calculate_google_route_returns_route_and_sends_mode(
        self,
        post,
    ):
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "routes": [{
                "distanceMeters": 125000,
                "duration": "7200s",
                "polyline": {"encodedPolyline": "encoded-route"},
            }]
        }
        post.return_value = response

        route = calculate_google_route(
            "Bhopal",
            "Indore",
            "two_wheeler",
        )

        self.assertEqual(route["distanceMeters"], 125000)
        self.assertEqual(route["duration"], "7200s")
        self.assertEqual(
            post.call_args.kwargs["json"]["travelMode"],
            "TWO_WHEELER",
        )
        self.assertEqual(
            post.call_args.kwargs["headers"]["X-Goog-Api-Key"],
            "test-key",
        )

    @override_settings(GOOGLE_MAPS_API_KEY="")
    def test_missing_key_is_reported(self):
        with self.assertRaisesMessage(
            RouteAPIError,
            "Google Routes API key is not configured.",
        ):
            calculate_google_route("Bhopal", "Indore")

    @override_settings(GOOGLE_MAPS_API_KEY="test-key")
    @patch("travel.routes.requests.post")
    def test_google_error_is_reported(self, post):
        response = Mock()
        response.ok = False
        response.status_code = 403
        response.json.return_value = {
            "error": {
                "status": "PERMISSION_DENIED",
                "message": "Routes API has not been enabled.",
            }
        }
        post.return_value = response

        with self.assertRaisesMessage(
            RouteAPIError,
            "HTTP 403",
        ) as error:
            calculate_google_route("Bhopal", "Indore")
        self.assertIn("PERMISSION_DENIED", str(error.exception))
        self.assertIn("Routes API has not been enabled", str(error.exception))
        self.assertIn("billing is active", str(error.exception))

    @override_settings(GOOGLE_MAPS_API_KEY="secret-test-key")
    @patch("travel.routes.requests.post")
    def test_google_error_does_not_expose_api_key(self, post):
        response = Mock()
        response.ok = False
        response.status_code = 403
        response.json.return_value = {
            "error": {
                "status": "PERMISSION_DENIED",
                "message": "Invalid key secret-test-key.",
            }
        }
        post.return_value = response

        with self.assertRaises(RouteAPIError) as error:
            calculate_google_route("Bhopal", "Indore")

        self.assertNotIn("secret-test-key", str(error.exception))
        self.assertIn("[redacted]", str(error.exception))

    @override_settings(GOOGLE_MAPS_API_KEY="test-key")
    @patch("travel.routes.requests.post")
    def test_google_error_without_json_body_still_reports_http_status(
        self,
        post,
    ):
        response = Mock()
        response.ok = False
        response.status_code = 429
        response.json.side_effect = ValueError("not JSON")
        post.return_value = response

        with self.assertRaisesMessage(
            RouteAPIError,
            "HTTP 429",
        ) as error:
            calculate_google_route("Bhopal", "Indore")
        self.assertIn("quota may be exhausted", str(error.exception))
        self.assertEqual(error.exception.status_code, 429)


class RailRadarRateLimitTests(SimpleTestCase):
    @override_settings(TRAIN_API_KEY="test-key")
    @patch("travel.views.requests.get")
    def test_429_respects_cooldown_without_repeating_request(self, get):
        cache.delete(RAILRADAR_RATE_LIMIT_CACHE_KEY)
        self.addCleanup(cache.delete, RAILRADAR_RATE_LIMIT_CACHE_KEY)
        response = Mock(
            status_code=429,
            headers={"Retry-After": "120"},
        )
        get.return_value = response
        params = {"q": "Bhopal"}

        with self.assertRaises(requests.HTTPError) as first_error:
            railradar_get("/lookup/search/stations", params)

        self.assertIs(first_error.exception.response, response)

        with self.assertRaises(requests.HTTPError) as cooldown_error:
            railradar_get("/lookup/search/stations", params)

        self.assertEqual(cooldown_error.exception.response.status_code, 429)
        get.assert_called_once()


class TravelSearchComparisonIntegrationTests(SimpleTestCase):
    def test_booking_form_submits_distance_expected_by_booking_view(
        self,
    ):
        road = [{
            "mode": "car",
            "label": "Car",
            "distance_km": 125.0,
            "duration": "2 hr",
            "polyline": "abc",
            "estimated_fare": 1000,
        }]
        with patch("travel.views.get_road_routes", return_value=(road, "")), \
                patch("travel.views.get_train_routes", return_value=([], "none")), \
                patch("travel.views.get_flight_routes", return_value=[]):
            response = self.client.post(
                reverse("travel:travel_search"),
                {
                    "source": "Bhopal Central",
                    "destination": "Indore",
                    "date": "2099-01-01",
                    "time_from": "08:00",
                    "time_to": "20:00",
                    "passengers": "2",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertContains(
            response,
            'name="distance_km" id="book-distance" value="125.0"',
        )

    @override_settings(GOOGLE_MAPS_API_KEY="test-key")
    @patch("travel.views.calculate_google_route")
    def test_route_results_link_to_comparison_with_route_details(self, calculate):
        calculate.return_value = {
            "distanceMeters": 125000,
            "duration": "7200s",
            "polyline": {"encodedPolyline": "encoded-route"},
        }

        response = self.client.post(
            reverse("travel:travel_search"),
            {
                "source": "Bhopal Central",
                "destination": "Indore",
                "date": "",
                "time": "",
                "passengers": "2",
                "transport": "car",
            },
        )

        self.assertEqual(response.status_code, 200)
        match = re.search(
            r'href="([^"]*/compare/\?[^"]+)"',
            response.content.decode(),
        )
        self.assertIsNotNone(match)
        query = parse_qs(urlparse(unescape(match.group(1))).query)
        self.assertEqual(query["origin"], ["Bhopal Central"])
        self.assertEqual(query["destination"], ["Indore"])
        self.assertEqual(query["distance"], ["125.0"])
        self.assertEqual(query["passengers"], ["2"])


class TrainFlightCompareButtonTests(SimpleTestCase):
    """The 'Compare Train & Flight' button only appears for routes of 300 km or more."""

    def _search(self, distance_km):
        road = [{"mode": "car", "label": "Car", "distance_km": distance_km,
                 "duration": "2 hr", "polyline": "abc", "estimated_fare": 1000}]
        with patch("travel.views.get_road_routes", return_value=(road, "")), \
                patch("travel.views.get_train_routes", return_value=([], "none")), \
                patch("travel.views.get_flight_routes", return_value=[]):
            return self.client.post(reverse("travel:travel_search"), {
                "source": "Bhopal", "destination": "Delhi", "date": "2099-01-01",
                "time_from": "08:00", "time_to": "20:00", "passengers": "2",
            }).content.decode()

    def test_button_shown_for_long_routes(self):
        html = self._search(780.5)
        self.assertIn("compare-train-flight-button", html)
        self.assertIn("/compare/train-vs-flight/?origin=Bhopal", html)

    def test_button_hidden_for_short_routes(self):
        self.assertNotIn("compare-train-flight-button", self._search(120.0))


class BookTicketViewTests(SimpleTestCase):
    def test_booking_options_receives_selected_transport(self):
        response = self.client.get(
            reverse("travel:book_ticket"),
            {
                "source": "Bhopal",
                "destination": "Mumbai",
                "transport": "train",
                "distance_km": "841.5",
                "passengers": "1",
                "date": "2099-01-01",
                "time_from": "08:00",
                "time_to": "19:27",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "booking_options.html")
        self.assertEqual(response.context["transport"], "train")
        self.assertContains(response, "IRCTC")
