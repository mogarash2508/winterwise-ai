"""Centralized configuration for the AnalyzeActivity Lambda module.

All tunable limits, table defaults, and supported ground identifiers live here
instead of being scattered across handler or validation modules. No secrets or
API keys are hardcoded in this file.
"""

from __future__ import annotations

from decimal import Decimal
import os


def _get_positive_int_env(name: str, default: int) -> int:
    """Read a positive integer environment variable, falling back to default."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return value if value > 0 else default


def _get_non_negative_int_env(name: str, default: int) -> int:
    """Read a non-negative integer environment variable, falling back to default."""
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return value if value >= 0 else default


def _get_positive_float_env(name: str, default: float) -> float:
    """Read a positive finite float environment variable, falling back to default."""
    import math

    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        return default
    return value if math.isfinite(value) and value > 0 else default


# AWS / DynamoDB defaults confirmed from backend/ingest/lambda_function.py
DYNAMODB_TABLE_NAME: str = os.environ.get("DYNAMODB_TABLE_NAME", "WinterWiseData")
AWS_REGION: str = os.environ.get("AWS_REGION", "ap-south-1")
DYNAMODB_PARTITION_KEY: str = "groundId"
DYNAMODB_SORT_KEY: str = "timestamp"  # Equals fetchedAt (ingestion time)

# Supported ground identifiers written by IngestWinterData
SUPPORTED_GROUND_IDS: frozenset[str] = frozenset(
    {
        "GROUND_EAST",
        "GROUND_WEST",
        "GROUND_CITY",
        "GROUND_STALE",
    }
)

# Testing / demo grounds that must never be treated as real live locations
SIMULATED_GROUND_IDS: frozenset[str] = frozenset({"GROUND_STALE"})

# Request validation limits (provisional; override via environment variables)
MAX_REQUEST_BODY_BYTES: int = _get_positive_int_env("MAX_REQUEST_BODY_BYTES", 8192)
MAX_GROUND_ID_LENGTH: int = _get_positive_int_env("MAX_GROUND_ID_LENGTH", 64)
MAX_ACTIVITY_LENGTH: int = _get_positive_int_env("MAX_ACTIVITY_LENGTH", 64)
MAX_USER_QUESTION_LENGTH: int = _get_positive_int_env("MAX_USER_QUESTION_LENGTH", 300)

# Provisional Clear Air Window Confidence Score configuration (60 + 30 + 10 = 100)
# Scope: Air-quality data reliability only (not weather risk or AQI severity).
CONFIDENCE_FRESHNESS_MAX_POINTS: int = 60
CONFIDENCE_FRESHNESS_MODERATE_END_POINTS: int = 30
CONFIDENCE_COMPLETENESS_MAX_POINTS: int = 30
CONFIDENCE_PROVENANCE_MAX_POINTS: int = 10

CONFIDENCE_FRESH_AGE_MINUTES: int = 60
CONFIDENCE_MODERATE_AGE_MAX_MINUTES: int = 180
CONFIDENCE_STALE_AGE_MAX_MINUTES: int = 360

CONFIDENCE_POINTS_PER_AIR_QUALITY_FIELD: int = 10

CONFIDENCE_HIGH_MIN: int = 75
CONFIDENCE_MODERATE_MIN: int = 40
CONFIDENCE_LOW_MIN: int = 0

RECOGNIZED_AIR_QUALITY_SOURCES: frozenset[str] = frozenset(
    {"open-meteo-air-quality"}
)
RECOGNIZED_AIR_QUALITY_SOURCE_TYPES: frozenset[str] = frozenset({"model_based"})
RECOGNIZED_PM_UNITS: frozenset[str] = frozenset({"ug/m3"})
RECOGNIZED_AQI_SCALES: frozenset[str] = frozenset({"us_aqi"})


def _require_int(value: object, name: str) -> None:
    """Require an exact integer value, rejecting booleans and non-integers."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer (booleans are not allowed).")


def _validate_recognized_string_set(values: object, name: str) -> None:
    """Require a non-empty collection containing only non-empty strings."""
    if not isinstance(values, (set, frozenset)) or not values:
        raise ValueError(f"{name} must be a non-empty set of strings.")
    for entry in values:
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError(f"{name} must contain only non-empty strings.")


