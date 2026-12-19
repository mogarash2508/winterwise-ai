"""Offline deterministic unit tests for the Clear Air Window Confidence Engine."""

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
    CONFIDENCE_SCOPE,
    ConfidenceConfig,
    calculate_confidence,
    calculate_freshness_score,
    classify_confidence_tier,
)
from normalizers import (  # noqa: E402
    AirQualityData,
    LocationData,
    NormalizedReading,
    ProvenanceData,
    RawMetadata,
    StationData,
    WeatherData,
    normalize_dynamodb_item,
)


FIXED_ANALYZED_AT = datetime(2026, 12, 19, 6, 30, 0, tzinfo=timezone.utc)


def _make_reading(
    *,
    aq_valid_time: str | None = "2026-12-19T06:10:00Z",
    aq_fetched_at: str | None = "2026-12-19T06:29:00Z",
    aq_source: str | None = "open-meteo-air-quality",
    aq_source_type: str = "model_based",
    pm25: float | int | None = 18.4,
    pm10: float | int | None = 32.1,
    aqi: float | int | None = 64,
    pm_unit: str | None = "ug/m3",
    aqi_scale: str | None = "us_aqi",
    station_distance_km: float | None = None,
    ingest_distance_km: float | int | None = 0.6,
    ingest_age_minutes: float | int | None = 10,
    ingest_confidence_score: float | int | None = 95,
    ingest_confidence_label: str | None = "HIGH",
    source_timestamp_min: str | None = None,
) -> NormalizedReading:
    """Build an immutable NormalizedReading fixture for deterministic testing."""
    return NormalizedReading(
        location=LocationData(
            ground_id="GROUND_EAST",
            ground_name="East Hostel Ground",
            latitude=9.8821,
            longitude=78.0815,
            is_simulated_ground=False,
        ),
        weather=WeatherData(
            temp_c=24.5,
            humidity_pct=68,
            wind_speed_kmh=11.2,
            weather_code=2,
            precipitation_mm=0.0,
            visibility_km=10.0,
            provenance=ProvenanceData(
                source="open-meteo-forecast",
                data_source_type="model_based",
                fetched_at="2026-12-19T06:29:00Z",
                valid_time="2026-12-19T06:20:00Z",
                source_updated_at=None,
            ),
        ),
        air_quality=AirQualityData(
            pm25_ug_m3=pm25,
            pm10_ug_m3=pm10,
            aqi=aqi,
            aqi_scale=aqi_scale,
            pm_unit=pm_unit,
            is_cpcb_national_aqi=False,
            provenance=ProvenanceData(
                source=aq_source,
                data_source_type=aq_source_type,
                fetched_at=aq_fetched_at,
                valid_time=aq_valid_time,
                source_updated_at=None,
            ),
            station=StationData(
                available=False,
                id=None,
                name=None,
                distance_km=station_distance_km,
            ),
        ),
        raw_metadata=RawMetadata(
            dynamodb_sort_key_timestamp="2026-12-19T06:29:00Z",
            source_timestamp_min=(
                aq_valid_time if source_timestamp_min is None else source_timestamp_min
            ),
            ingest_distance_km_unverified=ingest_distance_km,
            ingest_age_minutes_ignored=ingest_age_minutes,
            ingest_confidence_score_ignored=ingest_confidence_score,
            ingest_confidence_label_ignored=ingest_confidence_label,
        ),
    )


