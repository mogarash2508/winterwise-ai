"""DynamoDB item normalizer for AnalyzeActivity.

Converts raw DynamoDB items written by ``backend/ingest/lambda_function.py``
into an immutable, validated ``NormalizedReading`` structure suitable for
future deterministic scoring engines.

This module performs data conversion and validation only. It does NOT
compute confidence scores, Winter Risk scores, or activity decisions, and it
does NOT make AWS or network calls.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import math
from typing import Any

import config


_DATA_SOURCE_TYPE_MAP: dict[str, str] = {
    "gridded-model": "model_based",
    "gridded_model": "model_based",
    "model-based": "model_based",
    "model_based": "model_based",
}


@dataclass(frozen=True)
class LocationData:
    """Normalized location metadata."""

    ground_id: str | None
    ground_name: str | None
    latitude: float | int | None
    longitude: float | int | None
    is_simulated_ground: bool


@dataclass(frozen=True)
class ProvenanceData:
    """Normalized domain-specific provenance and timestamp metadata."""

    source: str | None
    data_source_type: str
    fetched_at: str | None
    valid_time: str | None
    source_updated_at: str | None


@dataclass(frozen=True)
class StationData:
    """Physical monitoring-station metadata (unavailable for gridded models)."""

    available: bool
    id: str | None
    name: str | None
    distance_km: float | None


@dataclass(frozen=True)
class WeatherData:
    """Normalized weather measurements and provenance."""

    temp_c: float | int | None
    humidity_pct: float | int | None
    wind_speed_kmh: float | int | None
    weather_code: int | None
    precipitation_mm: float | int | None
    visibility_km: float | None
    provenance: ProvenanceData
    precipitation_interval_seconds: int | None = None


@dataclass(frozen=True)
class AirQualityData:
    """Normalized air-quality measurements, provenance, and station status."""

    pm25_ug_m3: float | int | None
    pm10_ug_m3: float | int | None
    aqi: float | int | None
    aqi_scale: str | None
    pm_unit: str | None
    is_cpcb_national_aqi: bool
    provenance: ProvenanceData
    station: StationData


@dataclass(frozen=True)
class RawMetadata:
    """Audit metadata preserved from DynamoDB but excluded from live scoring."""

    dynamodb_sort_key_timestamp: str | None
    source_timestamp_min: str | None
    ingest_distance_km_unverified: float | int | None
    ingest_age_minutes_ignored: float | int | None
    ingest_confidence_score_ignored: float | int | None
    ingest_confidence_label_ignored: str | None


@dataclass(frozen=True)
class NormalizedReading:
    """Canonical internal representation of one DynamoDB environmental item."""

    location: LocationData
    weather: WeatherData
    air_quality: AirQualityData
    raw_metadata: RawMetadata
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        data = asdict(self)
        data["warnings"] = list(self.warnings)
        return data


def _normalize_string(value: Any) -> str | None:
    """Return a stripped non-empty string or None."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped if stripped else None


def _normalize_data_source_type(value: Any) -> str:
    """Map raw dataSourceType values to canonical internal names."""
    raw = _normalize_string(value)
    if raw is None:
        return "unknown"
    return _DATA_SOURCE_TYPE_MAP.get(raw.lower(), "unknown")


def _normalize_aqi_scale(value: Any) -> str | None:
    """Normalize AQI scale identifier without mislabeling as CPCB."""
    raw = _normalize_string(value)
    if raw is None:
        return None
    lowered = raw.lower()
    if lowered == "us_aqi":
        return "us_aqi"
    return lowered