def validate_confidence_config(
    freshness_max: int = CONFIDENCE_FRESHNESS_MAX_POINTS,
    freshness_moderate_end: int = CONFIDENCE_FRESHNESS_MODERATE_END_POINTS,
    completeness_max: int = CONFIDENCE_COMPLETENESS_MAX_POINTS,
    provenance_max: int = CONFIDENCE_PROVENANCE_MAX_POINTS,
    fresh_age_minutes: int = CONFIDENCE_FRESH_AGE_MINUTES,
    moderate_age_max_minutes: int = CONFIDENCE_MODERATE_AGE_MAX_MINUTES,
    stale_age_max_minutes: int = CONFIDENCE_STALE_AGE_MAX_MINUTES,
    points_per_field: int = CONFIDENCE_POINTS_PER_AIR_QUALITY_FIELD,
    high_min: int = CONFIDENCE_HIGH_MIN,
    moderate_min: int = CONFIDENCE_MODERATE_MIN,
    low_min: int = CONFIDENCE_LOW_MIN,
    recognized_sources: frozenset[str] = RECOGNIZED_AIR_QUALITY_SOURCES,
    recognized_source_types: frozenset[str] = RECOGNIZED_AIR_QUALITY_SOURCE_TYPES,
    recognized_pm_units: frozenset[str] = RECOGNIZED_PM_UNITS,
    recognized_aqi_scales: frozenset[str] = RECOGNIZED_AQI_SCALES,
) -> None:
    """Validate that Confidence Score weights, boundaries, and lookup sets are valid."""
    int_params = (
        (freshness_max, "CONFIDENCE_FRESHNESS_MAX_POINTS"),
        (freshness_moderate_end, "CONFIDENCE_FRESHNESS_MODERATE_END_POINTS"),
        (completeness_max, "CONFIDENCE_COMPLETENESS_MAX_POINTS"),
        (provenance_max, "CONFIDENCE_PROVENANCE_MAX_POINTS"),
        (fresh_age_minutes, "CONFIDENCE_FRESH_AGE_MINUTES"),
        (moderate_age_max_minutes, "CONFIDENCE_MODERATE_AGE_MAX_MINUTES"),
        (stale_age_max_minutes, "CONFIDENCE_STALE_AGE_MAX_MINUTES"),
        (points_per_field, "CONFIDENCE_POINTS_PER_AIR_QUALITY_FIELD"),
        (high_min, "CONFIDENCE_HIGH_MIN"),
        (moderate_min, "CONFIDENCE_MODERATE_MIN"),
        (low_min, "CONFIDENCE_LOW_MIN"),
    )
    for param_value, param_name in int_params:
        _require_int(param_value, param_name)

    if freshness_max < 0 or completeness_max < 0 or provenance_max < 0:
        raise ValueError("Confidence component maximums must be non-negative.")
    if freshness_max + completeness_max + provenance_max != 100:
        raise ValueError("Confidence component maximums must sum to 100.")
    if not (0 <= freshness_moderate_end <= freshness_max):
        raise ValueError(
            "CONFIDENCE_FRESHNESS_MODERATE_END_POINTS must be between 0 and freshness max."
        )
    if not (0 <= fresh_age_minutes < moderate_age_max_minutes < stale_age_max_minutes):
        raise ValueError("Confidence age boundaries must be strictly increasing.")
    if points_per_field < 0 or (points_per_field * 3) != completeness_max:
        raise ValueError(
            "CONFIDENCE_POINTS_PER_AIR_QUALITY_FIELD * 3 must equal completeness max."
        )
    if not (0 <= low_min < moderate_min < high_min <= 100):
        raise ValueError(
            "Confidence tier thresholds must satisfy 0 <= LOW < MOD < HIGH <= 100."
        )

    _validate_recognized_string_set(
        recognized_sources, "RECOGNIZED_AIR_QUALITY_SOURCES"
    )
    _validate_recognized_string_set(
        recognized_source_types, "RECOGNIZED_AIR_QUALITY_SOURCE_TYPES"
    )
    _validate_recognized_string_set(recognized_pm_units, "RECOGNIZED_PM_UNITS")
    _validate_recognized_string_set(recognized_aqi_scales, "RECOGNIZED_AQI_SCALES")