def _iso_minutes_ago(minutes: float) -> str:
    """Return an ISO-8601 UTC string relative to FIXED_ANALYZED_AT."""
    dt = FIXED_ANALYZED_AT - timedelta(minutes=minutes)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class TestFreshnessCalculation(unittest.TestCase):
    """Tests for continuous piecewise freshness scoring (60 pts max)."""

    def test_age_zero_gets_60(self) -> None:
        self.assertEqual(calculate_freshness_score(0), 60.0)

    def test_age_exactly_60_gets_60(self) -> None:
        self.assertEqual(calculate_freshness_score(60), 60.0)

    def test_age_between_60_and_180_linear_decay(self) -> None:
        # Midpoint 120 min: 60 - ((120-60)*30/120) = 45
        self.assertAlmostEqual(calculate_freshness_score(120), 45.0)
        # 100 min: 60 - (40*30/120) = 50
        self.assertAlmostEqual(calculate_freshness_score(100), 50.0)

    def test_age_exactly_180_gets_30(self) -> None:
        self.assertAlmostEqual(calculate_freshness_score(180), 30.0)

    def test_age_between_180_and_360_linear_decay(self) -> None:
        # 240 min: 30 - ((240-180)*30/180) = 20
        self.assertAlmostEqual(calculate_freshness_score(240), 20.0)
        # 270 min: 30 - (90*30/180) = 15
        self.assertAlmostEqual(calculate_freshness_score(270), 15.0)

    def test_age_exactly_360_gets_0(self) -> None:
        self.assertAlmostEqual(calculate_freshness_score(360), 0.0)

    def test_age_greater_than_360_gets_0(self) -> None:
        self.assertEqual(calculate_freshness_score(361), 0.0)
        self.assertEqual(calculate_freshness_score(1440), 0.0)

    def test_negative_age_rejected(self) -> None:
        with self.assertRaises(ValueError):
            calculate_freshness_score(-1)

    def test_invalid_direct_freshness_inputs_rejected(self) -> None:
        invalid_inputs = [
            True,
            False,
            "60",
            None,
            [],
            float("nan"),
            float("inf"),
            float("-inf"),
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
            Decimal("-0.01"),
        ]
        for bad_age in invalid_inputs:
            with self.subTest(bad_age=bad_age):
                with self.assertRaises(ValueError):
                    calculate_freshness_score(bad_age)  # type: ignore[arg-type]

    def test_decimal_freshness_rounding_examples(self) -> None:
        from engine.confidence_engine import (
            _calculate_freshness_decimal,
            _round_half_up_to_int,
        )

        default_cfg = ConfidenceConfig()

        # Age 62 min: exact freshness = 59.5 -> ROUND_HALF_UP => 60
        fresh_62 = _calculate_freshness_decimal(Decimal("62"), default_cfg)
        self.assertEqual(fresh_62, Decimal("59.5"))
        self.assertEqual(_round_half_up_to_int(fresh_62), 60)

        # Age 63 min: exact freshness = 59.25 -> ROUND_HALF_UP => 59
        fresh_63 = _calculate_freshness_decimal(Decimal("63"), default_cfg)
        self.assertEqual(fresh_63, Decimal("59.25"))
        self.assertEqual(_round_half_up_to_int(fresh_63), 59)

        # Full calculate_confidence() with default 60 + 30 + 10 weights:
        # 59.5 + 30 + 10 = 99.5 -> 100; 59.25 + 30 + 10 = 99.25 -> 99
        default_62 = calculate_confidence(
            _make_reading(aq_valid_time=_iso_minutes_ago(62)), FIXED_ANALYZED_AT
        )
        default_63 = calculate_confidence(
            _make_reading(aq_valid_time=_iso_minutes_ago(63)), FIXED_ANALYZED_AT
        )
        self.assertEqual(default_62.components.freshness.score, 59.5)
        self.assertEqual(default_62.score, 100)
        self.assertEqual(default_63.components.freshness.score, 59.25)
        self.assertEqual(default_63.score, 99)


