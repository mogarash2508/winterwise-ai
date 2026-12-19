"""Deterministic Winter Risk Score Engine (Provisional 0-100 heuristic).

Evaluates outdoor activity risk strictly from normalized environmental data
and the selected activity profile.

Guarantees & safeguards:
- Higher score = greater risk; lower score = safer conditions.
- Risk-only output: never reads Clear Air Window Confidence Score.
- Uses exact ``decimal.Decimal`` arithmetic and ``ROUND_HALF_UP``.
- Never calls ``datetime.now()`` and never mutates ``NormalizedReading``.
- Never reads ingestion snapshots (``ageMinutes``, ``ingestConfidenceScore``,
  ``ingestConfidenceLabel``) or simulated ``distanceKm``.
- Consumes ``aqi`` only when ``aqi_scale == "us_aqi"`` (never labeled CPCB).
- Requires valid positive integral ``precipitation_interval_seconds`` to score
  precipitation in mm/hour equivalent; never assumes 900s or 3600s.
- Missing or invalid measurements are never silently treated as zero risk.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any

import config
from normalizers.reading_normalizer import NormalizedReading


@dataclass(frozen=True)
class RiskConfig:
    """Immutable parameter bundle for Winter Risk Score calculation."""

    high_min: int = config.RISK_HIGH_MIN
    moderate_min: int = config.RISK_MODERATE_MIN
    min_available_weight: int = config.MIN_RISK_AVAILABLE_WEIGHT
    activity_weights: dict[str, dict[str, int]] = None  # type: ignore[assignment]
    aqi_breakpoints: tuple[tuple[Decimal, Decimal], ...] = config.RISK_AQI_BREAKPOINTS
    temp_cold_breakpoints: tuple[tuple[Decimal, Decimal], ...] = (
        config.RISK_TEMP_COLD_BREAKPOINTS
    )
    temp_heat_breakpoints: tuple[tuple[Decimal, Decimal], ...] = (
        config.RISK_TEMP_HEAT_BREAKPOINTS
    )
    visibility_breakpoints: tuple[tuple[Decimal, Decimal], ...] = (
        config.RISK_VISIBILITY_BREAKPOINTS
    )
    wind_breakpoints: tuple[tuple[Decimal, Decimal], ...] = config.RISK_WIND_BREAKPOINTS
    precip_rate_breakpoints: tuple[tuple[Decimal, Decimal], ...] = (
        config.RISK_PRECIP_RATE_BREAKPOINTS
    )
    fog_code_floors: dict[int, int] = None  # type: ignore[assignment]
    severe_weather_codes: frozenset[int] = config.RISK_SEVERE_WEATHER_CODES
    caution_missing_precip_codes: frozenset[int] = (
        config.RISK_CAUTION_WHEN_PRECIP_INTERVAL_MISSING_CODES
    )
    recognized_aqi_scales: frozenset[str] = config.RECOGNIZED_AQI_SCALES
    extreme_aqi: Decimal = config.RISK_EXTREME_AQI
    extreme_cold_c: Decimal = config.RISK_EXTREME_COLD_C
    extreme_heat_c: Decimal = config.RISK_EXTREME_HEAT_C
    extreme_visibility_km: Decimal = config.RISK_EXTREME_VISIBILITY_KM
    extreme_wind_kmh: Decimal = config.RISK_EXTREME_WIND_KMH
    extreme_precip_rate_mm_h: Decimal = config.RISK_EXTREME_PRECIP_RATE_MM_H

    def __post_init__(self) -> None:
        if self.activity_weights is None:
            object.__setattr__(self, "activity_weights", config.RISK_ACTIVITY_WEIGHTS)
        if self.fog_code_floors is None:
            object.__setattr__(self, "fog_code_floors", config.RISK_FOG_CODE_FLOORS)

    def validate(self) -> None:
        """Validate weights, breakpoints, thresholds, and WMO code sets."""
        config.validate_risk_config(
            high_min=self.high_min,
            moderate_min=self.moderate_min,
            min_available_weight=self.min_available_weight,
            activity_weights=self.activity_weights,
            aqi_breakpoints=self.aqi_breakpoints,
            temp_cold_breakpoints=self.temp_cold_breakpoints,
            temp_heat_breakpoints=self.temp_heat_breakpoints,
            visibility_breakpoints=self.visibility_breakpoints,
            wind_breakpoints=self.wind_breakpoints,
            precip_rate_breakpoints=self.precip_rate_breakpoints,
            fog_code_floors=self.fog_code_floors,
            severe_weather_codes=self.severe_weather_codes,
            caution_missing_precip_codes=self.caution_missing_precip_codes,
            extreme_aqi=self.extreme_aqi,
            extreme_cold_c=self.extreme_cold_c,
            extreme_heat_c=self.extreme_heat_c,
            extreme_visibility_km=self.extreme_visibility_km,
            extreme_wind_kmh=self.extreme_wind_kmh,
            extreme_precip_rate_mm_h=self.extreme_precip_rate_mm_h,
        )


@dataclass(frozen=True)
class RiskComponent:
    """Breakdown of one environmental input contributing to Winter Risk."""

    name: str
    score: int | float | None
    weight: int
    available: bool
    value: int | float | None
    unit: str | None
    note: str | None = None


@dataclass(frozen=True)
class WinterRiskResult:
    """Immutable deterministic output of the Winter Risk Score engine."""

    score: int | None
    level: str
    risk_decision: str
    activity: str
    profile_used: str
    available_weight: int
    completeness_ratio: float
    is_partial_data: bool
    components: dict[str, RiskComponent]
    override_reasons: tuple[str, ...]
    warnings: tuple[str, ...]
    provisional: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "score": self.score,
            "level": self.level,
            "riskDecision": self.risk_decision,
            "activity": self.activity,
            "profileUsed": self.profile_used,
            "availableWeight": self.available_weight,
            "completenessRatio": self.completeness_ratio,
            "isPartialData": self.is_partial_data,
            "components": {
                name: {
                    "score": comp.score,
                    "weight": comp.weight,
                    "available": comp.available,
                    "value": comp.value,
                    "unit": comp.unit,
                    "note": comp.note,
                }
                for name, comp in self.components.items()
            },
            "overrideReasons": list(self.override_reasons),
            "warnings": list(self.warnings),
            "provisional": self.provisional,
        }


def _round_half_up_to_int(value: Decimal) -> int:
    """Round a finite Decimal to the nearest integer using ROUND_HALF_UP."""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _format_decimal_number(value: Decimal) -> int | float:
    """Return an int if whole, otherwise a float rounded to 2 decimal places."""
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if rounded == rounded.to_integral_value():
        return int(rounded)
    return float(rounded)


def _to_usable_decimal(value: Any, *, allow_negative: bool = False) -> Decimal | None:
    """Convert a finite non-boolean number to Decimal, or return None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            return None
        dec = Decimal(str(value))
    else:
        return None

    if not allow_negative and dec < Decimal("0"):
        return None
    return dec