validate_confidence_config()

# Decision orchestrator guardrail (reserved for later Module 2.9 integration)
MIN_CONFIDENCE_FOR_GO: int = 40

# Provisional Winter Risk Score configuration (0-100, higher = greater risk)
# NOTE: Provisional heuristics — NOT officially validated safety standards.
RISK_HIGH_MIN: int = 60
RISK_MODERATE_MIN: int = 30
MIN_RISK_AVAILABLE_WEIGHT: int = 60

REQUIRED_RISK_COMPONENTS: frozenset[str] = frozenset(
    {"aqi", "temp", "visibility", "wind", "precipitation"}
)

RISK_ACTIVITY_WEIGHTS: dict[str, dict[str, int]] = {
    "default": {"aqi": 35, "temp": 20, "visibility": 20, "wind": 15, "precipitation": 10},
    "walking": {"aqi": 35, "temp": 20, "visibility": 20, "wind": 15, "precipitation": 10},
    "running": {"aqi": 45, "temp": 20, "visibility": 15, "wind": 10, "precipitation": 10},
    "jogging": {"aqi": 45, "temp": 20, "visibility": 15, "wind": 10, "precipitation": 10},
    "cycling": {"aqi": 30, "temp": 10, "visibility": 30, "wind": 20, "precipitation": 10},
    "commuting": {"aqi": 30, "temp": 10, "visibility": 30, "wind": 20, "precipitation": 10},
    "kids_play": {"aqi": 45, "temp": 25, "visibility": 10, "wind": 10, "precipitation": 10},
    "elderly_walk": {"aqi": 45, "temp": 25, "visibility": 10, "wind": 10, "precipitation": 10},
    "outdoor_work": {"aqi": 35, "temp": 25, "visibility": 15, "wind": 10, "precipitation": 15},
    # Provisional frontend activity profiles (reusing existing baseline profiles):
    "travelling": {"aqi": 30, "temp": 10, "visibility": 30, "wind": 20, "precipitation": 10},
    "outdoor_sports": {"aqi": 45, "temp": 20, "visibility": 15, "wind": 10, "precipitation": 10},
    "college_commute": {"aqi": 30, "temp": 10, "visibility": 30, "wind": 20, "precipitation": 10},
    "outdoor_events": {"aqi": 35, "temp": 25, "visibility": 15, "wind": 10, "precipitation": 15},
}

# Piecewise linear risk breakpoints: tuple of (input_value, risk_score 0-100)
RISK_AQI_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("0"), Decimal("0")),
    (Decimal("50"), Decimal("20")),
    (Decimal("100"), Decimal("45")),
    (Decimal("150"), Decimal("70")),
    (Decimal("200"), Decimal("85")),
    (Decimal("300"), Decimal("95")),
    (Decimal("500"), Decimal("100")),
)

RISK_TEMP_COMFORT_MIN_C: Decimal = Decimal("18")
RISK_TEMP_COMFORT_MAX_C: Decimal = Decimal("26")
RISK_TEMP_COLD_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("18"), Decimal("0")),
    (Decimal("10"), Decimal("30")),
    (Decimal("0"), Decimal("70")),
    (Decimal("-10"), Decimal("100")),
)
RISK_TEMP_HEAT_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("26"), Decimal("0")),
    (Decimal("32"), Decimal("35")),
    (Decimal("38"), Decimal("75")),
    (Decimal("43"), Decimal("100")),
)

RISK_VISIBILITY_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("10"), Decimal("0")),
    (Decimal("5"), Decimal("25")),
    (Decimal("2"), Decimal("55")),
    (Decimal("0.5"), Decimal("85")),
    (Decimal("0"), Decimal("100")),
)

RISK_WIND_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("12"), Decimal("0")),
    (Decimal("25"), Decimal("30")),
    (Decimal("40"), Decimal("65")),
    (Decimal("60"), Decimal("90")),
    (Decimal("80"), Decimal("100")),
)

# Precipitation rate breakpoints in mm/hour equivalent
RISK_PRECIP_RATE_BREAKPOINTS: tuple[tuple[Decimal, Decimal], ...] = (
    (Decimal("0"), Decimal("0")),
    (Decimal("1"), Decimal("25")),
    (Decimal("5"), Decimal("60")),
    (Decimal("15"), Decimal("85")),
    (Decimal("25"), Decimal("100")),
)

