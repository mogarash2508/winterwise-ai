"""Offline unit tests for the DynamoDB reading normalizer."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import sys
import unittest
from typing import Any

ANALYZE_DIR = Path(__file__).resolve().parent.parent
if str(ANALYZE_DIR) not in sys.path:
    sys.path.insert(0, str(ANALYZE_DIR))

from normalizers import NormalizedReading, normalize_dynamodb_item  # noqa: E402


def _complete_item(**overrides: Any) -> dict[str, Any]:
    """Build a representative raw item matching backend/ingest/lambda_function.py."""
    item: dict[str, Any] = {
        "groundId": "GROUND_EAST",
        "timestamp": "2026-12-19T06:10:00Z",
        "groundName": "East Hostel Ground",
        "latitude": Decimal("9.8821"),
        "longitude": Decimal("78.0815"),
        "dataSourceType": "gridded-model",
        "fetchedAt": "2026-12-19T06:10:00Z",
        "sourceTimestamp": "2026-12-19T05:50:00Z",
        "weatherValidTime": "2026-12-19T06:00:00Z",
        "airQualityValidTime": "2026-12-19T05:50:00Z",
        "weatherSource": "open-meteo-forecast",
        "airQualitySource": "open-meteo-air-quality",
        "distanceKm": Decimal("0.6"),
        "ageMinutes": Decimal("20"),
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
        "ingestConfidenceScore": Decimal("87"),
        "ingestConfidenceLabel": "HIGH",
    }
    item.update(overrides)
    return item


class TestReadingNormalizer(unittest.TestCase):
    """Tests covering all normalization, provenance, unit, and edge-case rules."""

    def test_complete_representative_item(self) -> None:
        raw = _complete_item()
        result = normalize_dynamodb_item(raw)

        self.assertIsInstance(result, NormalizedReading)
        self.assertEqual(result.warnings, ())

        # Location metadata
        self.assertEqual(result.location.ground_id, "GROUND_EAST")
        self.assertEqual(result.location.ground_name, "East Hostel Ground")
        self.assertEqual(result.location.latitude, 9.8821)
        self.assertEqual(result.location.longitude, 78.0815)
        self.assertFalse(result.location.is_simulated_ground)

        # Weather values & units
        self.assertEqual(result.weather.temp_c, 24.5)
        self.assertEqual(result.weather.humidity_pct, 68)
        self.assertEqual(result.weather.wind_speed_kmh, 11.2)
        self.assertEqual(result.weather.weather_code, 2)
        self.assertEqual(result.weather.precipitation_mm, 0)
        self.assertEqual(result.weather.visibility_km, 10.0)

        # Air-quality values & units
        self.assertEqual(result.air_quality.pm25_ug_m3, 18.4)
        self.assertEqual(result.air_quality.pm10_ug_m3, 32.1)
        self.assertEqual(result.air_quality.aqi, 64)
        self.assertEqual(result.air_quality.aqi_scale, "us_aqi")
        self.assertEqual(result.air_quality.pm_unit, "ug/m3")
        self.assertFalse(result.air_quality.is_cpcb_national_aqi)

        # Separate provenance objects with gridded-model -> model_based
        self.assertIsNot(result.weather.provenance, result.air_quality.provenance)
        self.assertEqual(result.weather.provenance.data_source_type, "model_based")
        self.assertEqual(result.air_quality.provenance.data_source_type, "model_based")
        self.assertEqual(result.weather.provenance.source, "open-meteo-forecast")
        self.assertEqual(
            result.air_quality.provenance.source, "open-meteo-air-quality"
        )

        # Separate valid times & no fabricated sourceUpdatedAt
        self.assertEqual(result.weather.provenance.fetched_at, "2026-12-19T06:10:00Z")
        self.assertEqual(
            result.air_quality.provenance.fetched_at, "2026-12-19T06:10:00Z"
        )
        self.assertEqual(result.weather.provenance.valid_time, "2026-12-19T06:00:00Z")
        self.assertEqual(
            result.air_quality.provenance.valid_time, "2026-12-19T05:50:00Z"
        )
        self.assertIsNone(result.weather.provenance.source_updated_at)
        self.assertIsNone(result.air_quality.provenance.source_updated_at)

        # Physical station unavailable; distanceKm not copied into station
        self.assertFalse(result.air_quality.station.available)
        self.assertIsNone(result.air_quality.station.id)
        self.assertIsNone(result.air_quality.station.name)
        self.assertIsNone(result.air_quality.station.distance_km)

        # Raw metadata preserves ignored ingest snapshots
        self.assertEqual(
            result.raw_metadata.dynamodb_sort_key_timestamp, "2026-12-19T06:10:00Z"
        )
        self.assertEqual(
            result.raw_metadata.source_timestamp_min, "2026-12-19T05:50:00Z"
        )
        self.assertEqual(result.raw_metadata.ingest_distance_km_unverified, 0.6)
        self.assertEqual(result.raw_metadata.ingest_age_minutes_ignored, 20)
        self.assertEqual(result.raw_metadata.ingest_confidence_score_ignored, 87)
        self.assertEqual(result.raw_metadata.ingest_confidence_label_ignored, "HIGH")

    def test_ground_stale_detection(self) -> None:
        stale = normalize_dynamodb_item(_complete_item(groundId="GROUND_STALE"))
        self.assertTrue(stale.location.is_simulated_ground)

        for live_id in ("GROUND_EAST", "GROUND_WEST", "GROUND_CITY"):
            with self.subTest(ground_id=live_id):
                live = normalize_dynamodb_item(_complete_item(groundId=live_id))
                self.assertFalse(live.location.is_simulated_ground)

    def test_decimal_conversion_types(self) -> None:
        result = normalize_dynamodb_item(
            _complete_item(
                tempC=Decimal("19.75"),
                humidity=Decimal("70"),
                weatherCode=Decimal("3"),
                pm25=Decimal("12.0"),
            )
        )
        self.assertIsInstance(result.weather.temp_c, float)
        self.assertIsInstance(result.weather.humidity_pct, int)
        self.assertIsInstance(result.weather.weather_code, int)
        self.assertIsInstance(result.air_quality.pm25_ug_m3, int)

    def test_visibility_conversion_meters_to_km(self) -> None:
        result = normalize_dynamodb_item(_complete_item(visibilityM=Decimal("2500")))
        self.assertEqual(result.weather.visibility_km, 2.5)
        self.assertIsInstance(result.weather.visibility_km, float)

    def test_null_precipitation_visibility_and_pollutants(self) -> None:
        result = normalize_dynamodb_item(
            _complete_item(
                precipitationMm=None,
                visibilityM=None,
                pm25=None,
                pm10=None,
            )
        )
        self.assertIsNone(result.weather.precipitation_mm)
        self.assertIsNone(result.weather.visibility_km)
        self.assertIsNone(result.air_quality.pm25_ug_m3)
        self.assertIsNone(result.air_quality.pm10_ug_m3)

    def test_unknown_data_source_type_becomes_unknown(self) -> None:
        for bad_type in (None, "", "mystery-sensor"):
            with self.subTest(bad_type=bad_type):
                result = normalize_dynamodb_item(
                    _complete_item(dataSourceType=bad_type)
                )
                self.assertEqual(result.weather.provenance.data_source_type, "unknown")
                self.assertEqual(
                    result.air_quality.provenance.data_source_type, "unknown"
                )

    def test_missing_attributes_preserved_as_none_with_warnings(self) -> None:
        result = normalize_dynamodb_item({})
        self.assertIsNone(result.location.ground_id)
        self.assertFalse(result.location.is_simulated_ground)
        self.assertIsNone(result.weather.temp_c)
        self.assertIsNone(result.weather.visibility_km)
        self.assertIsNone(result.air_quality.pm25_ug_m3)
        self.assertIsNone(result.air_quality.aqi)
        self.assertEqual(result.weather.provenance.data_source_type, "unknown")
        self.assertFalse(result.air_quality.station.available)
        self.assertFalse(result.air_quality.is_cpcb_national_aqi)
        self.assertTrue(len(result.warnings) >= 4)

    def test_invalid_timestamps_warn_without_replacement(self) -> None:
        result = normalize_dynamodb_item(
            _complete_item(
                fetchedAt="not-a-timestamp",
                weatherValidTime=12345,
                airQualityValidTime="2026-13-99T99:99:99Z",
            )
        )
        self.assertIsNone(result.weather.provenance.fetched_at)
        self.assertIsNone(result.weather.provenance.valid_time)
        self.assertIsNone(result.air_quality.provenance.valid_time)
        joined = " ".join(result.warnings)
        self.assertIn("fetchedAt", joined)
        self.assertIn("weatherValidTime", joined)
        self.assertIn("airQualityValidTime", joined)

    def test_timezone_offset_timestamp_normalized_to_utc(self) -> None:
        result = normalize_dynamodb_item(
            _complete_item(weatherValidTime="2026-12-19T11:30:00+05:30")
        )
        self.assertEqual(result.weather.provenance.valid_time, "2026-12-19T06:00:00Z")

    def test_invalid_numeric_values_do_not_crash(self) -> None:
        result = normalize_dynamodb_item(
            _complete_item(
                tempC="warm",
                humidity=True,
                weatherCode=Decimal("2.5"),
                pm25=["bad"],
                visibilityM="far",
            )
        )
        self.assertIsNone(result.weather.temp_c)
        self.assertIsNone(result.weather.humidity_pct)
        self.assertIsNone(result.weather.weather_code)
        self.assertIsNone(result.air_quality.pm25_ug_m3)
        self.assertIsNone(result.weather.visibility_km)
        self.assertTrue(len(result.warnings) >= 5)

    def test_nan_and_infinity_rejected(self) -> None:
        for bad_num in (
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
            float("nan"),
            float("inf"),
            float("-inf"),
            "NaN",
            "Infinity",
        ):
            with self.subTest(bad_num=bad_num):
                result = normalize_dynamodb_item(_complete_item(tempC=bad_num))
                self.assertIsNone(result.weather.temp_c)
                self.assertTrue(
                    any("tempC" in warning for warning in result.warnings)
                )

    def test_aqi_remains_us_aqi_not_cpcb(self) -> None:
        result = normalize_dynamodb_item(_complete_item(aqiScale="US_AQI"))
        self.assertEqual(result.air_quality.aqi_scale, "us_aqi")
        self.assertFalse(result.air_quality.is_cpcb_national_aqi)

    def test_non_dict_item_raises_value_error(self) -> None:
        with self.assertRaises(ValueError):
            normalize_dynamodb_item("not-a-dict")  # type: ignore[arg-type]

    def test_to_dict_is_json_serializable(self) -> None:
        import json

        data = normalize_dynamodb_item(_complete_item()).to_dict()
        serialized = json.dumps(data)
        self.assertIn('"model_based"', serialized)
        self.assertIn('"visibility_km": 10.0', serialized)

    def test_precipitation_interval_seconds_valid_and_missing(self) -> None:
        missing = normalize_dynamodb_item(_complete_item())
        self.assertIsNone(missing.weather.precipitation_interval_seconds)

        valid_int = normalize_dynamodb_item(
            _complete_item(precipitationIntervalSeconds=Decimal("900"))
        )
        self.assertEqual(valid_int.weather.precipitation_interval_seconds, 900)
        self.assertIsInstance(valid_int.weather.precipitation_interval_seconds, int)

        explicit_null = normalize_dynamodb_item(
            _complete_item(precipitationIntervalSeconds=None)
        )
        self.assertIsNone(explicit_null.weather.precipitation_interval_seconds)

    def test_precipitation_interval_seconds_invalid_values_rejected(self) -> None:
        for bad_interval in (
            0,
            -900,
            Decimal("900.5"),
            900.25,
            True,
            False,
            "invalid",
            Decimal("NaN"),
            Decimal("Infinity"),
            float("inf"),
        ):
            with self.subTest(bad_interval=bad_interval):
                result = normalize_dynamodb_item(
                    _complete_item(precipitationIntervalSeconds=bad_interval)
                )
                self.assertIsNone(result.weather.precipitation_interval_seconds)
                self.assertTrue(
                    any(
                        "precipitationIntervalSeconds" in warning
                        for warning in result.warnings
                    )
                )


if __name__ == "__main__":
    unittest.main()
