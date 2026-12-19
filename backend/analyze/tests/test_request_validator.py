"""Unit tests for request parsing, validation, and minimal Lambda routing."""

from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

import config  # noqa: E402
from lambda_function import lambda_handler  # noqa: E402
from validators import (  # noqa: E402
    ValidationError,
    parse_json_body,
    validate_analyze_request,
)


def _make_event(
    body: object,
    method: str = "POST",
    is_base64: bool = False,
    request_id: str = "req-test-001",
) -> dict:
    """Build a minimal Lambda Function URL v2 HTTP event for testing."""
    if isinstance(body, (dict, list)):
        raw_body = json.dumps(body)
    else:
        raw_body = body

    if is_base64 and isinstance(raw_body, str):
        raw_body = base64.b64encode(raw_body.encode("utf-8")).decode("ascii")

    return {
        "requestContext": {
            "requestId": request_id,
            "http": {"method": method},
        },
        "isBase64Encoded": is_base64,
        "body": raw_body,
    }


class TestParseJsonBody(unittest.TestCase):
    """Tests for raw HTTP event JSON decoding."""

    def test_valid_json_object(self) -> None:
        event = _make_event({"groundId": "GROUND_EAST", "activity": "running"})
        self.assertEqual(
            parse_json_body(event),
            {"groundId": "GROUND_EAST", "activity": "running"},
        )

    def test_valid_base64_json_object(self) -> None:
        event = _make_event(
            {"groundId": "GROUND_CITY", "activity": "cycling"},
            is_base64=True,
        )
        self.assertEqual(
            parse_json_body(event),
            {"groundId": "GROUND_CITY", "activity": "cycling"},
        )

    def test_malformed_json_raises_invalid_json(self) -> None:
        event = _make_event("{not-valid-json")
        with self.assertRaises(ValidationError) as ctx:
            parse_json_body(event)
        self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_empty_or_missing_body_raises_invalid_json(self) -> None:
        for raw_body in (None, "", "   "):
            with self.subTest(raw_body=raw_body):
                event = _make_event(raw_body)
                with self.assertRaises(ValidationError) as ctx:
                    parse_json_body(event)
                self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_non_object_json_raises_invalid_request(self) -> None:
        for body in ("[]", '"hello"', "123", "true", "null"):
            with self.subTest(body=body):
                event = _make_event(body)
                with self.assertRaises(ValidationError) as ctx:
                    parse_json_body(event)
                self.assertEqual(ctx.exception.code, "INVALID_REQUEST")

    def test_invalid_base64_raises_invalid_json(self) -> None:
        event = {
            "isBase64Encoded": True,
            "body": "%%%not-base64%%%",
        }
        with self.assertRaises(ValidationError) as ctx:
            parse_json_body(event)
        self.assertEqual(ctx.exception.code, "INVALID_JSON")

    def test_oversized_body_raises_invalid_request(self) -> None:
        oversized = {"groundId": "GROUND_EAST", "activity": "x" * 200}
        event = _make_event(oversized)
        with self.assertRaises(ValidationError) as ctx:
            parse_json_body(event, max_body_bytes=64)
        self.assertEqual(ctx.exception.code, "INVALID_REQUEST")