def _to_valid_positive_int(value: Any) -> int | None:
    """Accept only valid positive exact integral seconds (no bool/fractional)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, Decimal):
        if value.is_finite() and value == value.to_integral_value() and value > 0:
            return int(value)
        return None
    return None


def _to_valid_wmo_code(value: Any) -> int | None:
    """Accept only exact integer WMO codes in 0..99."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int) and 0 <= value <= 99:
        return value
    return None


def _interpolate_increasing(
    value: Decimal,
    breakpoints: tuple[tuple[Decimal, Decimal], ...],
) -> Decimal:
    """Piecewise-linear interpolation for strictly increasing input breakpoints."""
    if value <= breakpoints[0][0]:
        return breakpoints[0][1]
    for (x0, y0), (x1, y1) in zip(breakpoints, breakpoints[1:]):
        if value <= x1:
            return y0 + ((value - x0) * (y1 - y0) / (x1 - x0))
    return breakpoints[-1][1]


def _interpolate_decreasing(
    value: Decimal,
    breakpoints: tuple[tuple[Decimal, Decimal], ...],
) -> Decimal:
    """Piecewise-linear interpolation for strictly decreasing input breakpoints."""
    if value >= breakpoints[0][0]:
        return breakpoints[0][1]
    for (x0, y0), (x1, y1) in zip(breakpoints, breakpoints[1:]):
        if value >= x1:
            return y0 + ((x0 - value) * (y1 - y0) / (x0 - x1))
    return breakpoints[-1][1]