class TestCompletenessAndProvenance(unittest.TestCase):
    """Tests for completeness (30 pts) and provenance (10 pts) scoring."""

    def test_all_three_metrics_available(self) -> None:
        result = calculate_confidence(_make_reading(), FIXED_ANALYZED_AT)
        self.assertEqual(result.components.completeness.score, 30)
        self.assertEqual(
            result.components.completeness.available_fields,
            ("pm25", "pm10", "aqi"),
        )
        self.assertEqual(result.score, 100)
        self.assertEqual(result.tier, "HIGH")

    def test_single_metric_cases(self) -> None:
        cases = [
            ({"pm25": 15, "pm10": None, "aqi": None}, ("pm25",), 80),
            ({"pm25": None, "pm10": 25, "aqi": None}, ("pm10",), 80),
            ({"pm25": None, "pm10": None, "aqi": 50}, ("aqi",), 80),
        ]
        for overrides, expected_fields, expected_total in cases:
            with self.subTest(expected_fields=expected_fields):
                result = calculate_confidence(
                    _make_reading(**overrides), FIXED_ANALYZED_AT
                )
                self.assertEqual(result.components.completeness.score, 10)
                self.assertEqual(
                    result.components.completeness.available_fields, expected_fields
                )
                self.assertEqual(result.score, expected_total)

    def test_two_valid_metrics(self) -> None:
        result = calculate_confidence(
            _make_reading(pm25=18.4, pm10=32.1, aqi=None), FIXED_ANALYZED_AT
        )
        self.assertEqual(result.components.completeness.score, 20)
        self.assertEqual(
            result.components.completeness.available_fields, ("pm25", "pm10")
        )
        self.assertEqual(result.score, 90)
        self.assertEqual(result.tier, "HIGH")

    def test_zero_value_metric_is_valid_non_negative(self) -> None:
        result = calculate_confidence(
            _make_reading(pm25=0, pm10=0, aqi=0), FIXED_ANALYZED_AT
        )
        self.assertEqual(result.components.completeness.score, 30)
        self.assertEqual(result.score, 100)

    def test_all_three_missing_returns_unavailable(self) -> None:
        result = calculate_confidence(
            _make_reading(pm25=None, pm10=None, aqi=None), FIXED_ANALYZED_AT
        )
        self.assertIsNone(result.score)
        self.assertEqual(result.tier, "UNAVAILABLE")
        self.assertEqual(result.components.completeness.score, 0)
        self.assertTrue(any("No usable" in w for w in result.warnings))

    def test_negative_metrics_earn_zero_and_warn(self) -> None:
        result = calculate_confidence(
            _make_reading(pm25=-1, pm10=-5, aqi=40), FIXED_ANALYZED_AT
        )
        self.assertEqual(result.components.completeness.score, 10)
        self.assertEqual(result.components.completeness.available_fields, ("aqi",))
        self.assertTrue(any("PM2.5" in w for w in result.warnings))
        self.assertTrue(any("PM10" in w for w in result.warnings))

    def test_nan_and_infinity_earn_zero_and_warn(self) -> None:
        for bad_val in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(bad_val=bad_val):
                result = calculate_confidence(
                    _make_reading(pm25=bad_val, pm10=20, aqi=40), FIXED_ANALYZED_AT
                )
                self.assertEqual(result.components.completeness.score, 20)
                self.assertEqual(
                    result.components.completeness.available_fields, ("pm10", "aqi")
                )

    def test_invalid_or_missing_pm_unit_excludes_pm_fields(self) -> None:
        for bad_unit in (None, "", "ppm"):
            with self.subTest(bad_unit=bad_unit):
                result = calculate_confidence(
                    _make_reading(pm_unit=bad_unit), FIXED_ANALYZED_AT
                )
                self.assertEqual(
                    result.components.completeness.available_fields, ("aqi",)
                )
                self.assertEqual(result.components.completeness.score, 10)
                self.assertTrue(any("unit" in w.lower() for w in result.warnings))

    def test_invalid_or_missing_aqi_scale_excludes_aqi(self) -> None:
        for bad_scale in (None, "", "cpcb_national"):
            with self.subTest(bad_scale=bad_scale):
                result = calculate_confidence(
                    _make_reading(aqi_scale=bad_scale), FIXED_ANALYZED_AT
                )
                self.assertEqual(
                    result.components.completeness.available_fields, ("pm25", "pm10")
                )
                self.assertEqual(result.components.completeness.score, 20)
                self.assertTrue(any("scale" in w.lower() for w in result.warnings))

    def test_recognized_open_meteo_provenance_gets_10(self) -> None:
        result = calculate_confidence(_make_reading(), FIXED_ANALYZED_AT)
        self.assertEqual(result.components.provenance.score, 10)
        self.assertEqual(result.components.provenance.data_source_type, "model_based")

    def test_unknown_or_missing_source_or_type_gets_0_and_warns(self) -> None:
        cases = [
            {"aq_source": "unknown-api", "aq_source_type": "model_based"},
            {"aq_source": None, "aq_source_type": "model_based"},
            {"aq_source": "open-meteo-air-quality", "aq_source_type": "unknown"},
        ]
        for overrides in cases:
            with self.subTest(overrides=overrides):
                result = calculate_confidence(
                    _make_reading(**overrides), FIXED_ANALYZED_AT
                )
                self.assertEqual(result.components.provenance.score, 0)
                self.assertTrue(any("provenance" in w.lower() for w in result.warnings))

    def test_never_awards_or_penalizes_physical_station_distance(self) -> None:
        near = calculate_confidence(
            _make_reading(ingest_distance_km=0.1, station_distance_km=0.1),
            FIXED_ANALYZED_AT,
        )
        far = calculate_confidence(
            _make_reading(ingest_distance_km=50.0, station_distance_km=50.0),
            FIXED_ANALYZED_AT,
        )
        self.assertEqual(near.score, far.score)
        self.assertEqual(near.components.provenance.score, 10)
        self.assertEqual(far.components.provenance.score, 10)