class TestValidateAnalyzeRequest(unittest.TestCase):
    """Tests for AnalyzeActivity payload validation rules."""

    def test_valid_full_request(self) -> None:
        result = validate_analyze_request(
            {
                "groundId": "GROUND_EAST",
                "activity": "running",
                "simulateStale": False,
                "userQuestion": "Should I run outdoors?",
            }
        )
        self.assertEqual(result.ground_id, "GROUND_EAST")
        self.assertEqual(result.activity, "running")
        self.assertFalse(result.simulate_stale)
        self.assertEqual(result.user_question, "Should I run outdoors?")
        self.assertFalse(result.is_simulated_ground)

    def test_valid_minimal_request_defaults(self) -> None:
        result = validate_analyze_request(
            {"groundId": "GROUND_WEST", "activity": "walking"}
        )
        self.assertEqual(result.ground_id, "GROUND_WEST")
        self.assertEqual(result.activity, "walking")
        self.assertFalse(result.simulate_stale)
        self.assertIsNone(result.user_question)
        self.assertFalse(result.is_simulated_ground)

    def test_ground_stale_is_flagged_simulated(self) -> None:
        result = validate_analyze_request(
            {"groundId": "GROUND_STALE", "activity": "cycling", "simulateStale": True}
        )
        self.assertEqual(result.ground_id, "GROUND_STALE")
        self.assertTrue(result.simulate_stale)
        self.assertTrue(result.is_simulated_ground)

    def test_whitespace_and_case_normalization(self) -> None:
        result = validate_analyze_request(
            {
                "groundId": "  ground_city  ",
                "activity": "  Morning Jog  ",
                "userQuestion": "   ",
            }
        )
        self.assertEqual(result.ground_id, "GROUND_CITY")
        self.assertEqual(result.activity, "morning jog")
        self.assertIsNone(result.user_question)

    def test_missing_required_fields(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            validate_analyze_request({})
        fields = {d["field"] for d in ctx.exception.details}
        self.assertEqual(fields, {"groundId", "activity"})

    def test_unsupported_ground_id(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            validate_analyze_request(
                {"groundId": "GROUND_UNKNOWN", "activity": "running"}
            )
        self.assertEqual(ctx.exception.details[0]["field"], "groundId")

    def test_invalid_ground_id_types(self) -> None:
        for bad_value in (123, True, ["GROUND_EAST"], {"id": "GROUND_EAST"}, "   "):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValidationError) as ctx:
                    validate_analyze_request(
                        {"groundId": bad_value, "activity": "running"}
                    )
                self.assertEqual(ctx.exception.details[0]["field"], "groundId")

    def test_invalid_activity_values(self) -> None:
        for bad_value in ("", "   ", 42, True, ["running"], None):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValidationError) as ctx:
                    validate_analyze_request(
                        {"groundId": "GROUND_EAST", "activity": bad_value}
                    )
                self.assertEqual(ctx.exception.details[0]["field"], "activity")

    def test_excessive_activity_length(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            validate_analyze_request(
                {
                    "groundId": "GROUND_EAST",
                    "activity": "a" * (config.MAX_ACTIVITY_LENGTH + 1),
                }
            )
        self.assertEqual(ctx.exception.details[0]["field"], "activity")

    def test_invalid_simulate_stale_values(self) -> None:
        for bad_value in ("true", "false", 1, 0, None, [], {}):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValidationError) as ctx:
                    validate_analyze_request(
                        {
                            "groundId": "GROUND_EAST",
                            "activity": "running",
                            "simulateStale": bad_value,
                        }
                    )
                self.assertEqual(ctx.exception.details[0]["field"], "simulateStale")

    def test_invalid_user_question_type(self) -> None:
        for bad_value in (123, True, ["question"], {"q": "hi"}):
            with self.subTest(bad_value=bad_value):
                with self.assertRaises(ValidationError) as ctx:
                    validate_analyze_request(
                        {
                            "groundId": "GROUND_EAST",
                            "activity": "running",
                            "userQuestion": bad_value,
                        }
                    )
                self.assertEqual(ctx.exception.details[0]["field"], "userQuestion")

    def test_excessive_user_question_length(self) -> None:
        too_long = "q" * (config.MAX_USER_QUESTION_LENGTH + 1)
        with self.assertRaises(ValidationError) as ctx:
            validate_analyze_request(
                {
                    "groundId": "GROUND_EAST",
                    "activity": "running",
                    "userQuestion": too_long,
                }
            )
        self.assertEqual(ctx.exception.details[0]["field"], "userQuestion")

    def test_multiple_validation_errors_collected(self) -> None:
        with self.assertRaises(ValidationError) as ctx:
            validate_analyze_request(
                {
                    "groundId": "GROUND_INVALID",
                    "activity": 123,
                    "simulateStale": "yes",
                    "userQuestion": "x" * (config.MAX_USER_QUESTION_LENGTH + 5),
                }
            )
        fields = {d["field"] for d in ctx.exception.details}
        self.assertEqual(
            fields,
            {"groundId", "activity", "simulateStale", "userQuestion"},
        )


