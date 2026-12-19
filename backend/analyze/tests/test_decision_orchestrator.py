"""Offline unit tests for the deterministic Decision Orchestrator (Module 2.9)."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sys
import unittest

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

from engine import (  # noqa: E402
    calculate_confidence,
    calculate_winter_risk,
    classify_confidence_tier,
    orchestrate_decision,
)
from normalizers import normalize_dynamodb_item  # noqa: E402


FIXED_NOW = datetime(2026, 12, 19, 6, 30, 0, tzinfo=timezone.utc)


def _bundle(activity: str = "walking", **overrides):
    raw = {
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
    }
    raw.update(overrides)
    reading = normalize_dynamodb_item(raw)
    conf = calculate_confidence(reading, FIXED_NOW)
    risk = calculate_winter_risk(reading, activity)
    return reading, conf, risk


class TestDecisionOrchestrator(unittest.TestCase):
    """Tests for approved precedence rules and confidence thresholds."""

    def test_go_when_low_risk_complete_live_and_high_confidence(self) -> None:
        reading, conf, risk = _bundle()
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(res.status, "GO")
        self.assertEqual(res.label, "Safe to Proceed")
        self.assertEqual(res.determined_by, "deterministic_engine")
        self.assertIn("low_risk_verified_complete", res.reasons)
        self.assertTrue(res.recommendations)
        self.assertTrue(res.precautions)

    def test_confidence_thresholds_39_40_41_and_none(self) -> None:
        reading, conf, risk = _bundle()

        # Exactly 39 -> LOW tier, CAUTION (cannot be unqualified GO)
        tier_39 = classify_confidence_tier(39)
        self.assertEqual(tier_39, "LOW")
        conf_39 = replace(conf, score=39, tier=tier_39)
        res_39 = orchestrate_decision(
            risk_result=risk, confidence_result=conf_39, reading=reading
        )
        self.assertEqual(res_39.status, "CAUTION")
        self.assertIn("confidence_below_go_threshold", res_39.reasons)

        # Exactly 40 -> MODERATE tier, GO permitted when Winter Risk is LOW and checks pass
        tier_40 = classify_confidence_tier(40)
        self.assertEqual(tier_40, "MODERATE")
        conf_40 = replace(conf, score=40, tier=tier_40)
        res_40 = orchestrate_decision(
            risk_result=risk, confidence_result=conf_40, reading=reading
        )
        self.assertEqual(res_40.status, "GO")

        # Exactly 41 -> MODERATE tier, normal decision evaluation applies
        tier_41 = classify_confidence_tier(41)
        self.assertEqual(tier_41, "MODERATE")
        conf_41 = replace(conf, score=41, tier=tier_41)
        res_41 = orchestrate_decision(
            risk_result=risk, confidence_result=conf_41, reading=reading
        )
        self.assertEqual(res_41.status, "GO")

        # None (UNAVAILABLE) -> CAUTION
        conf_none = replace(conf, score=None, tier="UNAVAILABLE")
        res_none = orchestrate_decision(
            risk_result=risk, confidence_result=conf_none, reading=reading
        )
        self.assertEqual(res_none.status, "CAUTION")
        self.assertIn("confidence_unavailable", res_none.reasons)

    def test_severe_weather_override_forces_delay_despite_missing_data(self) -> None:
        reading, conf, risk = _bundle(
            weatherCode=Decimal("95"),
            aqi=None,
            tempC=None,
            visibilityM=None,
            windSpeedKmh=None,
            precipitationMm=None,
            precipitationIntervalSeconds=None,
            airQualityValidTime=None,
        )
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(res.status, "DELAY")
        self.assertIn("severe_weather_code_95", res.reasons)

    def test_insufficient_data_without_override(self) -> None:
        reading, conf, risk = _bundle(aqi=None, tempC=None)
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(res.status, "INSUFFICIENT_DATA")
        self.assertIn("insufficient_risk_data", res.reasons)

    def test_wmo_65_and_75_caution_floor_overrides_insufficient_data(self) -> None:
        for code in (65, 75):
            with self.subTest(code=code):
                reading, conf, risk = _bundle(
                    weatherCode=Decimal(str(code)),
                    aqi=None,
                    tempC=None,
                    precipitationIntervalSeconds=None,
                )
                res = orchestrate_decision(
                    risk_result=risk, confidence_result=conf, reading=reading
                )
                self.assertEqual(res.status, "CAUTION")
                self.assertIn(
                    f"caution_weather_code_{code}_missing_interval", res.reasons
                )

    def test_high_risk_returns_delay_and_moderate_returns_caution(self) -> None:
        # HIGH risk (extreme heat/aqi/wind)
        reading_h, conf_h, risk_h = _bundle(
            aqi=Decimal("190"),
            tempC=Decimal("39"),
            visibilityM=Decimal("800"),
            windSpeedKmh=Decimal("45"),
        )
        res_h = orchestrate_decision(
            risk_result=risk_h, confidence_result=conf_h, reading=reading_h
        )
        self.assertEqual(res_h.status, "DELAY")

        # MODERATE risk
        reading_m, conf_m, risk_m = _bundle(
            aqi=Decimal("130"),
            tempC=Decimal("12"),
            visibilityM=Decimal("3000"),
            windSpeedKmh=Decimal("25"),
        )
        self.assertEqual(risk_m.level, "MODERATE")
        res_m = orchestrate_decision(
            risk_result=risk_m, confidence_result=conf_m, reading=reading_m
        )
        self.assertEqual(res_m.status, "CAUTION")
        self.assertIn("moderate_winter_risk", res_m.reasons)

    def test_partial_data_downgrades_low_risk_to_caution(self) -> None:
        reading, conf, risk = _bundle(precipitationIntervalSeconds=None)
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(risk.level, "LOW")
        self.assertEqual(res.status, "CAUTION")
        self.assertIn("partial_risk_data", res.reasons)

    def test_ground_stale_never_receives_unqualified_go(self) -> None:
        reading, conf, risk = _bundle(
            groundId="GROUND_STALE",
            groundName="Simulated Stale Ground",
        )
        self.assertTrue(reading.location.is_simulated_ground)
        self.assertEqual(risk.level, "LOW")
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(res.status, "CAUTION")
        self.assertIn("simulated_test_ground", res.reasons)
        self.assertTrue(any("GROUND_STALE" in p for p in res.precautions))

    def test_stale_age_below_40_via_real_confidence_engine(self) -> None:
        # Age 400 min + 2 valid metrics + recognized source => 0 + 20 + 10 = 30 (< 40)
        old_ts = (FIXED_NOW - timedelta(minutes=400)).strftime("%Y-%m-%dT%H:%M:%SZ")
        reading, conf, risk = _bundle(
            airQualityValidTime=old_ts,
            pm10=None,
        )
        self.assertEqual(conf.score, 30)
        res = orchestrate_decision(
            risk_result=risk, confidence_result=conf, reading=reading
        )
        self.assertEqual(res.status, "CAUTION")
        self.assertIn("confidence_below_go_threshold", res.reasons)


if __name__ == "__main__":
    unittest.main()