class TestTimestampsSnapshotsAndResults(unittest.TestCase):
    """Tests for timestamp rules, untrusted snapshots, tiers, and serialization."""

    def test_missing_valid_time_returns_unavailable(self) -> None:
        result = calculate_confidence(
            _make_reading(aq_valid_time=None), FIXED_ANALYZED_AT
        )
        self.assertIsNone(result.score)
        self.assertEqual(result.tier, "UNAVAILABLE")
        self.assertIsNone(result.components.freshness.score)
        self.assertTrue(any("missing" in w.lower() for w in result.warnings))

    def test_invalid_valid_time_returns_unavailable(self) -> None:
        result = calculate_confidence(
            _make_reading(aq_valid_time="not-a-timestamp"), FIXED_ANALYZED_AT
        )
        self.assertIsNone(result.score)
        self.assertEqual(result.tier, "UNAVAILABLE")
        self.assertTrue(any("invalid" in w.lower() for w in result.warnings))

    def test_boolean_and_string_metrics_earn_zero_and_warn(self) -> None:
        for bad_val in (True, False, "18.4", "invalid"):
            with self.subTest(bad_val=bad_val):
                result = calculate_confidence(
                    _make_reading(pm25=bad_val, pm10=20, aqi=40),  # type: ignore[arg-type]
                    FIXED_ANALYZED_AT,
                )
                self.assertEqual(
                    result.components.completeness.available_fields, ("pm10", "aqi")
                )
                self.assertEqual(result.components.completeness.score, 20)
                self.assertTrue(any("PM2.5" in w for w in result.warnings))

    def test_decimal_nan_infinity_and_negative_metrics_earn_zero(self) -> None:
        for bad_dec in (
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
            Decimal("-0.5"),
        ):
            with self.subTest(bad_dec=bad_dec):
                result = calculate_confidence(
                    _make_reading(pm25=bad_dec, pm10=bad_dec, aqi=40),  # type: ignore[arg-type]
                    FIXED_ANALYZED_AT,
                )
                self.assertEqual(result.components.completeness.available_fields, ("aqi",))
                self.assertEqual(result.components.completeness.score, 10)

    def test_future_valid_time_returns_unavailable(self) -> None:
        future_ts = (FIXED_ANALYZED_AT + timedelta(minutes=15)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        result = calculate_confidence(
            _make_reading(aq_valid_time=future_ts), FIXED_ANALYZED_AT
        )
        self.assertIsNone(result.score)
        self.assertEqual(result.tier, "UNAVAILABLE")
        self.assertIsNone(result.components.freshness.score)
        self.assertIsNone(result.components.freshness.age_minutes)
        self.assertTrue(any("future" in w.lower() for w in result.warnings))

    def test_naive_empty_and_whitespace_valid_time_return_unavailable(self) -> None:
        for bad_ts, expected_word in (
            ("2026-12-19T06:10:00", "invalid"),
            ("", "missing"),
            ("   ", "missing"),
        ):
            with self.subTest(bad_ts=bad_ts):
                result = calculate_confidence(
                    _make_reading(aq_valid_time=bad_ts), FIXED_ANALYZED_AT
                )
                self.assertIsNone(result.score)
                self.assertEqual(result.tier, "UNAVAILABLE")
                self.assertIsNone(result.components.freshness.score)
                self.assertTrue(any(expected_word in w.lower() for w in result.warnings))

    def test_full_calculate_confidence_freshness_boundaries(self) -> None:
        # completeness=30, provenance=10 => total = freshness + 40
        cases = [
            (0, 60, 100, "HIGH"),
            (60, 60, 100, "HIGH"),
            (180, 30, 70, "MODERATE"),
            (360, 0, 40, "LOW"),
        ]
        for age_min, expected_freshness, expected_total, expected_tier in cases:
            with self.subTest(age_min=age_min):
                result = calculate_confidence(
                    _make_reading(aq_valid_time=_iso_minutes_ago(age_min)),
                    FIXED_ANALYZED_AT,
                )
                self.assertEqual(result.components.freshness.age_minutes, age_min)
                self.assertEqual(result.components.freshness.score, expected_freshness)
                self.assertEqual(result.score, expected_total)
                self.assertEqual(result.tier, expected_tier)

    def test_missing_timestamp_and_all_metrics_missing_emits_both_warnings(self) -> None:
        result = calculate_confidence(
            _make_reading(aq_valid_time=None, pm25=None, pm10=None, aqi=None),
            FIXED_ANALYZED_AT,
        )
        self.assertIsNone(result.score)
        self.assertEqual(result.tier, "UNAVAILABLE")
        joined = " ".join(result.warnings).lower()
        self.assertIn("timestamp is missing", joined)
        self.assertIn("no usable", joined)

    def test_unavailable_result_json_serialization(self) -> None:
        future_ts = (FIXED_ANALYZED_AT + timedelta(minutes=10)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        result = calculate_confidence(
            _make_reading(aq_valid_time=future_ts), FIXED_ANALYZED_AT
        )
        decoded = json.loads(json.dumps(result.to_dict()))
        self.assertIsNone(decoded["score"])
        self.assertEqual(decoded["tier"], "UNAVAILABLE")
        self.assertIsNone(decoded["components"]["freshness"]["score"])
        self.assertIsNone(decoded["components"]["freshness"]["age_minutes"])
        self.assertTrue(decoded["provisional"])

    def test_timezone_aware_non_utc_analyzed_at_supported(self) -> None:
        ist = timezone(timedelta(hours=5, minutes=30))
        analyzed_ist = FIXED_ANALYZED_AT.astimezone(ist)
        result_utc = calculate_confidence(_make_reading(), FIXED_ANALYZED_AT)
        result_ist = calculate_confidence(_make_reading(), analyzed_ist)
        self.assertEqual(result_utc.score, result_ist.score)
        self.assertEqual(
            result_utc.components.freshness.age_minutes,
            result_ist.components.freshness.age_minutes,
        )

    def test_naive_analyzed_at_rejected(self) -> None:
        naive = datetime(2026, 12, 19, 6, 30, 0)
        with self.assertRaises(ValueError):
            calculate_confidence(_make_reading(), naive)

    def test_age_independent_of_fetched_at(self) -> None:
        old_valid = _iso_minutes_ago(240)
        fresh_fetched = _iso_minutes_ago(1)
        result = calculate_confidence(
            _make_reading(aq_valid_time=old_valid, aq_fetched_at=fresh_fetched),
            FIXED_ANALYZED_AT,
        )
        self.assertEqual(result.components.freshness.age_minutes, 240)
        self.assertEqual(result.components.freshness.score, 20)

    def test_ignores_ingestion_snapshots_and_distance(self) -> None:
        reading_a = _make_reading(
            aq_valid_time=_iso_minutes_ago(200),
            ingest_confidence_score=99,
            ingest_confidence_label="HIGH",
            ingest_age_minutes=2,
            ingest_distance_km=0.1,
            source_timestamp_min=_iso_minutes_ago(1),
        )
        reading_b = _make_reading(
            aq_valid_time=_iso_minutes_ago(200),
            ingest_confidence_score=0,
            ingest_confidence_label="LOW",
            ingest_age_minutes=999,
            ingest_distance_km=99.0,
            source_timestamp_min=_iso_minutes_ago(600),
        )
        self.assertEqual(
            calculate_confidence(reading_a, FIXED_ANALYZED_AT).score,
            calculate_confidence(reading_b, FIXED_ANALYZED_AT).score,
        )

    def test_does_not_mutate_normalized_reading(self) -> None:
        reading = _make_reading(aq_valid_time=_iso_minutes_ago(120))
        snapshot = reading.to_dict()
        calculate_confidence(reading, FIXED_ANALYZED_AT)
        self.assertEqual(reading.to_dict(), snapshot)

    def test_every_tier_boundary(self) -> None:
        self.assertEqual(classify_confidence_tier(100), "HIGH")
        self.assertEqual(classify_confidence_tier(80), "HIGH")
        self.assertEqual(classify_confidence_tier(79), "MODERATE")
        self.assertEqual(classify_confidence_tier(55), "MODERATE")
        self.assertEqual(classify_confidence_tier(54), "LOW")
        self.assertEqual(classify_confidence_tier(30), "LOW")
        self.assertEqual(classify_confidence_tier(29), "VERY_LOW")
        self.assertEqual(classify_confidence_tier(0), "VERY_LOW")
        self.assertEqual(classify_confidence_tier(None), "UNAVAILABLE")

    def test_calculated_zero_distinct_from_unavailable(self) -> None:
        # Custom config with 0 provenance and 0 completeness for a single valid metric
        # proves a genuine calculated score of 0 is VERY_LOW, not UNAVAILABLE.
        zero_cfg = ConfidenceConfig(
            freshness_max_points=100,
            freshness_moderate_end_points=50,
            completeness_max_points=0,
            provenance_max_points=0,
            points_per_field=0,
        )
        reading = _make_reading(
            aq_valid_time=_iso_minutes_ago(400),
            aq_source="unknown-source",
        )
        zero_result = calculate_confidence(reading, FIXED_ANALYZED_AT, cfg=zero_cfg)
        unavailable_result = calculate_confidence(
            _make_reading(aq_valid_time=None), FIXED_ANALYZED_AT
        )

        self.assertEqual(zero_result.score, 0)
        self.assertEqual(zero_result.tier, "VERY_LOW")
        self.assertIsNone(unavailable_result.score)
        self.assertEqual(unavailable_result.tier, "UNAVAILABLE")

    def test_round_half_up_and_bounds(self) -> None:
        # At age 62 min: freshness = 60 - (2 * 30 / 120) = 59.5
        # + completeness 30 + provenance 10 = 99.5 -> ROUND_HALF_UP => 100
        result = calculate_confidence(
            _make_reading(aq_valid_time=_iso_minutes_ago(62)), FIXED_ANALYZED_AT
        )
        self.assertEqual(result.components.freshness.score, 59.5)
        self.assertEqual(result.score, 100)
        self.assertLessEqual(result.score, 100)
        self.assertGreaterEqual(result.score, 0)

    def test_stale_data_lowest_default_score_and_json_serialization(self) -> None:
        reading = _make_reading(
            aq_valid_time=_iso_minutes_ago(500),
            pm25=18.4,
            pm10=None,
            aqi=None,
            aq_source="other-source",
        )
        result = calculate_confidence(reading, FIXED_ANALYZED_AT)
        self.assertEqual(result.scope, CONFIDENCE_SCOPE)
        self.assertEqual(result.score, 10)
        self.assertEqual(result.tier, "VERY_LOW")
        self.assertTrue(result.provisional)

        payload = result.to_dict()
        encoded = json.dumps(payload)
        decoded = json.loads(encoded)
        self.assertEqual(decoded["score"], 10)
        self.assertEqual(decoded["tier"], "VERY_LOW")
        self.assertEqual(decoded["components"]["freshness"]["score"], 0)
        self.assertEqual(decoded["components"]["completeness"]["score"], 10)
        self.assertEqual(decoded["components"]["provenance"]["score"], 0)

    def test_config_validation_rejects_bad_weights_and_boundaries(self) -> None:
        invalid_kwargs = [
            {"freshness_max": 50, "completeness_max": 30, "provenance_max": 10},
            {"freshness_max": -10, "completeness_max": 90, "provenance_max": 20},
            {"freshness_moderate_end": 70},
            {"fresh_age_minutes": 180, "moderate_age_max_minutes": 120},
            {"moderate_age_max_minutes": 360, "stale_age_max_minutes": 360},
            {"points_per_field": 5, "completeness_max": 30},
            {"low_min": 60, "moderate_min": 55, "high_min": 80},
            {"low_min": 0},
            {"low_min": 55, "moderate_min": 55},
            {"moderate_min": 80, "high_min": 80},
            {"high_min": 101},
            {"low_min": True},
            {"freshness_max": False},
            {"freshness_max": 60.0},
            {"moderate_age_max_minutes": "180"},
            {"recognized_sources": frozenset()},
            {"recognized_source_types": frozenset()},
            {"recognized_pm_units": frozenset()},
            {"recognized_aqi_scales": frozenset()},
            {"recognized_sources": frozenset({"   "})},
        ]
        for kwargs in invalid_kwargs:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    config.validate_confidence_config(**kwargs)
        with self.assertRaises(ValueError):
            ConfidenceConfig(freshness_max_points=90).validate()

    def test_mixed_case_recognized_config_values_match(self) -> None:
        mixed_cfg = ConfidenceConfig(
            recognized_sources=frozenset({"Open-Meteo-Air-Quality"}),
            recognized_source_types=frozenset({"Model_Based"}),
            recognized_pm_units=frozenset({"UG/M3"}),
            recognized_aqi_scales=frozenset({"US_AQI"}),
        )
        reading = _make_reading(
            aq_source="open-meteo-air-quality",
            aq_source_type="model_based",
            pm_unit="ug/m3",
            aqi_scale="us_aqi",
        )
        result = calculate_confidence(reading, FIXED_ANALYZED_AT, cfg=mixed_cfg)
        self.assertEqual(result.components.completeness.score, 30)
        self.assertEqual(result.components.provenance.score, 10)
        self.assertEqual(result.score, 100)

    def test_normalizer_to_confidence_engine_integration_ground_east_and_stale(self) -> None:
        raw_east = {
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
            "tempC": Decimal("24.5"),
            "humidity": Decimal("68"),
            "windSpeedKmh": Decimal("11.2"),
            "weatherCode": Decimal("2"),
            "precipitationMm": Decimal("0.0"),
            "visibilityM": Decimal("10000"),
            "pm25": Decimal("18.4"),
            "pm10": Decimal("32.1"),
            "aqi": Decimal("64"),
            "aqiScale": "us_aqi",
            "pmUnit": "ug/m3",
            "ingestConfidenceScore": Decimal("83"),
            "ingestConfidenceLabel": "HIGH",
        }
        east_reading = normalize_dynamodb_item(raw_east)
        east_confidence = calculate_confidence(east_reading, FIXED_ANALYZED_AT)
        # Age = 30 min -> freshness 60 + completeness 30 + provenance 10 = 100
        self.assertEqual(east_confidence.score, 100)
        self.assertEqual(east_confidence.tier, "HIGH")
        self.assertEqual(east_confidence.components.freshness.age_minutes, 30)

        raw_stale = {
            **raw_east,
            "groundId": "GROUND_STALE",
            "groundName": "Simulated Stale Ground",
            "sourceTimestamp": "2026-12-19T04:09:00Z",
            "weatherValidTime": "2026-12-19T04:09:00Z",
            "airQualityValidTime": "2026-12-19T04:09:00Z",
            "distanceKm": Decimal("6.2"),
            "ageMinutes": Decimal("140"),
            "ingestConfidenceScore": Decimal("0"),
            "ingestConfidenceLabel": "LOW",
        }
        stale_reading = normalize_dynamodb_item(raw_stale)
        stale_confidence = calculate_confidence(stale_reading, FIXED_ANALYZED_AT)
        # Age = 141 min: 60 - ((141 - 60) * 30 / 120) = 60 - 20.25 = 39.75
        # Total = 39.75 + 30 + 10 = 79.75 -> ROUND_HALF_UP => 80 (HIGH)
        # Proves engine ignores ingestConfidenceScore=0 and distanceKm=6.2
        self.assertTrue(stale_reading.location.is_simulated_ground)
        self.assertEqual(stale_confidence.components.freshness.age_minutes, 141)
        self.assertEqual(stale_confidence.components.freshness.score, 39.75)
        self.assertEqual(stale_confidence.score, 80)
        self.assertEqual(stale_confidence.tier, "HIGH")

    def test_reading_with_modified_dataclass_remains_isolated(self) -> None:
        base = _make_reading(aq_valid_time=_iso_minutes_ago(120))
        updated = replace(base, air_quality=replace(base.air_quality, aqi=None))
        self.assertEqual(calculate_confidence(base, FIXED_ANALYZED_AT).score, 85)
        self.assertEqual(calculate_confidence(updated, FIXED_ANALYZED_AT).score, 75)


if __name__ == "__main__":
    unittest.main()
