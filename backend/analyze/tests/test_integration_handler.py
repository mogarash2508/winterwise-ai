"""Offline end-to-end integration tests for Lambda #2 handler (Module 2.9)."""

from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import urllib.error

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

from lambda_function import handle_analyze_request  # noqa: E402
from repositories import RepositoryError  # noqa: E402


FIXED_NOW = datetime(2026, 12, 19, 6, 30, 0, tzinfo=timezone.utc)
FAKE_API_KEY = "test-secret-key-never-leak-xyz"


def _make_event(body: object, method: str = "POST", request_id: str = "req-int-001") -> dict:
    raw_body = json.dumps(body) if isinstance(body, dict) else body
    return {
        "requestContext": {
            "requestId": request_id,
            "http": {"method": method},
        },
        "isBase64Encoded": False,
        "body": raw_body,
    }


def _make_raw_item(ground_id: str, **overrides) -> dict:
    item = {
        "groundId": ground_id,
        "timestamp": "2026-12-19T06:29:00Z",
        "groundName": f"{ground_id} Display",
        "latitude": Decimal("9.8821"),
        "longitude": Decimal("78.0815"),
        "dataSourceType": "gridded-model",
        "fetchedAt": "2026-12-19T06:29:00Z",
        "sourceTimestamp": "2026-12-19T06:00:00Z",
        "weatherValidTime": "2026-12-19T06:15:00Z",
        "airQualityValidTime": "2026-12-19T06:00:00Z",
        "weatherSource": "open-meteo-forecast",
        "airQualitySource": "open-meteo-air-quality",
        "distanceKm": Decimal("0.6"),
        "ageMinutes": Decimal("29"),
        "tempC": Decimal("22.0"),
        "humidity": Decimal("65"),
        "windSpeedKmh": Decimal("8.0"),
        "weatherCode": Decimal("1"),
        "precipitationMm": Decimal("0.0"),
        "precipitationIntervalSeconds": Decimal("900"),
        "visibilityM": Decimal("10000"),
        "pm25": Decimal("10.0"),
        "pm10": Decimal("20.0"),
        "aqi": Decimal("40"),
        "aqiScale": "us_aqi",
        "pmUnit": "ug/m3",
        "ingestConfidenceScore": Decimal("83"),
        "ingestConfidenceLabel": "HIGH",
    }
    item.update(overrides)
    return item


class _FakeRepo:
    def __init__(self, items: dict[str, dict] | None = None, error: Exception | None = None) -> None:
        self.items = items or {}
        self.error = error
        self.queries: list[str] = []
        self.writes = 0

    def get_latest_by_ground_id(self, ground_id: str):
        self.queries.append(ground_id)
        if self.error is not None:
            raise self.error
        item = self.items.get(ground_id)
        return copy.deepcopy(item) if item is not None else None


class _FakeHTTPResponse:
    def __init__(self, payload_bytes: bytes) -> None:
        self._data = payload_bytes

    def read(self, size: int = -1) -> bytes:
        return self._data if size < 0 else self._data[:size]

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def _valid_gemini_envelope(answer: str = "Yes, conditions are favorable.") -> bytes:
    content = {
        "summary": "LOW winter risk and HIGH air-quality data confidence support GO.",
        "activityImpact": "US AQI 40 and 22 C are favorable for running.",
        "precautions": ["Stay hydrated during your run."],
        "timingAdvice": "Current window is suitable for outdoor running.",
        "explanation": "Deterministic Winter Risk is 6 (LOW) and Confidence is 100 (HIGH).",
        "answerToUser": answer,
    }
    return json.dumps(
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": json.dumps(content)}]},
                }
            ]
        }
    ).encode("utf-8")