# WMO fog floors (applied only when visibility_km is present)
RISK_FOG_CODE_FLOORS: dict[int, int] = {
    45: 45,  # Fog
    48: 60,  # Depositing rime fog
}

# WMO weather codes that force DELAY regardless of weighted score or missing data
RISK_SEVERE_WEATHER_CODES: frozenset[int] = frozenset(
    {
        95, 96, 97, 99,  # Thunderstorms
        56, 57, 66, 67,  # Freezing drizzle / freezing rain
        82,              # Violent rain showers
        86,              # Heavy snow showers
    }
)

# WMO codes enforcing at least CAUTION when precipitation interval is unavailable
RISK_CAUTION_WHEN_PRECIP_INTERVAL_MISSING_CODES: frozenset[int] = frozenset(
    {
        65,  # Heavy rain
        75,  # Heavy snowfall
    }
)

# Extreme single-hazard override thresholds (strict comparison)
RISK_EXTREME_AQI: Decimal = Decimal("200")
RISK_EXTREME_COLD_C: Decimal = Decimal("-5")
RISK_EXTREME_HEAT_C: Decimal = Decimal("40")
RISK_EXTREME_VISIBILITY_KM: Decimal = Decimal("0.25")
RISK_EXTREME_WIND_KMH: Decimal = Decimal("60")
RISK_EXTREME_PRECIP_RATE_MM_H: Decimal = Decimal("15")


