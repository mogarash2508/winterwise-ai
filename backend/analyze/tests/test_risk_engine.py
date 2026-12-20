"""Offline deterministic unit tests for the Winter Risk Score Engine."""

from __future__ import annotations

from dataclasses import replace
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
    RiskConfig,
    calculate_aqi_risk,
    calculate_precipitation_rate_mm_h,
    calculate_precipitation_risk,
    calculate_temperature_risk,
    calculate_visibility_risk,
    calculate_wind_risk,
    calculate_winter_risk,
    classify_risk_level,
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


def _make_reading(
    *,
    aqi: float | int | None = 40,
    aqi_scale: str | None = "us_aqi",
    temp_c: float | int | None = 22,
    visibility_km: float | int | None = 10.0,
    wind_speed_kmh: float | int | None = 8,
    precipitation_mm: float | int | None = 0.0,
    precipitation_interval_seconds: int | None = 900,
    weather_code: int | None = 1,
    ingest_confidence_score: float | int | None = 95,
    ingest_distance_km: float | int | None = 0.6,
    ingest_age_minutes: float | int | None = 10,
) -> NormalizedReading:
    """Build an immutable NormalizedReading fixture for Winter Risk tests."""
    return NormalizedReading(
        location=LocationData(
            ground_id="GROUND_EAST",
            ground_name="East Hostel Ground",
            latitude=9.8821,
            longitude=78.0815,
            is_simulated_ground=False,
        ),
        weather=WeatherData(
            temp_c=temp_c,
            humidity_pct=65,
            wind_speed_kmh=wind_speed_kmh,
            weather_code=weather_code,
            precipitation_mm=precipitation_mm,
            visibility_km=visibility_km,
            provenance=ProvenanceData(
                source="open-meteo-forecast",
                data_source_type="model_based",
                fetched_at="2026-12-19T06:29:00Z",
                valid_time="2026-12-19T06:15:00Z",
                source_updated_at=None,
            ),
            precipitation_interval_seconds=precipitation_interval_seconds,
        ),
        air_quality=AirQualityData(
            pm25_ug_m3=12.0,
            pm10_ug_m3=22.0,
            aqi=aqi,
            aqi_scale=aqi_scale,
            pm_unit="ug/m3",
            is_cpcb_national_aqi=False,
            provenance=ProvenanceData(
                source="open-meteo-air-quality",
                data_source_type="model_based",
                fetched_at="2026-12-19T06:29:00Z",
                valid_time="2026-12-19T06:00:00Z",
                source_updated_at=None,
            ),
            station=StationData(available=False, id=None, name=None, distance_km=None),
        ),
        raw_metadata=RawMetadata(
            dynamodb_sort_key_timestamp="2026-12-19T06:29:00Z",
            source_timestamp_min="2026-12-19T06:00:00Z",
            ingest_distance_km_unverified=ingest_distance_km,
            ingest_age_minutes_ignored=ingest_age_minutes,
            ingest_confidence_score_ignored=ingest_confidence_score,
            ingest_confidence_label_ignored="HIGH",
        ),
    )


