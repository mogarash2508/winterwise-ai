"""Offline unit tests for deterministic Python fallback service (Module 2.8)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

import config  # noqa: E402
from engine import (  # noqa: E402
    ConfidenceConfig,
    calculate_confidence,
    calculate_winter_risk,
)
from normalizers import normalize_dynamodb_item  # noqa: E402
from services import (  # noqa: E402
    FALLBACK_PROVIDER,
    GEMINI_PROVIDER,
    GeminiContent,
    GeminiResult,
    build_deterministic_fallback_content,
    resolve_ai_response,
)


FIXED_ANALYZED_AT = datetime(2026, 12, 19, 6, 30, 0, tzinfo=timezone.utc)
FAKE_SECRET = "sk-do-not-leak-999999"


def _make_bundle(**raw_overrides):
    raw_item = {
        "groundId": "GROUND_EAST",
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
        "precipitationMm": Decimal("1.5"),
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
    raw_item.update(raw_overrides)
    reading = normalize_dynamodb_item(raw_item)
    confidence = calculate_confidence(reading, FIXED_ANALYZED_AT)
    risk = calculate_winter_risk(reading, "running")
    return reading, confidence, risk


def _assert_bounds(testcase: unittest.TestCase, ai_dict: dict) -> None:
    testcase.assertLessEqual(len(ai_dict["summary"]), config.GEMINI_SUMMARY_MAX_LEN)
    testcase.assertLessEqual(
        len(ai_dict["activityImpact"]), config.GEMINI_ACTIVITY_IMPACT_MAX_LEN
    )
    testcase.assertLessEqual(
        len(ai_dict["timingAdvice"]), config.GEMINI_TIMING_ADVICE_MAX_LEN
    )
    testcase.assertLessEqual(
        len(ai_dict["explanation"]), config.GEMINI_EXPLANATION_MAX_LEN
    )
    testcase.assertIsInstance(ai_dict["answer"], str)
    testcase.assertLessEqual(len(ai_dict["answer"]), config.GEMINI_ANSWER_MAX_LEN)
    testcase.assertIsInstance(ai_dict["precautions"], list)
    testcase.assertLessEqual(len(ai_dict["precautions"]), config.GEMINI_MAX_PRECAUTIONS)
    for item in ai_dict["precautions"]:
        testcase.assertIsInstance(item, str)
        testcase.assertGreater(len(item), 0)
        testcase.assertLessEqual(len(item), config.GEMINI_PRECAUTION_MAX_LEN)


class TestFallbackService(unittest.TestCase):
    """Comprehensive offline tests for deterministic fallback resolution."""

    def test_gemini_ok_pass_through_sets_fallback_false(self) -> None:
        reading, confidence, risk = _make_bundle()
        content = GeminiContent(
            summary="Clear summary.",
            activity_impact="Good for running.",
            precautions=("Stay hydrated.",),
            timing_advice="Go now.",
            explanation="Grounded explanation.",
            answer_to_user="Yes.",
        )
        gem_res = GeminiResult(
            status="ok",
            model="gemini-3.5-flash-lite",
            content=content,
        )
        resolved = resolve_ai_response(
            reading=reading,
            confidence_result=confidence,
            risk_result=risk,
            activity="running",
            deterministic_decision="GO",
            gemini_result=gem_res,
            user_question="Can I run?",
        )
        self.assertEqual(resolved.status, "ok")
        self.assertEqual(resolved.provider, GEMINI_PROVIDER)
        self.assertFalse(resolved.fallback_used)
        self.assertFalse(resolved.can_override_decision)
        self.assertEqual(resolved.summary, "Clear summary.")
        self.assertEqual(resolved.answer, "Yes.")
        self.assertIsNone(resolved.error_code)

    def test_every_gemini_failure_status_uses_deterministic_fallback(self) -> None:
        reading, confidence, risk = _make_bundle()
        failure_statuses = [
            "skipped_no_key",
            "timeout",
            "http_error",
            "tls_error",
            "network_error",
            "oversized_response",
            "empty_candidates",
            "safety_blocked",
            "truncated_response",
            "invalid_json",
            "invalid_schema",
            "config_error",
        ]
        for status in failure_statuses:
            with self.subTest(status=status):
                gem_res = GeminiResult(
                    status=status,
                    model="gemini-3.5-flash-lite",
                    error_code=f"ERR_{status.upper()}",
                    error_message=f"Sensitive internal detail {FAKE_SECRET}",
                )
                resolved = resolve_ai_response(
                    reading=reading,
                    confidence_result=confidence,
                    risk_result=risk,
                    activity="running",
                    deterministic_decision="CAUTION",
                    gemini_result=gem_res,
                    user_question="Should I wear a mask?",
                )
                self.assertEqual(resolved.status, status)
                self.assertEqual(resolved.provider, FALLBACK_PROVIDER)
                self.assertTrue(resolved.fallback_used)
                self.assertFalse(resolved.can_override_decision)
                self.assertEqual(resolved.model, "gemini-3.5-flash-lite")

                as_dict = resolved.to_dict()
                serialized = json.dumps(as_dict)
                self.assertNotIn(FAKE_SECRET, serialized)
                self.assertNotIn("Sensitive internal detail", serialized)
                _assert_bounds(self, as_dict)

    def test_defensive_ok_with_missing_content_becomes_invalid_schema(self) -> None:
        reading, confidence, risk = _make_bundle()
        bad_ok = GeminiResult(
            status="ok",
            model="gemini-3.5-flash-lite",
            content=None,
        )
        resolved = resolve_ai_response(
            reading=reading,
            confidence_result=confidence,
            risk_result=risk,
            activity="running",
            deterministic_decision="GO",
            gemini_result=bad_ok,
        )
        self.assertEqual(resolved.status, "invalid_schema")
        self.assertEqual(resolved.provider, FALLBACK_PROVIDER)
        self.assertTrue(resolved.fallback_used)
        self.assertFalse(resolved.can_override_decision)
        self.assertEqual(resolved.error_code, "INVALID_CONTENT")

    def test_all_four_deterministic_decisions_respected_even_when_risk_is_low(self) -> None:
        reading, confidence, risk = _make_bundle()
        # Note: risk.risk_decision is "GO", yet fallback MUST honor passed final decision
        self.assertEqual(risk.risk_decision, "GO")

        for decision in ("GO", "CAUTION", "DELAY", "INSUFFICIENT_DATA"):
            with self.subTest(decision=decision):
                content = build_deterministic_fallback_content(
                    reading=reading,
                    confidence_result=confidence,
                    risk_result=risk,
                    activity="running",
                    deterministic_decision=decision,
                )
                self.assertIn(decision, content.summary)
                self.assertIn(decision, content.explanation)
                self.assertEqual(content.answer_to_user, "")

    def test_activity_specific_precautions(self) -> None:
        reading, confidence, risk = _make_bundle()
        outputs = {}
        for act in ("walking", "running", "cycling", "kids_play", "outdoor_work", "archery"):
            content = build_deterministic_fallback_content(
                reading=reading,
                confidence_result=confidence,
                risk_result=risk,
                activity=act,
                deterministic_decision="CAUTION",
            )
            outputs[act] = content.precautions
            self.assertLessEqual(len(content.precautions), config.GEMINI_MAX_PRECAUTIONS)

        self.assertNotEqual(outputs["running"], outputs["cycling"])
        self.assertNotEqual(outputs["kids_play"], outputs["outdoor_work"])
        self.assertNotEqual(outputs["walking"], outputs["running"])
        self.assertTrue(any("default" in p.lower() or "dress" in p.lower() for p in outputs["archery"]))

    def test_missing_partial_data_and_confidence_zero_vs_unavailable(self) -> None:
        # Missing precipitationIntervalSeconds + missing visibility
        reading, confidence, risk = _make_bundle(
            precipitationIntervalSeconds=None,
            visibilityM=None,
            weatherCode=Decimal("65"),
        )
        content = build_deterministic_fallback_content(
            reading=reading,
            confidence_result=confidence,
            risk_result=risk,
            activity="cycling",
            deterministic_decision="CAUTION",
        )
        self.assertIn("not treated as zero risk", content.activity_impact)
        self.assertIn("visibility", content.activity_impact.lower())
        self.assertIn("precipitation rate/interval", content.activity_impact.lower())

        # UNAVAILABLE confidence (missing valid time)
        r_unavail, c_unavail, risk_unavail = _make_bundle(airQualityValidTime=None)
        unavail_fb = build_deterministic_fallback_content(
            reading=r_unavail,
            confidence_result=c_unavail,
            risk_result=risk_unavail,
            activity="walking",
            deterministic_decision="CAUTION",
        )
        self.assertIn("UNAVAILABLE", unavail_fb.summary)
        self.assertIn("unavailable", unavail_fb.explanation.lower())

        # Calculated score == 0 (distinct from UNAVAILABLE)
        zero_cfg = ConfidenceConfig(
            freshness_max_points=100,
            freshness_moderate_end_points=50,
            completeness_max_points=0,
            provenance_max_points=0,
            points_per_field=0,
        )
        old_ts = (FIXED_ANALYZED_AT - timedelta(minutes=500)).strftime("%Y-%m-%dT%H:%M:%SZ")
        r_zero = normalize_dynamodb_item(
            {
                "groundId": "GROUND_EAST",
                "timestamp": "2026-12-19T06:29:00Z",
                "groundName": "East Hostel Ground",
                "dataSourceType": "gridded-model",
                "fetchedAt": "2026-12-19T06:29:00Z",
                "weatherValidTime": old_ts,
                "airQualityValidTime": old_ts,
                "weatherSource": "open-meteo-forecast",
                "airQualitySource": "unknown",
                "tempC": Decimal("22"),
                "aqi": Decimal("40"),
                "aqiScale": "us_aqi",
                "pmUnit": "ug/m3",
            }
        )
        c_zero = calculate_confidence(r_zero, FIXED_ANALYZED_AT, cfg=zero_cfg)
        self.assertEqual(c_zero.score, 0)
        zero_fb = build_deterministic_fallback_content(
            reading=r_zero,
            confidence_result=c_zero,
            risk_result=calculate_winter_risk(r_zero, "walking"),
            activity="walking",
            deterministic_decision="CAUTION",
        )
        self.assertIn("0/100 (VERY_LOW)", zero_fb.summary)
        self.assertNotIn("UNAVAILABLE", zero_fb.summary)

    def test_ground_stale_and_honest_station_wording(self) -> None:
        reading, confidence, risk = _make_bundle(
            groundId="GROUND_STALE",
            groundName="Simulated Stale Ground",
            precipitationIntervalSeconds=None,
        )
        content = build_deterministic_fallback_content(
            reading=reading,
            confidence_result=confidence,
            risk_result=risk,
            activity="walking",
            deterministic_decision="CAUTION",
            user_question="Is there a physical station?",
        )
        self.assertIn("simulated", content.summary.lower())
        self.assertTrue(any("GROUND_STALE" in p for p in content.precautions))
        self.assertIn("does not include physical monitoring-station metadata", content.explanation)
        self.assertNotIn("no monitoring stations in", content.explanation.lower())
        self.assertIn("not include physical monitoring-station metadata", content.answer_to_user)

    def test_all_user_question_keyword_categories(self) -> None:
        reading, confidence, risk = _make_bundle()
        cases = [
            ("Can I go outside right now?", "DELAY", "DELAY"),
            ("What is the AQI and PM2.5? Should I wear a mask?", "CAUTION", "not CPCB"),
            ("Will rain make the ground wet?", "CAUTION", "mm/h"),
            ("How is the visibility and fog?", "CAUTION", "10.0 km"),
            ("Is the temperature cold or windy?", "CAUTION", "22 C"),
            ("How fresh and reliable is this station data?", "CAUTION", "Confidence"),
            ("Tell me a joke about penguins.", "CAUTION", "temporarily unavailable"),
        ]
        for question, decision, expected_fragment in cases:
            with self.subTest(question=question):
                content = build_deterministic_fallback_content(
                    reading=reading,
                    confidence_result=confidence,
                    risk_result=risk,
                    activity="running",
                    deterministic_decision=decision,
                    user_question=question,
                )
                self.assertIn(expected_fragment.lower(), content.answer_to_user.lower())
                self.assertLessEqual(len(content.answer_to_user), config.GEMINI_ANSWER_MAX_LEN)

    def test_does_not_mutate_inputs_and_never_labels_cpcb(self) -> None:
        reading, confidence, risk = _make_bundle()
        r_snap = reading.to_dict()
        c_snap = confidence.to_dict()
        k_snap = risk.to_dict()

        gem_res = GeminiResult(
            status="timeout",
            model="gemini-3.5-flash-lite",
            error_code="TIMEOUT",
        )
        resolved = resolve_ai_response(
            reading=reading,
            confidence_result=confidence,
            risk_result=risk,
            activity="running",
            deterministic_decision="DELAY",
            gemini_result=gem_res,
            user_question="Is this CPCB AQI?",
        )
        self.assertEqual(reading.to_dict(), r_snap)
        self.assertEqual(confidence.to_dict(), c_snap)
        self.assertEqual(risk.to_dict(), k_snap)
        self.assertIn("not CPCB National AQI", resolved.explanation)
        self.assertIn("not CPCB National AQI", resolved.answer)

    def test_rejects_invalid_decision(self) -> None:
        reading, confidence, risk = _make_bundle()
        with self.assertRaises(ValueError):
            build_deterministic_fallback_content(
                reading=reading,
                confidence_result=confidence,
                risk_result=risk,
                activity="running",
                deterministic_decision="MAYBE",
            )


if __name__ == "__main__":
    unittest.main()