def _require_finite_decimal(value: object, name: str) -> Decimal:
    """Require a finite numeric value (rejecting booleans) as Decimal."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"{name} must be a finite number (booleans are not allowed).")
    dec = value if isinstance(value, Decimal) else Decimal(str(value))
    if not dec.is_finite():
        raise ValueError(f"{name} must be finite (NaN/Infinity are not allowed).")
    return dec


def _validate_breakpoints(
    breakpoints: tuple[tuple[Decimal, Decimal], ...],
    name: str,
    *,
    decreasing_x: bool = False,
) -> None:
    """Validate non-empty monotonic breakpoint tuples with scores in [0, 100]."""
    if not isinstance(breakpoints, tuple) or len(breakpoints) < 2:
        raise ValueError(f"{name} must be a tuple with at least two breakpoints.")
    prev_x: Decimal | None = None
    for point in breakpoints:
        if not isinstance(point, tuple) or len(point) != 2:
            raise ValueError(f"{name} entries must be (x, score) pairs.")
        x_val = _require_finite_decimal(point[0], f"{name}.x")
        y_val = _require_finite_decimal(point[1], f"{name}.score")
        if not (Decimal("0") <= y_val <= Decimal("100")):
            raise ValueError(f"{name} scores must be between 0 and 100.")
        if prev_x is not None:
            if decreasing_x and not (x_val < prev_x):
                raise ValueError(f"{name} input values must be strictly decreasing.")
            if not decreasing_x and not (x_val > prev_x):
                raise ValueError(f"{name} input values must be strictly increasing.")
        prev_x = x_val


def _validate_wmo_code_set(codes: object, name: str) -> None:
    """Validate a set/frozenset of integer WMO weather codes in 0..99."""
    if not isinstance(codes, (set, frozenset)):
        raise ValueError(f"{name} must be a set or frozenset of WMO integer codes.")
    for code in codes:
        _require_int(code, name)
        if not (0 <= code <= 99):
            raise ValueError(f"{name} codes must be between 0 and 99.")


def validate_risk_config(
    *,
    min_confidence_for_go: int = MIN_CONFIDENCE_FOR_GO,
    high_min: int = RISK_HIGH_MIN,
    moderate_min: int = RISK_MODERATE_MIN,
    min_available_weight: int = MIN_RISK_AVAILABLE_WEIGHT,
    activity_weights: dict[str, dict[str, int]] = RISK_ACTIVITY_WEIGHTS,
    aqi_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_AQI_BREAKPOINTS,
    temp_cold_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_TEMP_COLD_BREAKPOINTS,
    temp_heat_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_TEMP_HEAT_BREAKPOINTS,
    visibility_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_VISIBILITY_BREAKPOINTS,
    wind_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_WIND_BREAKPOINTS,
    precip_rate_breakpoints: tuple[tuple[Decimal, Decimal], ...] = RISK_PRECIP_RATE_BREAKPOINTS,
    fog_code_floors: dict[int, int] = RISK_FOG_CODE_FLOORS,
    severe_weather_codes: frozenset[int] = RISK_SEVERE_WEATHER_CODES,
    caution_missing_precip_codes: frozenset[int] = RISK_CAUTION_WHEN_PRECIP_INTERVAL_MISSING_CODES,
    extreme_aqi: Decimal = RISK_EXTREME_AQI,
    extreme_cold_c: Decimal = RISK_EXTREME_COLD_C,
    extreme_heat_c: Decimal = RISK_EXTREME_HEAT_C,
    extreme_visibility_km: Decimal = RISK_EXTREME_VISIBILITY_KM,
    extreme_wind_kmh: Decimal = RISK_EXTREME_WIND_KMH,
    extreme_precip_rate_mm_h: Decimal = RISK_EXTREME_PRECIP_RATE_MM_H,
) -> None:
    """Validate Winter Risk Score weights, breakpoints, tiers, and overrides."""
    _require_int(min_confidence_for_go, "MIN_CONFIDENCE_FOR_GO")
    if not (0 <= min_confidence_for_go <= 100):
        raise ValueError("MIN_CONFIDENCE_FOR_GO must be between 0 and 100.")

    _require_int(high_min, "RISK_HIGH_MIN")
    _require_int(moderate_min, "RISK_MODERATE_MIN")
    if not (0 < moderate_min < high_min <= 100):
        raise ValueError("Risk tier thresholds must satisfy 0 < MODERATE < HIGH <= 100.")

    _require_int(min_available_weight, "MIN_RISK_AVAILABLE_WEIGHT")
    if not (0 < min_available_weight <= 100):
        raise ValueError("MIN_RISK_AVAILABLE_WEIGHT must be between 1 and 100.")

    if not isinstance(activity_weights, dict) or "default" not in activity_weights:
        raise ValueError("RISK_ACTIVITY_WEIGHTS must be a dict containing 'default'.")
    for profile_name, weights in activity_weights.items():
        if not isinstance(profile_name, str) or not profile_name.strip():
            raise ValueError("Activity profile names must be non-empty strings.")
        if not isinstance(weights, dict) or set(weights.keys()) != REQUIRED_RISK_COMPONENTS:
            raise ValueError(
                f"Activity profile '{profile_name}' must define exact keys: "
                f"{sorted(REQUIRED_RISK_COMPONENTS)}."
            )
        total_weight = 0
        for comp_name, weight in weights.items():
            _require_int(weight, f"{profile_name}.{comp_name}")
            if weight < 0:
                raise ValueError(f"Weight '{profile_name}.{comp_name}' must be non-negative.")
            total_weight += weight
        if total_weight != 100:
            raise ValueError(
                f"Activity profile '{profile_name}' weights must sum to 100."
            )

    _validate_breakpoints(aqi_breakpoints, "RISK_AQI_BREAKPOINTS")
    _validate_breakpoints(
        temp_cold_breakpoints, "RISK_TEMP_COLD_BREAKPOINTS", decreasing_x=True
    )
    _validate_breakpoints(temp_heat_breakpoints, "RISK_TEMP_HEAT_BREAKPOINTS")
    _validate_breakpoints(
        visibility_breakpoints, "RISK_VISIBILITY_BREAKPOINTS", decreasing_x=True
    )
    _validate_breakpoints(wind_breakpoints, "RISK_WIND_BREAKPOINTS")
    _validate_breakpoints(precip_rate_breakpoints, "RISK_PRECIP_RATE_BREAKPOINTS")

    if not isinstance(fog_code_floors, dict):
        raise ValueError("RISK_FOG_CODE_FLOORS must be a dict mapping code -> floor.")
    for code, floor_score in fog_code_floors.items():
        _require_int(code, "RISK_FOG_CODE_FLOORS.key")
        _require_int(floor_score, "RISK_FOG_CODE_FLOORS.value")
        if not (0 <= code <= 99):
            raise ValueError("RISK_FOG_CODE_FLOORS keys must be WMO codes in 0..99.")
        if not (0 <= floor_score <= 100):
            raise ValueError("RISK_FOG_CODE_FLOORS values must be between 0 and 100.")

    _validate_wmo_code_set(severe_weather_codes, "RISK_SEVERE_WEATHER_CODES")
    _validate_wmo_code_set(
        caution_missing_precip_codes,
        "RISK_CAUTION_WHEN_PRECIP_INTERVAL_MISSING_CODES",
    )

    ext_aqi = _require_finite_decimal(extreme_aqi, "RISK_EXTREME_AQI")
    ext_cold = _require_finite_decimal(extreme_cold_c, "RISK_EXTREME_COLD_C")
    ext_heat = _require_finite_decimal(extreme_heat_c, "RISK_EXTREME_HEAT_C")
    ext_vis = _require_finite_decimal(extreme_visibility_km, "RISK_EXTREME_VISIBILITY_KM")
    ext_wind = _require_finite_decimal(extreme_wind_kmh, "RISK_EXTREME_WIND_KMH")
    ext_precip = _require_finite_decimal(
        extreme_precip_rate_mm_h, "RISK_EXTREME_PRECIP_RATE_MM_H"
    )
    if ext_aqi < 0 or ext_vis < 0 or ext_wind < 0 or ext_precip < 0:
        raise ValueError("Extreme AQI/visibility/wind/precipitation thresholds must be >= 0.")
    if not (ext_cold < ext_heat):
        raise ValueError("RISK_EXTREME_COLD_C must be less than RISK_EXTREME_HEAT_C.")


validate_risk_config()

# Gemini REST API configuration (Module 2.7)
# Fixed official Google endpoint — never override hostname via environment variable.
GEMINI_API_ORIGIN: str = "https://generativelanguage.googleapis.com"
GEMINI_API_VERSION: str = "v1beta"
GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or (
    "gemini-3.5-flash-lite"
)
GEMINI_TIMEOUT_SECONDS: float = _get_positive_float_env("GEMINI_TIMEOUT_SECONDS", 12.0)
GEMINI_MAX_OUTPUT_TOKENS: int = _get_positive_int_env("GEMINI_MAX_OUTPUT_TOKENS", 512)
GEMINI_MAX_RESPONSE_BYTES: int = _get_positive_int_env("GEMINI_MAX_RESPONSE_BYTES", 65536)

# Bounded retry & total-budget settings (fit cleanly inside 25 s Lambda timeout)
GEMINI_MAX_RETRIES: int = _get_non_negative_int_env("GEMINI_MAX_RETRIES", 2)
GEMINI_TOTAL_BUDGET_SECONDS: float = _get_positive_float_env(
    "GEMINI_TOTAL_BUDGET_SECONDS", 18.0
)
GEMINI_BACKOFF_BASE_SECONDS: float = _get_positive_float_env(
    "GEMINI_BACKOFF_BASE_SECONDS", 0.5
)
GEMINI_BACKOFF_MAX_SECONDS: float = _get_positive_float_env(
    "GEMINI_BACKOFF_MAX_SECONDS", 4.0
)
GEMINI_LAMBDA_SAFETY_MARGIN_SECONDS: float = 3.0
GEMINI_RETRYABLE_HTTP_STATUSES: frozenset[int] = frozenset({429, 500, 502, 503, 504})

# Strict Python post-validation limits for Gemini structured JSON output
GEMINI_SUMMARY_MAX_LEN: int = 280
GEMINI_ACTIVITY_IMPACT_MAX_LEN: int = 400
GEMINI_TIMING_ADVICE_MAX_LEN: int = 280
GEMINI_EXPLANATION_MAX_LEN: int = 600
GEMINI_ANSWER_MAX_LEN: int = 400
GEMINI_MAX_PRECAUTIONS: int = 6
GEMINI_PRECAUTION_MAX_LEN: int = 160

_GEMINI_MODEL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"


def validate_gemini_model_name(model_name: object) -> str:
    """Validate Gemini model identifier to prevent URL injection/traversal."""
    import re

    if not isinstance(model_name, str):
        raise ValueError("GEMINI_MODEL must be a string.")
    cleaned = model_name.strip()
    if not cleaned or not re.fullmatch(_GEMINI_MODEL_NAME_PATTERN, cleaned):
        raise ValueError(
            "GEMINI_MODEL must contain only alphanumeric, dot, underscore, or hyphen characters."
        )
    if ".." in cleaned:
        raise ValueError("GEMINI_MODEL must not contain path traversal sequences.")
    return cleaned


def validate_gemini_config(
    *,
    model: str = GEMINI_MODEL,
    timeout_seconds: float = GEMINI_TIMEOUT_SECONDS,
    max_output_tokens: int = GEMINI_MAX_OUTPUT_TOKENS,
    max_response_bytes: int = GEMINI_MAX_RESPONSE_BYTES,
    max_retries: int = GEMINI_MAX_RETRIES,
    total_budget_seconds: float = GEMINI_TOTAL_BUDGET_SECONDS,
    backoff_base_seconds: float = GEMINI_BACKOFF_BASE_SECONDS,
    backoff_max_seconds: float = GEMINI_BACKOFF_MAX_SECONDS,
) -> None:
    """Validate Gemini REST configuration parameters."""
    validate_gemini_model_name(model)
    timeout_dec = _require_finite_decimal(timeout_seconds, "GEMINI_TIMEOUT_SECONDS")
    if timeout_dec <= Decimal("0") or timeout_dec > Decimal("60"):
        raise ValueError("GEMINI_TIMEOUT_SECONDS must be between 0 and 60.")
    _require_int(max_output_tokens, "GEMINI_MAX_OUTPUT_TOKENS")
    if not (1 <= max_output_tokens <= 4096):
        raise ValueError("GEMINI_MAX_OUTPUT_TOKENS must be between 1 and 4096.")
    _require_int(max_response_bytes, "GEMINI_MAX_RESPONSE_BYTES")
    if not (1024 <= max_response_bytes <= 1_048_576):
        raise ValueError("GEMINI_MAX_RESPONSE_BYTES must be between 1024 and 1048576.")
    _require_int(max_retries, "GEMINI_MAX_RETRIES")
    if not (0 <= max_retries <= 2):
        raise ValueError("GEMINI_MAX_RETRIES must be between 0 and 2.")
    budget_dec = _require_finite_decimal(
        total_budget_seconds, "GEMINI_TOTAL_BUDGET_SECONDS"
    )
    if budget_dec <= Decimal("0") or budget_dec > Decimal("60"):
        raise ValueError("GEMINI_TOTAL_BUDGET_SECONDS must be between 0 and 60.")
    base_dec = _require_finite_decimal(
        backoff_base_seconds, "GEMINI_BACKOFF_BASE_SECONDS"
    )
    max_dec = _require_finite_decimal(
        backoff_max_seconds, "GEMINI_BACKOFF_MAX_SECONDS"
    )
    if base_dec <= Decimal("0") or max_dec < base_dec:
        raise ValueError(
            "GEMINI_BACKOFF_MAX_SECONDS must be >= positive GEMINI_BACKOFF_BASE_SECONDS."
        )


validate_gemini_config()

# Non-destructive stale-data simulation configuration (Module 2.9)
SIMULATE_STALE_OFFSET_MINUTES: int = _get_positive_int_env(
    "SIMULATE_STALE_OFFSET_MINUTES", 360
)
SIMULATE_STALE_AGED_DOMAINS: tuple[str, ...] = ("air_quality",)


def validate_simulation_config(
    *,
    offset_minutes: int = SIMULATE_STALE_OFFSET_MINUTES,
    aged_domains: tuple[str, ...] = SIMULATE_STALE_AGED_DOMAINS,
) -> None:
    """Validate simulateStale offset and aged-domain settings."""
    _require_int(offset_minutes, "SIMULATE_STALE_OFFSET_MINUTES")
    if not (1 <= offset_minutes <= 10080):
        raise ValueError("SIMULATE_STALE_OFFSET_MINUTES must be between 1 and 10080.")
    if not isinstance(aged_domains, tuple) or aged_domains != ("air_quality",):
        raise ValueError("SIMULATE_STALE_AGED_DOMAINS must be ('air_quality',).")


validate_simulation_config()
