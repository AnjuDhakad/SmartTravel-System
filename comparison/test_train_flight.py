from unittest import mock

from django.test import SimpleTestCase
from django.urls import reverse

from .distance import RouteDistance
from .services import (
    ComparisonError, TRAIN_CLASSES, compare_train_vs_flight, format_minutes,
)


class TrainFlightLogicTests(SimpleTestCase):
    def test_returns_both_options_and_four_rows(self):
        r = compare_train_vs_flight(800)
        self.assertEqual((r.train.mode, r.flight.mode), ("train", "flight"))
        self.assertEqual([row.key for row in r.rows], ["cost", "time", "co2", "comfort"])
        self.assertEqual(r.train_wins + r.flight_wins, 4)  # no ties with default config

    def test_train_is_cheaper_and_greener_flight_is_faster(self):
        r = compare_train_vs_flight(800)
        rows = {row.key: row.winner for row in r.rows}
        self.assertEqual(rows["cost"], "train")
        self.assertEqual(rows["co2"], "train")
        self.assertEqual(rows["time"], "flight")

    def test_priority_changes_the_winner(self):
        self.assertEqual(compare_train_vs_flight(800, "cheapest").winner.mode, "train")
        self.assertEqual(compare_train_vs_flight(800, "fastest").winner.mode, "flight")
        self.assertEqual(compare_train_vs_flight(800, "eco").winner.mode, "train")

    def test_winner_has_the_higher_score(self):
        r = compare_train_vs_flight(500, "balanced")
        other = r.flight if r.winner is r.train else r.train
        self.assertGreaterEqual(r.winner.score, other.score)

    def test_train_class_changes_fare_and_comfort(self):
        sl = compare_train_vs_flight(800, train_class="SL").train
        first = compare_train_vs_flight(800, train_class="1A").train
        self.assertLess(sl.cost, first.cost)
        self.assertLess(sl.comfort, first.comfort)

    def test_class_options_cover_every_class(self):
        r = compare_train_vs_flight(800)
        self.assertEqual([c["code"] for c in r.class_options], list(TRAIN_CLASSES))
        for c in r.class_options:
            self.assertEqual(c["cheaper_than_flight"], c["saving_vs_flight"] > 0)
            self.assertEqual(c["difference"], abs(c["saving_vs_flight"]))

    def test_costs_scale_with_travellers(self):
        one = compare_train_vs_flight(800, passengers=1)
        three = compare_train_vs_flight(800, passengers=3)
        self.assertAlmostEqual(three.train.cost, one.train.cost * 3)
        self.assertAlmostEqual(three.flight.cost, one.flight.cost * 3)

    def test_time_breakdown_adds_up(self):
        r = compare_train_vs_flight(800)
        for b, opt in zip(r.breakdown, (r.train, r.flight)):
            self.assertEqual(b["ride_min"] + b["wait_min"], b["total_min"])
            self.assertEqual(b["total_min"], opt.time_min)
        self.assertLessEqual(max(b["ride_pct"] + b["wait_pct"] for b in r.breakdown), 100.1)

    def test_cost_per_hour_saved(self):
        r = compare_train_vs_flight(800)
        expected = r.extra_cost / (r.time_saved_min / 60)
        self.assertAlmostEqual(r.cost_per_hour_saved, expected)

    def test_reasons_mention_the_priority(self):
        r = compare_train_vs_flight(800, "eco")
        self.assertIn("eco-friendly", r.reasons[0])
        self.assertGreaterEqual(len(r.reasons), 2)

    def test_boundaries(self):
        compare_train_vs_flight(300)
        compare_train_vs_flight(4000)

    def test_too_short_for_flight(self):
        with self.assertRaisesMessage(ComparisonError, "300 km"):
            compare_train_vs_flight(250)

    def test_too_long_for_train(self):
        with self.assertRaisesMessage(ComparisonError, "4000 km"):
            compare_train_vs_flight(5000)

    def test_bad_inputs(self):
        for args in [(0,), ("abc",), (800, "nope"), (800, "balanced", 0), (800, "balanced", 1, "ZZ")]:
            with self.subTest(args=args), self.assertRaises(ComparisonError):
                compare_train_vs_flight(*args)

    def test_train_class_is_case_insensitive(self):
        self.assertEqual(compare_train_vs_flight(800, train_class="2a").train_class, "2A")

    def test_as_dict_is_json_friendly(self):
        import json
        data = compare_train_vs_flight(800).as_dict()
        json.dumps(data)
        self.assertIn(data["winner"], ("train", "flight"))
        self.assertEqual(len(data["rows"]), 4)

    def test_format_minutes(self):
        self.assertEqual(format_minutes(90), "1h 30m")
        self.assertEqual(format_minutes(120), "2h")
        self.assertEqual(format_minutes(45), "45m")