class TestLambdaHandler(unittest.TestCase):
    """Tests for minimal HTTP routing, error safety, and no Lambda CORS headers."""

    def _assert_no_cors_headers(self, response: dict) -> None:
        headers = response.get("headers", {})
        for key in headers:
            self.assertFalse(
                key.lower().startswith("access-control-"),
                f"Lambda must not emit CORS header: {key}",
            )

    def test_valid_post_executes_pipeline_with_injected_mocks(self) -> None:
        from datetime import datetime, timezone
        from decimal import Decimal
        import os

        from lambda_function import handle_analyze_request

        class _StubRepo:
            def get_latest_by_ground_id(self, ground_id: str):
                return {
                    "groundId": ground_id,
                    "timestamp": "2026-12-19T06:29:00Z",
                    "groundName": "East Hostel Ground",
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

        event = _make_event(
            {
                "groundId": "GROUND_EAST",
                "activity": "running",
                "simulateStale": False,
                "userQuestion": "Should I run outdoors?",
            }
        )
        fixed_now = datetime(2026, 12, 19, 6, 30, 0, tzinfo=timezone.utc)
        with patch.dict(os.environ, {}, clear=True):
            response = handle_analyze_request(
                event,
                repository=_StubRepo(),
                clock=lambda: fixed_now,
            )
        self.assertEqual(response["statusCode"], 200)
        self._assert_no_cors_headers(response)
        body = json.loads(response["body"])
        self.assertEqual(body["requestId"], "req-test-001")
        self.assertEqual(body["decision"]["status"], "GO")
        self.assertEqual(body["decision"]["determinedBy"], "deterministic_engine")
        self.assertEqual(body["scores"]["confidence"]["value"], 100)
        self.assertEqual(body["scores"]["winterRisk"]["level"], "LOW")
        self.assertEqual(body["ai"]["status"], "skipped_no_key")
        self.assertTrue(body["ai"]["fallbackUsed"])

    def test_invalid_post_returns_400_structured_error(self) -> None:
        event = _make_event({"groundId": "BAD_ID", "activity": ""})
        response = lambda_handler(event)
        self.assertEqual(response["statusCode"], 400)
        self._assert_no_cors_headers(response)
        body = json.loads(response["body"])
        self.assertEqual(body["error"]["code"], "INVALID_REQUEST")
        self.assertIn("details", body["error"])
        self.assertNotIn("Traceback", response["body"])

    def test_malformed_json_returns_400(self) -> None:
        event = _make_event("{broken")
        response = lambda_handler(event)
        self.assertEqual(response["statusCode"], 400)
        self._assert_no_cors_headers(response)
        body = json.loads(response["body"])
        self.assertEqual(body["error"]["code"], "INVALID_JSON")

    def test_non_post_methods_return_405_no_cors_headers(self) -> None:
        for method in ("GET", "PUT", "DELETE", "OPTIONS"):
            with self.subTest(method=method):
                event = _make_event({}, method=method)
                response = lambda_handler(event)
                self.assertEqual(response["statusCode"], 405)
                self._assert_no_cors_headers(response)
                body = json.loads(response["body"])
                self.assertEqual(body["error"]["code"], "METHOD_NOT_ALLOWED")

    def test_unexpected_exception_hides_traceback(self) -> None:
        event = _make_event({"groundId": "GROUND_EAST", "activity": "running"})
        with patch(
            "lambda_function.validate_analyze_request",
            side_effect=RuntimeError("sensitive internal detail"),
        ):
            response = lambda_handler(event)
        self.assertEqual(response["statusCode"], 500)
        self._assert_no_cors_headers(response)
        self.assertNotIn("sensitive internal detail", response["body"])
        self.assertNotIn("Traceback", response["body"])
        body = json.loads(response["body"])
        self.assertEqual(body["error"]["code"], "INTERNAL_ERROR")


if __name__ == "__main__":
    unittest.main()