class TestRiskComponentCurves(unittest.TestCase):
    """Tests verifying exact Decimal sub-score curves across all breakpoints."""

    def setUp(self) -> None:
        self.cfg = RiskConfig()

    def test_aqi_curve_breakpoints(self) -> None:
        expected = [
            (Decimal("0"), Decimal("0")),
            (Decimal("50"), Decimal("20")),
            (Decimal("75"), Decimal("32.5")),
            (Decimal("100"), Decimal("45")),
            (Decimal("150"), Decimal("70")),
            (Decimal("200"), Decimal("85")),
            (Decimal("300"), Decimal("95")),
            (Decimal("500"), Decimal("100")),
            (Decimal("700"), Decimal("100")),
        ]
        for aqi, exp in expected:
            with self.subTest(aqi=aqi):
                self.assertEqual(calculate_aqi_risk(aqi, self.cfg), exp)

    def test_temperature_curve_breakpoints_cold_comfort_and_heat(self) -> None:
        expected = [
            (Decimal("-15"), Decimal("100")),
            (Decimal("-10"), Decimal("100")),
            (Decimal("0"), Decimal("70")),
            (Decimal("10"), Decimal("30")),
            (Decimal("14"), Decimal("15")),
            (Decimal("18"), Decimal("0")),
            (Decimal("22"), Decimal("0")),
            (Decimal("26"), Decimal("0")),
            (Decimal("32"), Decimal("35")),
            (Decimal("38"), Decimal("75")),
            (Decimal("43"), Decimal("100")),
            (Decimal("50"), Decimal("100")),
        ]
        for temp, exp in expected:
            with self.subTest(temp=temp):
                self.assertEqual(calculate_temperature_risk(temp, self.cfg), exp)

    def test_visibility_curve_and_fog_code_floors(self) -> None:
        for vis, exp in (
            (Decimal("12"), Decimal("0")),
            (Decimal("10"), Decimal("0")),
            (Decimal("5"), Decimal("25")),
            (Decimal("2"), Decimal("55")),
            (Decimal("0.5"), Decimal("85")),
            (Decimal("0"), Decimal("100")),
        ):
            with self.subTest(vis=vis):
                score, note = calculate_visibility_risk(vis, 1, self.cfg)
                self.assertEqual(score, exp)
                self.assertIsNone(note)

        # Fog code 45 floors clear visibility to 45
        s45, note45 = calculate_visibility_risk(Decimal("10"), 45, self.cfg)
        self.assertEqual(s45, Decimal("45"))
        self.assertIsNotNone(note45)

        # Fog code 48 floors clear visibility to 60
        s48, note48 = calculate_visibility_risk(Decimal("10"), 48, self.cfg)
        self.assertEqual(s48, Decimal("60"))
        self.assertIsNotNone(note48)

        # Fog floor never lowers a worse measured visibility risk
        s_low, note_low = calculate_visibility_risk(Decimal("0.5"), 45, self.cfg)
        self.assertEqual(s_low, Decimal("85"))
        self.assertIsNone(note_low)

    def test_wind_curve_breakpoints(self) -> None:
        for wind, exp in (
            (Decimal("0"), Decimal("0")),
            (Decimal("12"), Decimal("0")),
            (Decimal("25"), Decimal("30")),
            (Decimal("40"), Decimal("65")),
            (Decimal("60"), Decimal("90")),
            (Decimal("80"), Decimal("100")),
            (Decimal("100"), Decimal("100")),
        ):
            with self.subTest(wind=wind):
                self.assertEqual(calculate_wind_risk(wind, self.cfg), exp)

    def test_precipitation_rate_and_curve(self) -> None:
        rate = calculate_precipitation_rate_mm_h(Decimal("1.5"), 900)
        self.assertEqual(rate, Decimal("6"))
        for mm_h, exp in (
            (Decimal("0"), Decimal("0")),
            (Decimal("1"), Decimal("25")),
            (Decimal("5"), Decimal("60")),
            (Decimal("15"), Decimal("85")),
            (Decimal("25"), Decimal("100")),
            (Decimal("40"), Decimal("100")),
        ):
            with self.subTest(mm_h=mm_h):
                self.assertEqual(calculate_precipitation_risk(mm_h, self.cfg), exp)