def _parse_number(
    value: Any,
    field_name: str,
    warnings: list[str],
) -> int | float | None:
    """Safely convert Decimal/numeric inputs to finite Python int or float."""
    if value is None:
        return None
    if isinstance(value, bool):
        warnings.append(f"Invalid numeric value for '{field_name}'.")
        return None

    if isinstance(value, Decimal):
        if not value.is_finite():
            warnings.append(f"Non-finite numeric value rejected for '{field_name}'.")
            return None
        if value == value.to_integral_value():
            return int(value)
        result = float(value)
        if not math.isfinite(result):
            warnings.append(f"Non-finite numeric value rejected for '{field_name}'.")
            return None
        return result

    if isinstance(value, int):
        return value

    if isinstance(value, float):
        if not math.isfinite(value):
            warnings.append(f"Non-finite numeric value rejected for '{field_name}'.")
            return None
        if value.is_integer():
            return int(value)
        return value

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            dec = Decimal(stripped)
        except InvalidOperation:
            warnings.append(f"Invalid numeric value for '{field_name}'.")
            return None
        return _parse_number(dec, field_name, warnings)

    warnings.append(f"Invalid numeric value for '{field_name}'.")
    return None


def _parse_integer(
    value: Any,
    field_name: str,
    warnings: list[str],
) -> int | None:
    """Safely parse an exact integer field (e.g. WMO weatherCode)."""
    parsed = _parse_number(value, field_name, warnings)
    if parsed is None:
        return None
    if isinstance(parsed, int):
        return parsed
    warnings.append(f"Expected integer value for '{field_name}'.")
    return None


def _parse_positive_integer(
    value: Any,
    field_name: str,
    warnings: list[str],
) -> int | None:
    """Safely parse a strictly positive exact integer field (e.g. interval seconds)."""
    parsed = _parse_integer(value, field_name, warnings)
    if parsed is None:
        return None
    if parsed <= 0:
        warnings.append(f"Expected positive integer value for '{field_name}'.")
        return None
    return parsed


def _normalize_timestamp(
    value: Any,
    field_name: str,
    warnings: list[str],
) -> str | None:
    """Validate an ISO-8601 timestamp and normalize it to UTC (``...Z``)."""
    if value is None:
        warnings.append(f"Missing timestamp for '{field_name}'.")
        return None
    if not isinstance(value, str):
        warnings.append(f"Invalid timestamp for '{field_name}'.")
        return None

    stripped = value.strip()
    if not stripped:
        warnings.append(f"Missing timestamp for '{field_name}'.")
        return None

    candidate = stripped[:-1] + "+00:00" if stripped.endswith("Z") else stripped
    try:
        dt = datetime.fromisoformat(candidate)
    except ValueError:
        warnings.append(f"Invalid timestamp for '{field_name}'.")
        return None

    if dt.tzinfo is None:
        warnings.append(
            f"Timestamp '{field_name}' lacked timezone offset; assumed UTC."
        )
        dt = dt.replace(tzinfo=timezone.utc)

    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _convert_visibility_m_to_km(
    value: Any,
    warnings: list[str],
) -> float | None:
    """Convert visibility from meters to kilometers, preserving None."""
    visibility_m = _parse_number(value, "visibilityM", warnings)
    if visibility_m is None:
        return None
    return float(visibility_m) / 1000.0