class TestIntegrationHandler(unittest.TestCase):
    """End-to-end offline tests matching API_CONTRACT_DRAFT.md."""

    def _assert_no_cors_headers(self, response: dict) -> None:
        for header_name in response.get("headers", {}):
            self.assertFalse(
                header_name.lower().startswith("access-control-"),
                f"Unexpected CORS header emitted by Python: {header_name}",
            )

    def _assert_contract_keys(self, body: dict) -> None:
        expected_top = {
            "requestId",
            "analyzedAt",
            "location",
            "activity",
            "simulation",
            "decision",
            "scores",
            "weather",
            "airQuality",
            "recommendations",
            "precautions",
            "ai",
            "warnings",
        }
        self.assertEqual(set(body.keys()), expected_top)
        self.assertIn("winterRisk", body["scores"])
        self.assertIn("confidence", body["scores"])
        self.assertIs(body["scores"]["winterRisk"]["provisional"], True)
        self.assertIs(body["scores"]["confidence"]["provisional"], True)
        self.assertIn("original", body["weather"]["timestamps"])
        self.assertIn("effective", body["weather"]["timestamps"])
        self.assertIn("original", body["airQuality"]["timestamps"])
        self.assertIn("effective", body["airQuality"]["timestamps"])
        self.assertFalse(body["airQuality"]["aqi"]["isCpcbNationalAqi"])
        self.assertEqual(body["airQuality"]["aqi"]["standard"], "us_aqi")
        self.assertFalse(body["ai"]["canOverrideDecision"])

    def test_complete_successful_gemini_flow(self) -> None:
        repo = _FakeRepo({"GROUND_EAST": _make_raw_item("GROUND_EAST")})
        event = _make_event(
            {
                "groundId": "GROUND_EAST",
                "activity": "running",
                "simulateStale": False,
                "userQuestion": "Can I run now?",
            }
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": FAKE_API_KEY}, clear=False):
            resp = handle_analyze_request(
                event,
                repository=repo,
                clock=lambda: FIXED_NOW,
                http_opener=lambda req, timeout=None: _FakeHTTPResponse(
                    _valid_gemini_envelope()
                ),
            )
        self.assertEqual(resp["statusCode"], 200)
        self._assert_no_cors_headers(resp)
        self.assertNotIn(FAKE_API_KEY, resp["body"])

        body = json.loads(resp["body"])
        self._assert_contract_keys(body)
        self.assertEqual(body["analyzedAt"], "2026-12-19T06:30:00Z")
        self.assertEqual(body["decision"]["status"], "GO")
        self.assertEqual(body["scores"]["confidence"]["value"], 100)
        self.assertEqual(body["scores"]["winterRisk"]["level"], "LOW")
        self.assertFalse(body["simulation"]["simulateStale"])
        self.assertEqual(body["ai"]["status"], "ok")
        self.assertEqual(body["ai"]["provider"], "google_gemini")
        self.assertFalse(body["ai"]["fallbackUsed"])
        self.assertEqual(body["ai"]["answer"], "Yes, conditions are favorable.")
        self.assertNotEqual(body["precautions"], body["ai"]["precautions"])
        self.assertEqual(repo.writes, 0)

    def test_gemini_failure_triggers_fallback_without_altering_scores(self) -> None:
        repo = _FakeRepo({"GROUND_WEST": _make_raw_item("GROUND_WEST")})
        event = _make_event(
            {
                "groundId": "GROUND_WEST",
                "activity": "cycling",
                "simulateStale": False,
                "userQuestion": "Is visibility okay?",
            }
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": FAKE_API_KEY}, clear=False):
            resp = handle_analyze_request(
                event,
                repository=repo,
                clock=lambda: FIXED_NOW,
                http_opener=lambda req, timeout=None: (_ for _ in ()).throw(
                    urllib.error.URLError("network down")
                ),
            )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self._assert_contract_keys(body)
        self.assertEqual(body["decision"]["status"], "GO")
        self.assertEqual(body["scores"]["confidence"]["value"], 100)
        self.assertEqual(body["ai"]["status"], "network_error")
        self.assertEqual(body["ai"]["provider"], "deterministic_fallback")
        self.assertTrue(body["ai"]["fallbackUsed"])
        self.assertIn("10.0 km", body["ai"]["answer"])

    def test_missing_api_key_returns_200_with_skipped_no_key_fallback(self) -> None:
        repo = _FakeRepo({"GROUND_CITY": _make_raw_item("GROUND_CITY")})
        event = _make_event({"groundId": "GROUND_CITY", "activity": "walking"})
        with patch.dict(os.environ, {}, clear=True):
            resp = handle_analyze_request(
                event,
                repository=repo,
                clock=lambda: FIXED_NOW,
            )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self._assert_contract_keys(body)
        self.assertEqual(body["ai"]["status"], "skipped_no_key")
        self.assertEqual(body["ai"]["provider"], "deterministic_fallback")
        self.assertTrue(body["ai"]["fallbackUsed"])

    def test_simulate_stale_preserves_originals_and_ages_air_quality_only(self) -> None:
        raw_east = _make_raw_item("GROUND_EAST", pm10=Decimal("20.0"))
        raw_snapshot = copy.deepcopy(raw_east)
        repo = _FakeRepo({"GROUND_EAST": raw_east})
        event = _make_event(
            {
                "groundId": "GROUND_EAST",
                "activity": "walking",
                "simulateStale": True,
            }
        )
        with patch.dict(os.environ, {}, clear=True):
            resp = handle_analyze_request(
                event,
                repository=repo,
                clock=lambda: FIXED_NOW,
            )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self._assert_contract_keys(body)

        # Real analyzedAt preserved
        self.assertEqual(body["analyzedAt"], "2026-12-19T06:30:00Z")
        # Simulation metadata explicit
        self.assertTrue(body["simulation"]["simulateStale"])
        self.assertEqual(body["simulation"]["simulatedAgeOffsetMinutes"], 360)
        self.assertEqual(body["simulation"]["agedDomains"], ["air_quality"])

        # Original vs effective timestamps
        self.assertEqual(
            body["airQuality"]["timestamps"]["original"]["validTime"],
            "2026-12-19T06:00:00Z",
        )
        self.assertEqual(
            body["airQuality"]["timestamps"]["original"]["ageMinutes"], 30
        )
        self.assertEqual(
            body["airQuality"]["timestamps"]["effective"]["validTime"],
            "2026-12-19T00:00:00Z",
        )
        self.assertEqual(
            body["airQuality"]["timestamps"]["effective"]["ageMinutes"], 390
        )

        # Weather timestamps untouched
        self.assertEqual(
            body["weather"]["timestamps"]["original"],
            body["weather"]["timestamps"]["effective"],
        )

        # Confidence dropped (freshness=0 + completeness=30 + provenance=10 = 40 -> MODERATE)
        self.assertEqual(body["scores"]["confidence"]["value"], 40)
        self.assertEqual(body["scores"]["confidence"]["tier"], "MODERATE")
        self.assertEqual(body["decision"]["status"], "GO")
        # Raw fixture & repo untouched
        self.assertEqual(raw_east, raw_snapshot)
        self.assertEqual(repo.writes, 0)

    def test_end_to_end_confidence_boundaries_39_40_41(self) -> None:
        # 39: age=306 min -> freshness=9 + completeness=20 (pm10=None) + provenance=10 = 39 (LOW) -> CAUTION
        ts_39 = (FIXED_NOW - timedelta(minutes=306)).strftime("%Y-%m-%dT%H:%M:%SZ")
        # 40: age=360 min -> freshness=0 + completeness=30 + provenance=10 = 40 (MODERATE) -> GO
        ts_40 = (FIXED_NOW - timedelta(minutes=360)).strftime("%Y-%m-%dT%H:%M:%SZ")
        # 41: age=354 min -> freshness=1 + completeness=30 + provenance=10 = 41 (MODERATE) -> GO
        ts_41 = (FIXED_NOW - timedelta(minutes=354)).strftime("%Y-%m-%dT%H:%M:%SZ")

        cases = [
            ("score_39", {"airQualityValidTime": ts_39, "pm10": None}, 39, "LOW", "CAUTION"),
            ("score_40", {"airQualityValidTime": ts_40}, 40, "MODERATE", "GO"),
            ("score_41", {"airQualityValidTime": ts_41}, 41, "MODERATE", "GO"),
        ]
        for label, overrides, expected_score, expected_tier, expected_decision in cases:
            with self.subTest(case=label):
                repo = _FakeRepo({"GROUND_EAST": _make_raw_item("GROUND_EAST", **overrides)})
                event = _make_event({"groundId": "GROUND_EAST", "activity": "walking"})
                with patch.dict(os.environ, {}, clear=True):
                    resp = handle_analyze_request(event, repository=repo, clock=lambda: FIXED_NOW)
                self.assertEqual(resp["statusCode"], 200)
                body = json.loads(resp["body"])
                self.assertEqual(body["scores"]["confidence"]["value"], expected_score)
                self.assertEqual(body["scores"]["confidence"]["tier"], expected_tier)
                self.assertEqual(body["decision"]["status"], expected_decision)
                if expected_score < 40:
                    self.assertIn("confidence_below_go_threshold", body["decision"]["reasons"])

    def test_ground_stale_gets_caution_distinct_from_simulate_stale(self) -> None:
        repo = _FakeRepo({"GROUND_STALE": _make_raw_item("GROUND_STALE")})
        event = _make_event(
            {
                "groundId": "GROUND_STALE",
                "activity": "walking",
                "simulateStale": False,
            }
        )
        with patch.dict(os.environ, {}, clear=True):
            resp = handle_analyze_request(
                event,
                repository=repo,
                clock=lambda: FIXED_NOW,
            )
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self.assertTrue(body["location"]["isSimulatedGround"])
        self.assertFalse(body["simulation"]["simulateStale"])
        self.assertEqual(body["decision"]["status"], "CAUTION")
        self.assertIn("simulated_test_ground", body["decision"]["reasons"])

    def test_missing_dynamodb_record_returns_404(self) -> None:
        repo = _FakeRepo({})
        event = _make_event({"groundId": "GROUND_EAST", "activity": "walking"})
        resp = handle_analyze_request(
            event, repository=repo, clock=lambda: FIXED_NOW
        )
        self.assertEqual(resp["statusCode"], 404)
        self._assert_no_cors_headers(resp)
        body = json.loads(resp["body"])
        self.assertEqual(body["error"]["code"], "LOCATION_DATA_NOT_FOUND")
        self.assertNotIn("weather", body)

    def test_repository_error_returns_503_without_leaking_details(self) -> None:
        repo = _FakeRepo(
            error=RepositoryError(
                "arn:aws:dynamodb:ap-south-1:123456789012:table/WinterWiseData",
                error_code="ProvisionedThroughputExceededException",
            )
        )
        event = _make_event({"groundId": "GROUND_EAST", "activity": "walking"})
        resp = handle_analyze_request(
            event, repository=repo, clock=lambda: FIXED_NOW
        )
        self.assertEqual(resp["statusCode"], 503)
        self._assert_no_cors_headers(resp)
        self.assertNotIn("123456789012", resp["body"])
        body = json.loads(resp["body"])
        self.assertEqual(body["error"]["code"], "DATA_STORE_UNAVAILABLE")

    def test_severe_weather_override_and_all_four_grounds_supported(self) -> None:
        items = {
            gid: _make_raw_item(gid, weatherCode=Decimal("95") if gid == "GROUND_CITY" else Decimal("1"))
            for gid in ("GROUND_EAST", "GROUND_WEST", "GROUND_CITY", "GROUND_STALE")
        }
        repo = _FakeRepo(items)
        expected_decisions = {
            "GROUND_EAST": "GO",
            "GROUND_WEST": "GO",
            "GROUND_CITY": "DELAY",
            "GROUND_STALE": "CAUTION",
        }
        with patch.dict(os.environ, {}, clear=True):
            for gid, expected in expected_decisions.items():
                with self.subTest(ground_id=gid):
                    event = _make_event({"groundId": gid, "activity": "walking"})
                    resp = handle_analyze_request(
                        event, repository=repo, clock=lambda: FIXED_NOW
                    )
                    self.assertEqual(resp["statusCode"], 200)
                    body = json.loads(resp["body"])
                    self.assertEqual(body["decision"]["status"], expected)

    def test_invalid_request_and_method_errors(self) -> None:
        repo = _FakeRepo({})
        bad_post = handle_analyze_request(
            _make_event({"groundId": "BAD", "activity": ""}),
            repository=repo,
            clock=lambda: FIXED_NOW,
        )
        self.assertEqual(bad_post["statusCode"], 400)
        self._assert_no_cors_headers(bad_post)

        bad_method = handle_analyze_request(
            _make_event({}, method="GET"),
            repository=repo,
            clock=lambda: FIXED_NOW,
        )
        self.assertEqual(bad_method["statusCode"], 405)
        self._assert_no_cors_headers(bad_method)

    def test_raw_us_aqi_preserved_and_provisional_metadata_present(self) -> None:
        repo = _FakeRepo(
            {
                "GROUND_EAST": _make_raw_item(
                    "GROUND_EAST",
                    aqi=Decimal("93"),
                    aqiScale="us_aqi",
                    pm25=Decimal("34.7"),
                    pm10=Decimal("36.9"),
                )
            }
        )
        event = _make_event({"groundId": "GROUND_EAST", "activity": "walking"})
        with patch.dict(os.environ, {}, clear=True):
            resp = handle_analyze_request(event, repository=repo, clock=lambda: FIXED_NOW)
        self.assertEqual(resp["statusCode"], 200)
        body = json.loads(resp["body"])
        self._assert_contract_keys(body)
        self.assertEqual(body["airQuality"]["aqi"]["value"], 93)
        self.assertEqual(body["airQuality"]["aqi"]["standard"], "us_aqi")
        self.assertIs(body["airQuality"]["aqi"]["isCpcbNationalAqi"], False)
        self.assertEqual(body["airQuality"]["pollutants"]["pm25UgM3"], 34.7)
        self.assertEqual(body["airQuality"]["pollutants"]["pm10UgM3"], 36.9)
        self.assertEqual(body["airQuality"]["pollutants"]["unit"], "ug/m3")
        self.assertIs(body["scores"]["winterRisk"]["provisional"], True)
        self.assertIs(body["scores"]["confidence"]["provisional"], True)


if __name__ == "__main__":
    unittest.main()