class TrainFlightViewTests(SimpleTestCase):
    url = "comparison:train_flight"

    def test_page_loads_without_params(self):
        resp = self.client.get(reverse(self.url))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Train vs Flight")
        self.assertNotContains(resp, "BETTER MATCH")

    @mock.patch("comparison.views._live_options", return_value=None)
    def test_page_shows_comparison_for_manual_distance(self, _live):
        resp = self.client.get(reverse(self.url),
                               {"origin": "Bhopal", "destination": "Delhi", "distance": 780})
        self.assertContains(resp, "BETTER MATCH")
        self.assertContains(resp, "Side by side")
        self.assertContains(resp, "Where does the time go?")
        self.assertContains(resp, "Train class vs the flight")

    @mock.patch("comparison.views._live_options", return_value=None)
    def test_page_shows_error_for_short_route(self, _live):
        resp = self.client.get(reverse(self.url), {"origin": "A", "destination": "B", "distance": 100})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "300 km")
        self.assertNotContains(resp, "BETTER MATCH")

    @mock.patch("comparison.views._live_options")
    def test_page_renders_live_options(self, live):
        live.return_value = {
            "trains": [{"train_number": "12002", "train_name": "Shatabdi", "departure": "06:00",
                        "arrival": "14:00", "duration": "8 hr", "estimated_fare": 900}],
            "flights": [{"airline": "IndiGo", "flight_number": "6E123", "departure_time": "07:00",
                         "arrival_time": "08:45", "duration": "1 hr 45 min", "fare": 5200}],
            "notes": [],
        }
        resp = self.client.get(reverse(self.url),
                               {"origin": "Bhopal", "destination": "Delhi", "distance": 780})
        self.assertContains(resp, "Live options found")
        self.assertContains(resp, "Shatabdi")
        self.assertContains(resp, "IndiGo")

    @mock.patch("comparison.views.get_route_distance")
    @mock.patch("comparison.views._live_options", return_value=None)
    def test_page_uses_automatic_distance(self, _live, dist):
        dist.return_value = RouteDistance(780.0, "road", "Bhopal", "Delhi")
        resp = self.client.get(reverse(self.url), {"origin": "Bhopal", "destination": "Delhi"})
        self.assertContains(resp, "OpenStreetMap")
        self.assertEqual(resp.context["result"].distance_km, 780.0)

    @mock.patch("comparison.views._live_options", return_value=None)
    def test_train_class_and_priority_are_respected(self, _live):
        resp = self.client.get(reverse(self.url), {"origin": "A", "destination": "B", "distance": 780,
                                                  "train_class": "1A", "priority": "cheapest"})
        r = resp.context["result"]
        self.assertEqual(r.train_class, "1A")
        self.assertEqual(r.priority, "cheapest")

    def test_api_returns_json(self):
        resp = self.client.get(reverse("comparison:train_flight_api"),
                               {"distance": 780, "passengers": 2, "priority": "fastest"})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["winner"], "flight")
        self.assertEqual(data["passengers"], 2)
        self.assertEqual(data["distance_source"], "manual")

    def test_api_returns_400_for_bad_input(self):
        resp = self.client.get(reverse("comparison:train_flight_api"), {"distance": 100})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("error", resp.json())


class LiveOptionsTests(SimpleTestCase):
    def test_returns_none_without_places(self):
        from .views import _live_options
        self.assertIsNone(_live_options("", "Delhi", ""))

    def test_never_raises_when_integrations_fail(self):
        from .views import _live_options
        with mock.patch("travel.views.get_train_routes", side_effect=RuntimeError("boom")), \
                mock.patch("travel.views.get_flight_routes", side_effect=RuntimeError("boom")):
            live = _live_options("Bhopal", "Delhi", "2026-12-01")
        self.assertEqual(live["trains"], [])
        self.assertEqual(live["flights"], [])
        self.assertTrue(live["notes"])

    def test_invalid_date_is_dropped_before_calling_api(self):
        from .views import _live_options
        with mock.patch("travel.views.get_train_routes", return_value=([], "none")) as t, \
                mock.patch("travel.views.get_flight_routes", return_value=[]):
            _live_options("Bhopal", "Delhi", "not-a-date")
        self.assertEqual(t.call_args[0][2], "")