def normalize_dynamodb_item(item: dict[str, Any]) -> NormalizedReading:
    """Normalize a raw DynamoDB item from WinterWiseData.

    Args:
        item: Raw item dictionary as returned by ``DynamoDBRepository``.

    Returns:
        An immutable ``NormalizedReading`` preserving missing fields as
        ``None``, separating weather and air-quality provenance, excluding
        untrusted ingest-time snapshots from scoring fields, and collecting
        data-quality warnings without inventing replacement values.

    Raises:
        ValueError: If ``item`` is not a dictionary.
    """
    if not isinstance(item, dict):
        raise ValueError("DynamoDB item must be a dictionary.")

    warnings: list[str] = []

    ground_id = _normalize_string(item.get("groundId"))
    if ground_id is not None:
        ground_id = ground_id.upper()

    is_simulated_ground = (
        ground_id in config.SIMULATED_GROUND_IDS if ground_id is not None else False
    )

    location = LocationData(
        ground_id=ground_id,
        ground_name=_normalize_string(item.get("groundName")),
        latitude=_parse_number(item.get("latitude"), "latitude", warnings),
        longitude=_parse_number(item.get("longitude"), "longitude", warnings),
        is_simulated_ground=is_simulated_ground,
    )

    # Canonical source type mapped independently for each domain.
    canonical_source_type = _normalize_data_source_type(item.get("dataSourceType"))
    fetched_at = _normalize_timestamp(item.get("fetchedAt"), "fetchedAt", warnings)
    weather_valid_time = _normalize_timestamp(
        item.get("weatherValidTime"), "weatherValidTime", warnings
    )
    aq_valid_time = _normalize_timestamp(
        item.get("airQualityValidTime"), "airQualityValidTime", warnings
    )

    weather_provenance = ProvenanceData(
        source=_normalize_string(item.get("weatherSource")),
        data_source_type=canonical_source_type,
        fetched_at=fetched_at,
        valid_time=weather_valid_time,
        source_updated_at=None,
    )

    aq_provenance = ProvenanceData(
        source=_normalize_string(item.get("airQualitySource")),
        data_source_type=canonical_source_type,
        fetched_at=fetched_at,
        valid_time=aq_valid_time,
        source_updated_at=None,
    )

    weather = WeatherData(
        temp_c=_parse_number(item.get("tempC"), "tempC", warnings),
        humidity_pct=_parse_number(item.get("humidity"), "humidity", warnings),
        wind_speed_kmh=_parse_number(
            item.get("windSpeedKmh"), "windSpeedKmh", warnings
        ),
        weather_code=_parse_integer(item.get("weatherCode"), "weatherCode", warnings),
        precipitation_mm=_parse_number(
            item.get("precipitationMm"), "precipitationMm", warnings
        ),
        visibility_km=_convert_visibility_m_to_km(item.get("visibilityM"), warnings),
        provenance=weather_provenance,
        precipitation_interval_seconds=_parse_positive_integer(
            item.get("precipitationIntervalSeconds"),
            "precipitationIntervalSeconds",
            warnings,
        ),
    )

    # Current Open-Meteo ingestion provides gridded-model data with no physical station.
    station = StationData(
        available=False,
        id=None,
        name=None,
        distance_km=None,
    )

    air_quality = AirQualityData(
        pm25_ug_m3=_parse_number(item.get("pm25"), "pm25", warnings),
        pm10_ug_m3=_parse_number(item.get("pm10"), "pm10", warnings),
        aqi=_parse_number(item.get("aqi"), "aqi", warnings),
        aqi_scale=_normalize_aqi_scale(item.get("aqiScale")),
        pm_unit=_normalize_string(item.get("pmUnit")),
        is_cpcb_national_aqi=False,
        provenance=aq_provenance,
        station=station,
    )

    raw_metadata = RawMetadata(
        dynamodb_sort_key_timestamp=_normalize_timestamp(
            item.get("timestamp"), "timestamp", warnings
        ),
        source_timestamp_min=_normalize_timestamp(
            item.get("sourceTimestamp"), "sourceTimestamp", warnings
        ),
        ingest_distance_km_unverified=_parse_number(
            item.get("distanceKm"), "distanceKm", warnings
        ),
        ingest_age_minutes_ignored=_parse_number(
            item.get("ageMinutes"), "ageMinutes", warnings
        ),
        ingest_confidence_score_ignored=_parse_number(
            item.get("ingestConfidenceScore"), "ingestConfidenceScore", warnings
        ),
        ingest_confidence_label_ignored=_normalize_string(
            item.get("ingestConfidenceLabel")
        ),
    )

    return NormalizedReading(
        location=location,
        weather=weather,
        air_quality=air_quality,
        raw_metadata=raw_metadata,
        warnings=tuple(warnings),
    )