def _normalize_string_set(values: frozenset[str] | set[str]) -> frozenset[str]:
    return frozenset(entry.strip().lower() for entry in values)


def calculate_aqi_risk(aqi: Decimal, cfg: RiskConfig) -> Decimal:
    """Map US AQI to a provisional 0-100 risk sub-score."""
    return max(
        Decimal("0"),
        min(Decimal("100"), _interpolate_increasing(aqi, cfg.aqi_breakpoints)),
    )


def calculate_temperature_risk(temp_c: Decimal, cfg: RiskConfig) -> Decimal:
    """Map temperature (°C) to a U-shaped provisional 0-100 risk sub-score."""
    cold_start = cfg.temp_cold_breakpoints[0][0]
    heat_start = cfg.temp_heat_breakpoints[0][0]
    if temp_c < cold_start:
        score = _interpolate_decreasing(temp_c, cfg.temp_cold_breakpoints)
    elif temp_c > heat_start:
        score = _interpolate_increasing(temp_c, cfg.temp_heat_breakpoints)
    else:
        score = Decimal("0")
    return max(Decimal("0"), min(Decimal("100"), score))


def calculate_visibility_risk(
    visibility_km: Decimal,
    weather_code: int | None,
    cfg: RiskConfig,
) -> tuple[Decimal, str | None]:
    """Map visibility (km) to 0-100 risk, applying optional WMO fog floor."""
    score = _interpolate_decreasing(visibility_km, cfg.visibility_breakpoints)
    note: str | None = None
    if weather_code is not None and weather_code in cfg.fog_code_floors:
        floor_val = Decimal(cfg.fog_code_floors[weather_code])
        if floor_val > score:
            score = floor_val
            note = f"WMO fog code {weather_code} applied minimum visibility risk floor of {floor_val}."
    return max(Decimal("0"), min(Decimal("100"), score)), note


def calculate_wind_risk(wind_speed_kmh: Decimal, cfg: RiskConfig) -> Decimal:
    """Map wind speed (km/h) to a provisional 0-100 risk sub-score."""
    return max(
        Decimal("0"),
        min(Decimal("100"), _interpolate_increasing(wind_speed_kmh, cfg.wind_breakpoints)),
    )


def calculate_precipitation_rate_mm_h(
    precipitation_mm: Decimal,
    interval_seconds: int,
) -> Decimal:
    """Convert precipitation amount over interval_seconds to mm/hour equivalent."""
    return precipitation_mm * Decimal("3600") / Decimal(interval_seconds)


def calculate_precipitation_risk(
    precipitation_rate_mm_h: Decimal,
    cfg: RiskConfig,
) -> Decimal:
    """Map hourly equivalent precipitation rate (mm/h) to 0-100 risk."""
    return max(
        Decimal("0"),
        min(
            Decimal("100"),
            _interpolate_increasing(
                precipitation_rate_mm_h, cfg.precip_rate_breakpoints
            ),
        ),
    )


def classify_risk_level(score: int | None, cfg: RiskConfig | None = None) -> str:
    """Map an integer risk score (or None) to canonical risk level."""
    if score is None:
        return "UNKNOWN"
    active_cfg = cfg or RiskConfig()
    if score >= active_cfg.high_min:
        return "HIGH"
    if score >= active_cfg.moderate_min:
        return "MODERATE"
    return "LOW"


def _resolve_activity_profile(
    activity: str,
    cfg: RiskConfig,
    warnings: list[str],
) -> tuple[str, str, dict[str, int]]:
    if not isinstance(activity, str) or not activity.strip():
        raise ValueError("activity must be a non-empty string.")
    normalized_activity = activity.strip().lower()
    normalized_profiles = {
        key.strip().lower(): value for key, value in cfg.activity_weights.items()
    }
    if normalized_activity in normalized_profiles:
        return normalized_activity, normalized_activity, normalized_profiles[normalized_activity]
    warnings.append(
        f"Unrecognized activity '{normalized_activity}'; using default weight profile."
    )
    return normalized_activity, "default", normalized_profiles["default"]


