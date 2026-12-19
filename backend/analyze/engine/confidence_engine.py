"""Clear Air Window Confidence Score Engine (Provisional 60 + 30 + 10 model).

Evaluates **air-quality data reliability only** — it does NOT measure weather
safety, outdoor activity risk, AQI severity, or Winter Risk.

This module is pure and deterministic:
- Never calls ``datetime.now()`` (caller supplies timezone-aware ``analyzed_at``).
- Never uses ingestion snapshots (``ageMinutes``, ``ingestConfidenceScore``,
  ``ingestConfidenceLabel``) or simulated ``distanceKm``.
- Never applies physical station-distance penalties to model-based data.
- Never mutates the input ``NormalizedReading``.
- Rounding rule: total score is rounded using ``ROUND_HALF_UP`` to the nearest
  integer and clamped to ``[0, 100]``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any

import config
from normalizers.reading_normalizer import NormalizedReading


CONFIDENCE_SCOPE = "air_quality"


@dataclass(frozen=True)
class ConfidenceConfig:
    """Immutable parameter bundle for Confidence Score calculation."""

    freshness_max_points: int = config.CONFIDENCE_FRESHNESS_MAX_POINTS
    freshness_moderate_end_points: int = config.CONFIDENCE_FRESHNESS_MODERATE_END_POINTS
    completeness_max_points: int = config.CONFIDENCE_COMPLETENESS_MAX_POINTS
    provenance_max_points: int = config.CONFIDENCE_PROVENANCE_MAX_POINTS
    fresh_age_minutes: int = config.CONFIDENCE_FRESH_AGE_MINUTES
    moderate_age_max_minutes: int = config.CONFIDENCE_MODERATE_AGE_MAX_MINUTES
    stale_age_max_minutes: int = config.CONFIDENCE_STALE_AGE_MAX_MINUTES
    points_per_field: int = config.CONFIDENCE_POINTS_PER_AIR_QUALITY_FIELD
    high_min: int = config.CONFIDENCE_HIGH_MIN
    moderate_min: int = config.CONFIDENCE_MODERATE_MIN
    low_min: int = config.CONFIDENCE_LOW_MIN
    recognized_sources: frozenset[str] = config.RECOGNIZED_AIR_QUALITY_SOURCES
    recognized_source_types: frozenset[str] = config.RECOGNIZED_AIR_QUALITY_SOURCE_TYPES
    recognized_pm_units: frozenset[str] = config.RECOGNIZED_PM_UNITS
    recognized_aqi_scales: frozenset[str] = config.RECOGNIZED_AQI_SCALES

    def validate(self) -> None:
        """Validate internal consistency of weights, thresholds, and lookup sets."""
        config.validate_confidence_config(
            freshness_max=self.freshness_max_points,
            freshness_moderate_end=self.freshness_moderate_end_points,
            completeness_max=self.completeness_max_points,
            provenance_max=self.provenance_max_points,
            fresh_age_minutes=self.fresh_age_minutes,
            moderate_age_max_minutes=self.moderate_age_max_minutes,
            stale_age_max_minutes=self.stale_age_max_minutes,
            points_per_field=self.points_per_field,
            high_min=self.high_min,
            moderate_min=self.moderate_min,
            low_min=self.low_min,
            recognized_sources=self.recognized_sources,
            recognized_source_types=self.recognized_source_types,
            recognized_pm_units=self.recognized_pm_units,
            recognized_aqi_scales=self.recognized_aqi_scales,
        )


@dataclass(frozen=True)
class FreshnessComponent:
    """Freshness sub-score breakdown based strictly on airQualityValidTime."""

    score: float | int | None
    maximum: int
    age_minutes: float | int | None


@dataclass(frozen=True)
class CompletenessComponent:
    """Completeness sub-score breakdown across PM2.5, PM10, and AQI."""

    score: int | None
    maximum: int
    available_fields: tuple[str, ...]


@dataclass(frozen=True)
class ProvenanceComponent:
    """Provenance sub-score breakdown for recognized air-quality sources."""

    score: int | None
    maximum: int
    data_source_type: str


@dataclass(frozen=True)
class ConfidenceComponents:
    """All three components contributing to the Confidence Score."""

    freshness: FreshnessComponent
    completeness: CompletenessComponent
    provenance: ProvenanceComponent


@dataclass(frozen=True)
class ConfidenceResult:
    """Immutable deterministic output of the Confidence Score engine."""

    scope: str
    score: int | None
    tier: str
    components: ConfidenceComponents
    warnings: tuple[str, ...]
    provisional: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "scope": self.scope,
            "score": self.score,
            "tier": self.tier,
            "components": {
                "freshness": {
                    "score": self.components.freshness.score,
                    "maximum": self.components.freshness.maximum,
                    "age_minutes": self.components.freshness.age_minutes,
                },
                "completeness": {
                    "score": self.components.completeness.score,
                    "maximum": self.components.completeness.maximum,
                    "available_fields": list(
                        self.components.completeness.available_fields
                    ),
                },
                "provenance": {
                    "score": self.components.provenance.score,
                    "maximum": self.components.provenance.maximum,
                    "data_source_type": self.components.provenance.data_source_type,
                },
            },
            "warnings": list(self.warnings),
            "provisional": self.provisional,
        }


def _normalize_string_set(values: frozenset[str] | set[str]) -> frozenset[str]:
    """Normalize a configured set of strings to lowercase stripped values."""
    return frozenset(entry.strip().lower() for entry in values)


def _round_half_up_to_int(value: Decimal) -> int:
    """Round a finite Decimal to the nearest integer using ROUND_HALF_UP."""
    rounded = value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(rounded)


def _format_decimal_number(value: Decimal) -> int | float:
    """Return an int if whole, otherwise a float rounded to 2 decimal places."""
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral_value():
        return int(rounded)
    return float(rounded)


def _validate_age_minutes_to_decimal(age_minutes: Any) -> Decimal:
    """Validate age_minutes and convert it to a finite non-negative Decimal."""
    if isinstance(age_minutes, bool) or not isinstance(age_minutes, (int, float, Decimal)):
        raise ValueError(
            "age_minutes must be a finite, non-negative number (booleans are not allowed)."
        )
    if isinstance(age_minutes, Decimal):
        if not age_minutes.is_finite():
            raise ValueError("age_minutes must be finite (NaN/Infinity are not allowed).")
        dec_age = age_minutes
    elif isinstance(age_minutes, int):
        dec_age = Decimal(age_minutes)
    else:
        if not math.isfinite(age_minutes):
            raise ValueError("age_minutes must be finite (NaN/Infinity are not allowed).")
        dec_age = Decimal(str(age_minutes))

    if dec_age < 0:
        raise ValueError("age_minutes must be non-negative.")
    return dec_age


def _is_usable_metric(value: Any) -> bool:
    """Return True only when value is a finite, non-negative, non-boolean number."""
    if value is None or isinstance(value, bool):
        return False
    if not isinstance(value, (int, float, Decimal)):
        return False
    if isinstance(value, Decimal):
        return value.is_finite() and value >= 0
    return math.isfinite(value) and value >= 0


def _parse_valid_time_utc(raw_timestamp: str | None) -> tuple[datetime | None, str | None]:
    """Parse normalized ISO-8601 air-quality valid_time into a UTC datetime."""
    if raw_timestamp is None:
        return None, "missing"
    if not isinstance(raw_timestamp, str) or not raw_timestamp.strip():
        return None, "missing"

    candidate = raw_timestamp.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None, "invalid"

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, "invalid"
    return parsed.astimezone(timezone.utc), None


def _require_aware_analyzed_at(analyzed_at: datetime) -> datetime:
    """Validate that analyzed_at is a timezone-aware datetime and convert to UTC."""
    if not isinstance(analyzed_at, datetime):
        raise ValueError("analyzed_at must be a datetime instance.")
    if analyzed_at.tzinfo is None or analyzed_at.utcoffset() is None:
        raise ValueError("analyzed_at must be timezone-aware.")
    return analyzed_at.astimezone(timezone.utc)


def _calculate_freshness_decimal(
    age_minutes: Decimal,
    cfg: ConfidenceConfig,
) -> Decimal:
    """Calculate continuous piecewise freshness score using exact Decimal math."""
    fresh_max = Decimal(cfg.freshness_max_points)
    moderate_end = Decimal(cfg.freshness_moderate_end_points)
    fresh_age = Decimal(cfg.fresh_age_minutes)
    moderate_age = Decimal(cfg.moderate_age_max_minutes)
    stale_age = Decimal(cfg.stale_age_max_minutes)

    if age_minutes <= fresh_age:
        raw_score = fresh_max
    elif age_minutes <= moderate_age:
        span = moderate_age - fresh_age
        drop = fresh_max - moderate_end
        raw_score = fresh_max - ((age_minutes - fresh_age) * drop / span)
    elif age_minutes <= stale_age:
        span = stale_age - moderate_age
        drop = moderate_end
        raw_score = moderate_end - ((age_minutes - moderate_age) * drop / span)
    else:
        raw_score = Decimal("0")

    return max(Decimal("0"), min(fresh_max, raw_score))


def calculate_freshness_score(
    age_minutes: int | float | Decimal,
    cfg: ConfidenceConfig | None = None,
) -> float:
    """Calculate continuous piecewise freshness score for a non-negative age."""
    active_cfg = cfg or ConfidenceConfig()
    active_cfg.validate()

    dec_age = _validate_age_minutes_to_decimal(age_minutes)
    return float(_calculate_freshness_decimal(dec_age, active_cfg))


def calculate_completeness_component(
    reading: NormalizedReading,
    warnings: list[str],
    cfg: ConfidenceConfig | None = None,
) -> CompletenessComponent:
    """Score availability and metadata validity of PM2.5, PM10, and AQI."""
    active_cfg = cfg or ConfidenceConfig()
    aq = reading.air_quality

    recognized_pm_units = _normalize_string_set(active_cfg.recognized_pm_units)
    pm_unit_norm = aq.pm_unit.strip().lower() if isinstance(aq.pm_unit, str) else None
    pm_unit_valid = pm_unit_norm in recognized_pm_units

    recognized_aqi_scales = _normalize_string_set(active_cfg.recognized_aqi_scales)
    aqi_scale_norm = (
        aq.aqi_scale.strip().lower() if isinstance(aq.aqi_scale, str) else None
    )
    aqi_scale_valid = aqi_scale_norm in recognized_aqi_scales

    available_fields: list[str] = []

    if aq.pm25_ug_m3 is not None:
        if not _is_usable_metric(aq.pm25_ug_m3):
            warnings.append("PM2.5 value is invalid or negative and earned 0 points.")
        elif not pm_unit_valid:
            warnings.append(
                "PM2.5 unit is missing or unrecognized; expected ug/m3 (0 points)."
            )
        else:
            available_fields.append("pm25")

    if aq.pm10_ug_m3 is not None:
        if not _is_usable_metric(aq.pm10_ug_m3):
            warnings.append("PM10 value is invalid or negative and earned 0 points.")
        elif not pm_unit_valid:
            warnings.append(
                "PM10 unit is missing or unrecognized; expected ug/m3 (0 points)."
            )
        else:
            available_fields.append("pm10")

    if aq.aqi is not None:
        if not _is_usable_metric(aq.aqi):
            warnings.append("AQI value is invalid or negative and earned 0 points.")
        elif not aqi_scale_valid:
            warnings.append(
                "AQI scale is missing or unrecognized; expected us_aqi (0 points)."
            )
        else:
            available_fields.append("aqi")

    raw_score = len(available_fields) * active_cfg.points_per_field
    clamped_score = max(0, min(active_cfg.completeness_max_points, raw_score))

    return CompletenessComponent(
        score=clamped_score,
        maximum=active_cfg.completeness_max_points,
        available_fields=tuple(available_fields),
    )


def calculate_provenance_component(
    reading: NormalizedReading,
    warnings: list[str],
    cfg: ConfidenceConfig | None = None,
) -> ProvenanceComponent:
    """Award provenance points only for recognized air-quality source and type."""
    active_cfg = cfg or ConfidenceConfig()
    provenance = reading.air_quality.provenance

    source_norm = (
        provenance.source.strip().lower() if isinstance(provenance.source, str) else None
    )
    type_norm = (
        provenance.data_source_type.strip().lower()
        if isinstance(provenance.data_source_type, str)
        else "unknown"
    )

    recognized_sources = _normalize_string_set(active_cfg.recognized_sources)
    recognized_source_types = _normalize_string_set(active_cfg.recognized_source_types)

    source_recognized = source_norm in recognized_sources
    type_recognized = type_norm in recognized_source_types

    if source_recognized and type_recognized:
        score = active_cfg.provenance_max_points
    else:
        score = 0
        warnings.append(
            "Air-quality source or data_source_type is unrecognized; provenance earned 0 points."
        )

    return ProvenanceComponent(
        score=score,
        maximum=active_cfg.provenance_max_points,
        data_source_type=provenance.data_source_type,
    )


def classify_confidence_tier(
    score: int | None,
    cfg: ConfidenceConfig | None = None,
) -> str:
    """Map an integer confidence score (or None) to a provisional tier label."""
    if score is None:
        return "UNAVAILABLE"

    active_cfg = cfg or ConfidenceConfig()
    if score >= active_cfg.high_min:
        return "HIGH"
    if score >= active_cfg.moderate_min:
        return "MODERATE"
    if score >= active_cfg.low_min:
        return "LOW"
    return "VERY_LOW"


def calculate_confidence(
    reading: NormalizedReading,
    analyzed_at: datetime,
    cfg: ConfidenceConfig | None = None,
) -> ConfidenceResult:
    """Compute the deterministic Clear Air Window Confidence Score (0-100).

    Args:
        reading: Normalized environmental reading from ``reading_normalizer``.
        analyzed_at: Timezone-aware UTC (or offset-aware) analysis timestamp.
        cfg: Optional ``ConfidenceConfig`` override (defaults to ``config.py``).

    Returns:
        Immutable ``ConfidenceResult`` with ``score=None`` and
        ``tier="UNAVAILABLE"`` when confidence cannot be reliably calculated,
        distinct from a genuine calculated score of ``0`` (``"VERY_LOW"``).
    """
    active_cfg = cfg or ConfidenceConfig()
    active_cfg.validate()

    analyzed_at_utc = _require_aware_analyzed_at(analyzed_at)
    warnings: list[str] = []

    aq_provenance = reading.air_quality.provenance
    valid_dt, ts_issue = _parse_valid_time_utc(aq_provenance.valid_time)
    completeness = calculate_completeness_component(reading, warnings, active_cfg)
    provenance = calculate_provenance_component(reading, warnings, active_cfg)

    unavailable_reasons: list[str] = []
    age_minutes_dec: Decimal | None = None
    is_future_timestamp = False

    if ts_issue == "missing":
        unavailable_reasons.append(
            "Air-quality valid timestamp is missing; confidence score is unavailable."
        )
    elif ts_issue == "invalid":
        unavailable_reasons.append(
            "Air-quality valid timestamp is invalid; confidence score is unavailable."
        )
    else:
        assert valid_dt is not None
        delta_seconds = Decimal(str((analyzed_at_utc - valid_dt).total_seconds()))
        age_minutes_dec = delta_seconds / Decimal("60")
        if age_minutes_dec < 0:
            is_future_timestamp = True
            unavailable_reasons.append(
                "Air-quality valid timestamp is in the future relative to analyzed_at; confidence score is unavailable."
            )

    if not completeness.available_fields:
        unavailable_reasons.append(
            "No usable PM2.5, PM10, or AQI measurement is available; confidence score is unavailable."
        )

    if unavailable_reasons:
        warnings.extend(unavailable_reasons)
        display_age = (
            _format_decimal_number(age_minutes_dec)
            if (age_minutes_dec is not None and not is_future_timestamp)
            else None
        )
        return ConfidenceResult(
            scope=CONFIDENCE_SCOPE,
            score=None,
            tier="UNAVAILABLE",
            components=ConfidenceComponents(
                freshness=FreshnessComponent(
                    score=None,
                    maximum=active_cfg.freshness_max_points,
                    age_minutes=display_age,
                ),
                completeness=completeness,
                provenance=provenance,
            ),
            warnings=tuple(warnings),
            provisional=True,
        )

    assert age_minutes_dec is not None
    freshness_dec = _calculate_freshness_decimal(age_minutes_dec, active_cfg)
    if age_minutes_dec > Decimal(active_cfg.stale_age_max_minutes):
        warnings.append(
            "Air-quality data exceeds the stale age threshold; freshness score is 0."
        )

    raw_total = (
        freshness_dec
        + Decimal(completeness.score or 0)
        + Decimal(provenance.score or 0)
    )
    total_score = max(0, min(100, _round_half_up_to_int(raw_total)))
    tier = classify_confidence_tier(total_score, active_cfg)

    return ConfidenceResult(
        scope=CONFIDENCE_SCOPE,
        score=total_score,
        tier=tier,
        components=ConfidenceComponents(
            freshness=FreshnessComponent(
                score=_format_decimal_number(freshness_dec),
                maximum=active_cfg.freshness_max_points,
                age_minutes=_format_decimal_number(age_minutes_dec),
            ),
            completeness=completeness,
            provenance=provenance,
        ),
        warnings=tuple(warnings),
        provisional=True,
    )