class TestWinterRiskCalculation(unittest.TestCase):
    """Tests for activity profiles, overrides, missing/malformed data, and decisions."""

    def test_pleasant_complete_conditions_return_low_go(self) -> None:
        result = calculate_winter_risk(_make_reading(), "walking")
        # AQI 40 -> 16; weight 35 => 16 * 0.35 = 5.6 -> ROUND_HALF_UP => 6
        self.assertEqual(result.score, 6)
        self.assertEqual(result.level, "LOW")
        self.assertEqual(result.risk_decision, "GO")
        self.assertEqual(result.available_weight, 100)
        self.assertEqual(result.completeness_ratio, 1.0)
        self.assertFalse(result.is_partial_data)
        self.assertEqual(result.override_reasons, ())
        self.assertEqual(result.components["aqi"].note, "US AQI (not CPCB National AQI)")

    def test_activity_weight_profiles_differ_deterministically(self) -> None:
        # High AQI favors higher risk for running/kids_play than cycling
        high_aqi = _make_reading(aqi=160, temp_c=22, visibility_km=10, wind_speed_kmh=5)
        run_res = calculate_winter_risk(high_aqi, "running")
        cycle_res = calculate_winter_risk(high_aqi, "cycling")
        walk_res = calculate_winter_risk(high_aqi, "walking")
        kids_res = calculate_winter_risk(high_aqi, "kids_play")
        work_res = calculate_winter_risk(high_aqi, "outdoor_work")
        self.assertGreater(run_res.score, walk_res.score)  # type: ignore[operator]
        self.assertGreater(walk_res.score, cycle_res.score)  # type: ignore[operator]
        self.assertEqual(run_res.score, kids_res.score)
        self.assertEqual(work_res.profile_used, "outdoor_work")

        # Poor visibility & wind favor higher risk for cycling than running
        foggy_windy = _make_reading(
            aqi=25, temp_c=22, visibility_km=1.0, wind_speed_kmh=35
        )
        fog_cycle = calculate_winter_risk(foggy_windy, "cycling")
        fog_run = calculate_winter_risk(foggy_windy, "running")
        self.assertGreater(fog_cycle.score, fog_run.score)  # type: ignore[operator]

    def test_unknown_activity_uses_default_profile_with_warning(self) -> None:
        result = calculate_winter_risk(_make_reading(), "SkateBoarding")
        self.assertEqual(result.activity, "skateboarding")
        self.assertEqual(result.profile_used, "default")
        self.assertTrue(any("default weight profile" in w for w in result.warnings))

    def test_all_six_frontend_activities_have_dedicated_profiles(self) -> None:
        expected_mappings = {
            "walking": config.RISK_ACTIVITY_WEIGHTS["walking"],
            "cycling": config.RISK_ACTIVITY_WEIGHTS["cycling"],
            "travelling": config.RISK_ACTIVITY_WEIGHTS["commuting"],
            "outdoor_sports": config.RISK_ACTIVITY_WEIGHTS["running"],
            "college_commute": config.RISK_ACTIVITY_WEIGHTS["commuting"],
            "outdoor_events": config.RISK_ACTIVITY_WEIGHTS["outdoor_work"],
        }
        reading = _make_reading(
            aqi=140, temp_c=14, visibility_km=3.0, wind_speed_kmh=22, precipitation_mm=1.0
        )
        for activity_id, expected_weights in expected_mappings.items():
            with self.subTest(activity_id=activity_id):
                self.assertIn(activity_id, config.RISK_ACTIVITY_WEIGHTS)
                actual_weights = config.RISK_ACTIVITY_WEIGHTS[activity_id]
                self.assertEqual(actual_weights, expected_weights)
                self.assertEqual(sum(actual_weights.values()), 100)

                res = calculate_winter_risk(reading, f"  {activity_id.upper()}  ")
                self.assertEqual(res.activity, activity_id)
                self.assertEqual(res.profile_used, activity_id)
                self.assertFalse(
                    any("default weight profile" in w for w in res.warnings),
                    f"Unexpected default-profile fallback warning for {activity_id}",
                )
                self.assertFalse(
                    any("unrecognized_activity_default_profile" in w for w in res.warnings)
                )
                for comp_name, expected_w in expected_weights.items():
                    self.assertEqual(res.components[comp_name].weight, expected_w)

        # Confirm every profile in RISK_ACTIVITY_WEIGHTS sums to 100
        for profile_name, weights in config.RISK_ACTIVITY_WEIGHTS.items():
            with self.subTest(profile_name=profile_name):
                self.assertEqual(sum(weights.values()), 100)

    def test_invalid_activity_raises_value_error(self) -> None:
        for bad_activity in ("", "   ", 123, None):
            with self.subTest(bad_activity=bad_activity):
                with self.assertRaises(ValueError):
                    calculate_winter_risk(_make_reading(), bad_activity)  # type: ignore[arg-type]

    def test_severe_wmo_weather_codes_force_delay(self) -> None:
        for code in (95, 96, 97, 99, 56, 57, 66, 67, 82, 86):
            with self.subTest(code=code):
                # Even on otherwise pleasant conditions
                res = calculate_winter_risk(
                    _make_reading(weather_code=code), "walking"
                )
                self.assertEqual(res.risk_decision, "DELAY")
                self.assertIn(f"severe_weather_code_{code}", res.override_reasons)

                # Even when all environmental measurements are missing
                missing_all = _make_reading(
                    aqi=None,
                    temp_c=None,
                    visibility_km=None,
                    wind_speed_kmh=None,
                    precipitation_mm=None,
                    precipitation_interval_seconds=None,
                    weather_code=code,
                )
                res_missing = calculate_winter_risk(missing_all, "walking")
                self.assertIsNone(res_missing.score)
                self.assertEqual(res_missing.level, "UNKNOWN")
                self.assertEqual(res_missing.risk_decision, "DELAY")

    def test_wmo_65_and_75_apply_caution_floor_when_interval_missing(self) -> None:
        for code in (65, 75):
            with self.subTest(code=code):
                res_no_interval = calculate_winter_risk(
                    _make_reading(
                        weather_code=code,
                        precipitation_mm=2.0,
                        precipitation_interval_seconds=None,
                    ),
                    "walking",
                )
                self.assertEqual(res_no_interval.risk_decision, "CAUTION")
                self.assertIn(
                    f"caution_weather_code_{code}_missing_interval",
                    res_no_interval.override_reasons,
                )

                # With valid low-rate interval present, floor is NOT triggered
                res_with_interval = calculate_winter_risk(
                    _make_reading(
                        weather_code=code,
                        precipitation_mm=0.0,
                        precipitation_interval_seconds=900,
                    ),
                    "walking",
                )
                self.assertEqual(res_with_interval.risk_decision, "GO")
                self.assertEqual(res_with_interval.override_reasons, ())

                # With missing core data + missing interval, still at least CAUTION
                res_core_missing = calculate_winter_risk(
                    _make_reading(
                        weather_code=code,
                        aqi=None,
                        temp_c=None,
                        precipitation_interval_seconds=None,
                    ),
                    "walking",
                )
                self.assertIsNone(res_core_missing.score)
                self.assertEqual(res_core_missing.risk_decision, "CAUTION")

    def test_extreme_single_hazard_overrides_force_delay(self) -> None:
        cases = [
            ({"aqi": 220}, "extreme_aqi"),
            ({"temp_c": -6}, "extreme_temperature"),
            ({"temp_c": 41}, "extreme_temperature"),
            ({"visibility_km": 0.2}, "extreme_low_visibility"),
            ({"wind_speed_kmh": 65}, "extreme_wind"),
            (
                {"precipitation_mm": 5.0, "precipitation_interval_seconds": 900},
                "extreme_precipitation_rate",  # 20 mm/h > 15 mm/h
            ),
        ]
        for overrides, expected_reason in cases:
            with self.subTest(expected_reason=expected_reason):
                res = calculate_winter_risk(
                    _make_reading(**overrides), "walking"
                )
                self.assertEqual(res.risk_decision, "DELAY")
                self.assertIn(expected_reason, res.override_reasons)

    def test_precipitation_interval_missing_or_invalid_excludes_weight(self) -> None:
        for bad_interval in (None, 0, -900, True, False, Decimal("900.5")):
            with self.subTest(bad_interval=bad_interval):
                res = calculate_winter_risk(
                    _make_reading(
                        precipitation_mm=0.0,
                        precipitation_interval_seconds=bad_interval,  # type: ignore[arg-type]
                    ),
                    "walking",
                )
                self.assertFalse(res.components["precipitation"].available)
                self.assertIsNone(res.components["precipitation"].score)
                self.assertEqual(res.available_weight, 90)
                self.assertTrue(res.is_partial_data)
                # LOW risk + partial data must NOT allow unqualified GO
                self.assertEqual(res.level, "LOW")
                self.assertEqual(res.risk_decision, "CAUTION")

    def test_precipitation_converted_using_actual_interval_not_assumed_hour(self) -> None:
        # 1.5 mm over 900s = 6.0 mm/h (heavy rain sub-score ~62.5)
        res_15m = calculate_winter_risk(
            _make_reading(precipitation_mm=1.5, precipitation_interval_seconds=900),
            "walking",
        )
        # 1.5 mm over 3600s = 1.5 mm/h (light-mod sub-score ~29.38)
        res_1h = calculate_winter_risk(
            _make_reading(precipitation_mm=1.5, precipitation_interval_seconds=3600),
            "walking",
        )
        self.assertEqual(res_15m.components["precipitation"].value, 6)
        self.assertEqual(res_1h.components["precipitation"].value, 1.5)
        self.assertGreater(
            res_15m.components["precipitation"].score,  # type: ignore[operator]
            res_1h.components["precipitation"].score,  # type: ignore[operator]
        )

    def test_fog_code_with_missing_visibility_never_fabricates_data(self) -> None:
        res = calculate_winter_risk(
            _make_reading(visibility_km=None, weather_code=48), "walking"
        )
        self.assertFalse(res.components["visibility"].available)
        self.assertIsNone(res.components["visibility"].score)
        self.assertEqual(res.available_weight, 80)
        self.assertEqual(res.components["visibility"].note, "missing_with_fog_code_48")
        self.assertTrue(any("not fabricated" in w for w in res.warnings))

    def test_missing_core_or_low_weight_returns_insufficient_data(self) -> None:
        # Both core inputs (AQI + temp) missing even though weight = 45 < 60
        res_core = calculate_winter_risk(
            _make_reading(aqi=None, temp_c=None), "walking"
        )
        self.assertIsNone(res_core.score)
        self.assertEqual(res_core.level, "UNKNOWN")
        self.assertEqual(res_core.risk_decision, "INSUFFICIENT_DATA")

        # Cycling: aqi(30) + temp(10) + precip(10) = 50 < 60 min weight
        res_low_weight = calculate_winter_risk(
            _make_reading(visibility_km=None, wind_speed_kmh=None), "cycling"
        )
        self.assertIsNone(res_low_weight.score)
        self.assertEqual(res_low_weight.level, "UNKNOWN")
        self.assertEqual(res_low_weight.risk_decision, "INSUFFICIENT_DATA")

    def test_malformed_values_and_wrong_aqi_scale_excluded(self) -> None:
        res = calculate_winter_risk(
            _make_reading(
                aqi=float("nan"),
                temp_c=True,
                visibility_km=-2,
                wind_speed_kmh="fast",  # type: ignore[arg-type]
                precipitation_mm=float("inf"),
            ),
            "walking",
        )
        self.assertIsNone(res.score)
        self.assertEqual(res.available_weight, 0)
        self.assertEqual(res.risk_decision, "INSUFFICIENT_DATA")

        wrong_scale = calculate_winter_risk(
            _make_reading(aqi=50, aqi_scale="cpcb_national"), "walking"
        )
        self.assertFalse(wrong_scale.components["aqi"].available)
        self.assertEqual(wrong_scale.components["aqi"].note, "invalid_scale")
        self.assertTrue(wrong_scale.is_partial_data)

    def test_tier_boundaries_and_ignores_ingest_snapshots(self) -> None:
        self.assertEqual(classify_risk_level(0), "LOW")
        self.assertEqual(classify_risk_level(29), "LOW")
        self.assertEqual(classify_risk_level(30), "MODERATE")
        self.assertEqual(classify_risk_level(59), "MODERATE")
        self.assertEqual(classify_risk_level(60), "HIGH")
        self.assertEqual(classify_risk_level(100), "HIGH")
        self.assertEqual(classify_risk_level(None), "UNKNOWN")

        r1 = _make_reading(
            ingest_confidence_score=0, ingest_distance_km=50, ingest_age_minutes=999
        )
        r2 = _make_reading(
            ingest_confidence_score=100, ingest_distance_km=0.1, ingest_age_minutes=1
        )
        self.assertEqual(
            calculate_winter_risk(r1, "walking").score,
            calculate_winter_risk(r2, "walking").score,
        )

    def test_does_not_mutate_reading_and_serializes_json(self) -> None:
        reading = _make_reading()
        snapshot = reading.to_dict()
        result = calculate_winter_risk(reading, "running")
        self.assertEqual(reading.to_dict(), snapshot)

        decoded = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(decoded["level"], "LOW")
        self.assertEqual(decoded["riskDecision"], "GO")
        self.assertTrue(decoded["provisional"])

    def test_config_validation_rejects_invalid_values(self) -> None:
        bad_weights = {
            "default": {"aqi": 40, "temp": 20, "visibility": 20, "wind": 15, "precipitation": 10}
        }
        invalid_kwargs = [
            {"min_confidence_for_go": 101},
            {"min_confidence_for_go": True},
            {"moderate_min": 60, "high_min": 60},
            {"moderate_min": True},
            {"min_available_weight": 0},
            {"activity_weights": bad_weights},
            {"activity_weights": {"walking": config.RISK_ACTIVITY_WEIGHTS["walking"]}},
            {"severe_weather_codes": frozenset({True})},
            {"severe_weather_codes": frozenset({120})},
            {"fog_code_floors": {45: 101}},
            {"extreme_cold_c": 40, "extreme_heat_c": 40},
            {"aqi_breakpoints": ((Decimal("100"), Decimal("45")), (Decimal("50"), Decimal("20")))},
            {"visibility_breakpoints": ((Decimal("5"), Decimal("25")), (Decimal("10"), Decimal("0")))},
        ]
        for kwargs in invalid_kwargs:
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    config.validate_risk_config(**kwargs)

        with self.assertRaises(ValueError):
            RiskConfig(high_min=20, moderate_min=30).validate()

    def test_normalizer_integration_ground_east_and_stale(self) -> None:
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
            "tempC": Decimal("22.0"),
            "humidity": Decimal("65"),
            "windSpeedKmh": Decimal("8.0"),
            "weatherCode": Decimal("1"),
            "precipitationMm": Decimal("0.0"),
            "visibilityM": Decimal("10000"),
            "pm25": Decimal("10.0"),
            "pm10": Decimal("20.0"),
            "aqi": Decimal("40"),
            "aqiScale": "us_aqi",
            "pmUnit": "ug/m3",
            "ingestConfidenceScore": Decimal("83"),
            "ingestConfidenceLabel": "HIGH",
        }
        # Without precipitationIntervalSeconds (current ingest behavior) -> partial CAUTION
        east_no_interval = normalize_dynamodb_item(raw_east)
        res_partial = calculate_winter_risk(east_no_interval, "walking")
        self.assertTrue(res_partial.is_partial_data)
        self.assertEqual(res_partial.available_weight, 90)
        self.assertEqual(res_partial.level, "LOW")
        self.assertEqual(res_partial.risk_decision, "CAUTION")

        # With precipitationIntervalSeconds present -> complete GO
        east_with_interval = normalize_dynamodb_item(
            {**raw_east, "precipitationIntervalSeconds": Decimal("900")}
        )
        res_complete = calculate_winter_risk(east_with_interval, "walking")
        self.assertFalse(res_complete.is_partial_data)
        self.assertEqual(res_complete.available_weight, 100)
        self.assertEqual(res_complete.score, 6)
        self.assertEqual(res_complete.risk_decision, "GO")

        # GROUND_STALE without interval -> partial, ignores ingestConfidenceScore=0
        stale_reading = normalize_dynamodb_item(
            {
                **raw_east,
                "groundId": "GROUND_STALE",
                "tempC": Decimal("18.5"),
                "visibilityM": Decimal("8000"),
                "aqi": Decimal("45"),
                "distanceKm": Decimal("6.2"),
                "ageMinutes": Decimal("140"),
                "ingestConfidenceScore": Decimal("0"),
                "ingestConfidenceLabel": "LOW",
            }
        )
        res_stale = calculate_winter_risk(stale_reading, "walking")
        self.assertTrue(stale_reading.location.is_simulated_ground)
        self.assertEqual(res_stale.level, "LOW")
        self.assertEqual(res_stale.risk_decision, "CAUTION")
        self.assertFalse(res_stale.components["precipitation"].available)

        # Immutable copy check
        modified = replace(
            east_with_interval,
            weather=replace(east_with_interval.weather, weather_code=95),
        )
        self.assertEqual(calculate_winter_risk(modified, "walking").risk_decision, "DELAY")

    def test_end_to_end_precipitation_interval_flow(self) -> None:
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
            "weatherCode": Decimal("61"),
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

        # 1. With precipitationIntervalSeconds = 900 -> exact 6 mm/h
        reading = normalize_dynamodb_item(raw_item)
        self.assertEqual(reading.weather.precipitation_interval_seconds, 900)
        self.assertIsInstance(reading.weather.precipitation_interval_seconds, int)
        self.assertEqual(reading.weather.precipitation_mm, 1.5)

        res_walk = calculate_winter_risk(reading, "walking")
        precip_walk = res_walk.components["precipitation"]
        self.assertTrue(precip_walk.available)
        self.assertEqual(precip_walk.value, 6)
        self.assertEqual(precip_walk.unit, "mm/h")
        # Curve (5 -> 60, 15 -> 85): at 6 mm/h => 62.5
        self.assertEqual(precip_walk.score, 62.5)
        self.assertEqual(precip_walk.weight, 10)
        self.assertEqual(res_walk.available_weight, 100)
        # (16 * 35 + 62.5 * 10) / 100 = 11.85 -> ROUND_HALF_UP => 12
        self.assertEqual(res_walk.score, 12)
        self.assertEqual(res_walk.level, "LOW")
        self.assertEqual(res_walk.risk_decision, "GO")

        # Verify activity-specific weight is applied (outdoor_work precip weight = 15)
        res_work = calculate_winter_risk(reading, "outdoor_work")
        self.assertEqual(res_work.components["precipitation"].weight, 15)
        # (16 * 35 + 62.5 * 15) / 100 = 14.975 -> ROUND_HALF_UP => 15
        self.assertEqual(res_work.score, 15)

        # 2. Repeat with precipitationIntervalSeconds = None -> excluded, no default assumed
        reading_none = normalize_dynamodb_item(
            {**raw_item, "precipitationIntervalSeconds": None}
        )
        self.assertIsNone(reading_none.weather.precipitation_interval_seconds)

        res_none = calculate_winter_risk(reading_none, "walking")
        precip_none = res_none.components["precipitation"]
        self.assertFalse(precip_none.available)
        self.assertIsNone(precip_none.value)
        self.assertIsNone(precip_none.score)
        self.assertEqual(precip_none.note, "missing_or_invalid_interval")
        self.assertEqual(res_none.available_weight, 90)
        self.assertTrue(res_none.is_partial_data)
        self.assertEqual(res_none.risk_decision, "CAUTION")


if __name__ == "__main__":
    unittest.main()