def calculate_winter_risk(
    reading: NormalizedReading,
    activity: str,
    cfg: RiskConfig | None = None,
) -> WinterRiskResult:
    """Compute the deterministic Winter Risk Score and risk-only decision.

    Does NOT accept or inspect Clear Air Window Confidence Score or any
    ingestion-time snapshot metadata.
    """
    active_cfg = cfg or RiskConfig()
    active_cfg.validate()

    warnings: list[str] = []
    override_reasons: list[str] = []
    delay_override = False
    caution_floor = False

    norm_activity, profile_used, weights = _resolve_activity_profile(
        activity, active_cfg, warnings
    )

    weather = reading.weather
    aq = reading.air_quality
    weather_code = _to_valid_wmo_code(weather.weather_code)

    if weather.weather_code is not None and weather_code is None:
        warnings.append("weather_code is invalid and was ignored for weather overrides.")

    # Severe WMO weather overrides (force DELAY even with low score or missing data)
    if weather_code is not None and weather_code in active_cfg.severe_weather_codes:
        delay_override = True
        override_reasons.append(f"severe_weather_code_{weather_code}")
        warnings.append(
            f"Severe WMO weather code {weather_code} forces DELAY decision."
        )

    sub_scores: dict[str, Decimal | None] = {}
    components: dict[str, RiskComponent] = {}

    # 1. AQI component (strictly us_aqi — never labeled CPCB)
    recognized_scales = _normalize_string_set(active_cfg.recognized_aqi_scales)
    scale_norm = aq.aqi_scale.strip().lower() if isinstance(aq.aqi_scale, str) else None
    aqi_dec = _to_usable_decimal(aq.aqi, allow_negative=False)

    if aq.aqi is None:
        warnings.append("AQI is missing and excluded from Winter Risk calculation.")
        sub_scores["aqi"] = None
        components["aqi"] = RiskComponent(
            name="aqi",
            score=None,
            weight=weights["aqi"],
            available=False,
            value=None,
            unit=scale_norm,
            note="missing",
        )
    elif aqi_dec is None:
        warnings.append("AQI value is invalid or negative and excluded from calculation.")
        sub_scores["aqi"] = None
        components["aqi"] = RiskComponent(
            name="aqi",
            score=None,
            weight=weights["aqi"],
            available=False,
            value=None,
            unit=scale_norm,
            note="invalid_value",
        )
    elif scale_norm not in recognized_scales:
        warnings.append(
            "AQI scale is missing or unrecognized; expected us_aqi (excluded from calculation)."
        )
        sub_scores["aqi"] = None
        components["aqi"] = RiskComponent(
            name="aqi",
            score=None,
            weight=weights["aqi"],
            available=False,
            value=None,
            unit=scale_norm,
            note="invalid_scale",
        )
    else:
        aqi_score = calculate_aqi_risk(aqi_dec, active_cfg)
        sub_scores["aqi"] = aqi_score
        if aqi_dec > active_cfg.extreme_aqi:
            delay_override = True
            override_reasons.append("extreme_aqi")
            warnings.append(
                f"US AQI exceeds extreme threshold ({active_cfg.extreme_aqi}); forces DELAY."
            )
        components["aqi"] = RiskComponent(
            name="aqi",
            score=_format_decimal_number(aqi_score),
            weight=weights["aqi"],
            available=True,
            value=_format_decimal_number(aqi_dec),
            unit="us_aqi",
            note="US AQI (not CPCB National AQI)",
        )

    # 2. Temperature component (°C)
    temp_dec = _to_usable_decimal(weather.temp_c, allow_negative=True)
    if weather.temp_c is None:
        warnings.append("Temperature is missing and excluded from Winter Risk calculation.")
        sub_scores["temp"] = None
        components["temp"] = RiskComponent(
            name="temp",
            score=None,
            weight=weights["temp"],
            available=False,
            value=None,
            unit="C",
            note="missing",
        )
    elif temp_dec is None:
        warnings.append("Temperature value is invalid and excluded from calculation.")
        sub_scores["temp"] = None
        components["temp"] = RiskComponent(
            name="temp",
            score=None,
            weight=weights["temp"],
            available=False,
            value=None,
            unit="C",
            note="invalid_value",
        )
    else:
        temp_score = calculate_temperature_risk(temp_dec, active_cfg)
        sub_scores["temp"] = temp_score
        if temp_dec < active_cfg.extreme_cold_c or temp_dec > active_cfg.extreme_heat_c:
            delay_override = True
            override_reasons.append("extreme_temperature")
            warnings.append(
                "Temperature exceeds extreme safety threshold; forces DELAY."
            )
        components["temp"] = RiskComponent(
            name="temp",
            score=_format_decimal_number(temp_score),
            weight=weights["temp"],
            available=True,
            value=_format_decimal_number(temp_dec),
            unit="C",
        )

    # 3. Visibility & fog component (km; fog codes never fabricate visibility)
    vis_dec = _to_usable_decimal(weather.visibility_km, allow_negative=False)
    if weather.visibility_km is None:
        fog_note = "missing"
        warnings.append("Visibility is missing and excluded from Winter Risk calculation.")
        if weather_code is not None and weather_code in active_cfg.fog_code_floors:
            fog_note = f"missing_with_fog_code_{weather_code}"
            warnings.append(
                f"WMO fog code {weather_code} reported, but visibility is missing; "
                "visibility was not fabricated or weighted."
            )
        sub_scores["visibility"] = None
        components["visibility"] = RiskComponent(
            name="visibility",
            score=None,
            weight=weights["visibility"],
            available=False,
            value=None,
            unit="km",
            note=fog_note,
        )
    elif vis_dec is None:
        warnings.append("Visibility value is invalid or negative and excluded from calculation.")
        sub_scores["visibility"] = None
        components["visibility"] = RiskComponent(
            name="visibility",
            score=None,
            weight=weights["visibility"],
            available=False,
            value=None,
            unit="km",
            note="invalid_value",
        )
    else:
        vis_score, fog_note = calculate_visibility_risk(vis_dec, weather_code, active_cfg)
        sub_scores["visibility"] = vis_score
        if fog_note:
            warnings.append(fog_note)
        if vis_dec < active_cfg.extreme_visibility_km:
            delay_override = True
            override_reasons.append("extreme_low_visibility")
            warnings.append(
                f"Visibility is below extreme threshold ({active_cfg.extreme_visibility_km} km); forces DELAY."
            )
        components["visibility"] = RiskComponent(
            name="visibility",
            score=_format_decimal_number(vis_score),
            weight=weights["visibility"],
            available=True,
            value=_format_decimal_number(vis_dec),
            unit="km",
            note=fog_note,
        )

    # 4. Wind speed component (km/h)
    wind_dec = _to_usable_decimal(weather.wind_speed_kmh, allow_negative=False)
    if weather.wind_speed_kmh is None:
        warnings.append("Wind speed is missing and excluded from Winter Risk calculation.")
        sub_scores["wind"] = None
        components["wind"] = RiskComponent(
            name="wind",
            score=None,
            weight=weights["wind"],
            available=False,
            value=None,
            unit="km/h",
            note="missing",
        )
    elif wind_dec is None:
        warnings.append("Wind speed value is invalid or negative and excluded from calculation.")
        sub_scores["wind"] = None
        components["wind"] = RiskComponent(
            name="wind",
            score=None,
            weight=weights["wind"],
            available=False,
            value=None,
            unit="km/h",
            note="invalid_value",
        )
    else:
        wind_score = calculate_wind_risk(wind_dec, active_cfg)
        sub_scores["wind"] = wind_score
        if wind_dec > active_cfg.extreme_wind_kmh:
            delay_override = True
            override_reasons.append("extreme_wind")
            warnings.append(
                f"Wind speed exceeds extreme threshold ({active_cfg.extreme_wind_kmh} km/h); forces DELAY."
            )
        components["wind"] = RiskComponent(
            name="wind",
            score=_format_decimal_number(wind_score),
            weight=weights["wind"],
            available=True,
            value=_format_decimal_number(wind_dec),
            unit="km/h",
        )

    # 5. Precipitation component (requires valid positive integral interval seconds)
    precip_dec = _to_usable_decimal(weather.precipitation_mm, allow_negative=False)
    interval_sec = _to_valid_positive_int(weather.precipitation_interval_seconds)
    precip_interval_unavailable = interval_sec is None

    if weather.precipitation_mm is None:
        warnings.append("Precipitation is missing and excluded from Winter Risk calculation.")
        sub_scores["precipitation"] = None
        components["precipitation"] = RiskComponent(
            name="precipitation",
            score=None,
            weight=weights["precipitation"],
            available=False,
            value=None,
            unit="mm/h",
            note="missing",
        )
    elif precip_dec is None:
        warnings.append(
            "Precipitation value is invalid or negative and excluded from calculation."
        )
        sub_scores["precipitation"] = None
        components["precipitation"] = RiskComponent(
            name="precipitation",
            score=None,
            weight=weights["precipitation"],
            available=False,
            value=None,
            unit="mm/h",
            note="invalid_value",
        )
    elif interval_sec is None:
        warnings.append(
            "Precipitation interval metadata is missing or invalid; "
            "precipitation cannot be converted to mm/h and is excluded from calculation."
        )
        sub_scores["precipitation"] = None
        components["precipitation"] = RiskComponent(
            name="precipitation",
            score=None,
            weight=weights["precipitation"],
            available=False,
            value=None,
            unit="mm/h",
            note="missing_or_invalid_interval",
        )
    else:
        precip_rate = calculate_precipitation_rate_mm_h(precip_dec, interval_sec)
        precip_score = calculate_precipitation_risk(precip_rate, active_cfg)
        sub_scores["precipitation"] = precip_score
        if precip_rate > active_cfg.extreme_precip_rate_mm_h:
            delay_override = True
            override_reasons.append("extreme_precipitation_rate")
            warnings.append(
                f"Precipitation rate exceeds extreme threshold "
                f"({active_cfg.extreme_precip_rate_mm_h} mm/h); forces DELAY."
            )
        components["precipitation"] = RiskComponent(
            name="precipitation",
            score=_format_decimal_number(precip_score),
            weight=weights["precipitation"],
            available=True,
            value=_format_decimal_number(precip_rate),
            unit="mm/h",
            note=f"Converted from {precip_dec} mm over {interval_sec} s",
        )

    # Heavy rain (65) / heavy snowfall (75) CAUTION floor when interval is unavailable
    if (
        weather_code is not None
        and weather_code in active_cfg.caution_missing_precip_codes
        and precip_interval_unavailable
    ):
        caution_floor = True
        override_reasons.append(f"caution_weather_code_{weather_code}_missing_interval")
        warnings.append(
            f"WMO code {weather_code} with unavailable precipitation interval "
            "applies at least a CAUTION decision floor."
        )

    # Compute available weight and aggregate deterministically
    available_weight = sum(
        weights[name] for name, sc in sub_scores.items() if sc is not None
    )
    completeness_ratio = float(
        (Decimal(available_weight) / Decimal("100")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    )
    is_partial_data = available_weight < 100
    core_missing = sub_scores["aqi"] is None and sub_scores["temp"] is None

    if available_weight < active_cfg.min_available_weight or core_missing:
        final_score: int | None = None
        level = "UNKNOWN"
        if available_weight < active_cfg.min_available_weight:
            warnings.append(
                f"Available risk weight ({available_weight}) is below minimum "
                f"required ({active_cfg.min_available_weight})."
            )
        if core_missing:
            warnings.append("Both core inputs (AQI and temperature) are unavailable.")
    else:
        weighted_sum = sum(
            (sc * Decimal(weights[name]) for name, sc in sub_scores.items() if sc is not None),
            Decimal("0"),
        )
        raw_score = weighted_sum / Decimal(available_weight)
        final_score = max(0, min(100, _round_half_up_to_int(raw_score)))
        level = classify_risk_level(final_score, active_cfg)

    # Risk-only decision precedence (Confidence Score handled later in Module 2.9)
    if delay_override:
        risk_decision = "DELAY"
    elif final_score is None:
        risk_decision = "CAUTION" if caution_floor else "INSUFFICIENT_DATA"
    elif level == "HIGH":
        risk_decision = "DELAY"
    elif level == "MODERATE":
        risk_decision = "CAUTION"
    elif caution_floor:
        risk_decision = "CAUTION"
    elif is_partial_data:
        risk_decision = "CAUTION"
        warnings.append(
            "Partial environmental data prevents an unqualified GO; downgraded to CAUTION."
        )
    else:
        risk_decision = "GO"

    return WinterRiskResult(
        score=final_score,
        level=level,
        risk_decision=risk_decision,
        activity=norm_activity,
        profile_used=profile_used,
        available_weight=available_weight,
        completeness_ratio=completeness_ratio,
        is_partial_data=is_partial_data,
        components=components,
        override_reasons=tuple(override_reasons),
        warnings=tuple(warnings),
        provisional=True,
    )
