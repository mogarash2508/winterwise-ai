"""AWS Lambda entrypoint for AnalyzeActivity (Module 2.9 — Full Integration).

End-to-end deterministic workflow:
1. Enforce POST-only routing (CORS & OPTIONS owned exclusively by Function URL).
2. Parse and validate request payload (400 on ValidationError).
3. Query latest DynamoDB item (read-only; 404 if missing, 503 on RepositoryError).
4. Normalize item (preserving original timestamps and units).
5. Apply non-destructive in-memory stale simulation (air_quality only, -360 min).
6. Compute Clear Air Window Confidence Score (on effective reading) and
   Winter Risk Score (on original reading).
7. Orchestrate final deterministic decision (GO | CAUTION | DELAY | INSUFFICIENT_DATA).
8. Invoke Gemini explanation service with final decision (explanation only).
9. Resolve Gemini output or deterministic Python fallback via Module 2.8.
10. Return structured JSON matching API_CONTRACT_DRAFT.md (no CORS headers).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
from typing import Any

import config
from engine import (
    ConfidenceResult,
    FinalDecisionResult,
    WinterRiskResult,
    calculate_confidence,
    calculate_winter_risk,
    orchestrate_decision,
)
from normalizers import (
    NormalizedReading,
    SimulationMetadata,
    apply_stale_simulation,
    normalize_dynamodb_item,
)
from repositories import DynamoDBRepository, RepositoryError
from services import (
    ResolvedAIResponse,
    generate_gemini_explanation,
    resolve_ai_response,
)
from validators import ValidationError, parse_json_body, validate_analyze_request


def _json_response(status_code: int, body: dict[str, Any]) -> dict[str, Any]:
    """Build a Lambda Function URL JSON response without CORS headers."""
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }


def _error_response(
    status_code: int,
    code: str,
    message: str,
    request_id: str | None,
    details: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Build a safe, structured error response without exposing tracebacks."""
    error_obj: dict[str, Any] = {
        "code": code,
        "message": message,
    }
    if details:
        error_obj["details"] = details

    payload: dict[str, Any] = {"error": error_obj}
    if request_id:
        payload["requestId"] = request_id
    return _json_response(status_code, payload)


def _extract_http_method(event: dict[str, Any]) -> str:
    """Extract the HTTP method from a Lambda Function URL v2 event."""
    request_context = event.get("requestContext")
    if isinstance(request_context, dict):
        http_info = request_context.get("http")
        if isinstance(http_info, dict):
            method = http_info.get("method")
            if isinstance(method, str):
                return method.upper()
    return ""


def _extract_request_id(event: dict[str, Any], context: Any) -> str | None:
    """Extract request ID from event context or Lambda runtime context."""
    request_context = event.get("requestContext")
    if isinstance(request_context, dict):
        req_id = request_context.get("requestId")
        if isinstance(req_id, str) and req_id:
            return req_id
    aws_request_id = getattr(context, "aws_request_id", None)
    if isinstance(aws_request_id, str) and aws_request_id:
        return aws_request_id
    return None


def _resolve_analyzed_at(clock: Callable[[], datetime] | None) -> datetime:
    """Return real timezone-aware UTC request time."""
    now = clock() if clock is not None else datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("clock must return a timezone-aware datetime.")
    return now.astimezone(timezone.utc)


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _compute_age_minutes(analyzed_at_utc: datetime, raw_valid_time: str | None) -> int | float | None:
    """Compute non-negative age in minutes using exact Decimal arithmetic."""
    if not isinstance(raw_valid_time, str) or not raw_valid_time.strip():
        return None
    candidate = raw_valid_time.strip()
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        valid_dt = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if valid_dt.tzinfo is None or valid_dt.utcoffset() is None:
        return None
    delta_seconds = Decimal(str((analyzed_at_utc - valid_dt.astimezone(timezone.utc)).total_seconds()))
    if delta_seconds < 0:
        return None
    age = (delta_seconds / Decimal("60")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if age == age.to_integral_value():
        return int(age)
    return float(age)


def _build_api_response_body(
    *,
    request_id: str | None,
    analyzed_at_utc: datetime,
    original_reading: NormalizedReading,
    effective_reading: NormalizedReading,
    simulation_meta: SimulationMetadata,
    activity: str,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    final_decision: FinalDecisionResult,
    resolved_ai: ResolvedAIResponse,
) -> dict[str, Any]:
    """Assemble the final JSON response conforming to API_CONTRACT_DRAFT.md."""
    orig_weather = original_reading.weather
    eff_weather = effective_reading.weather
    orig_aq = original_reading.air_quality
    eff_aq = effective_reading.air_quality
    loc = original_reading.location

    conf_dict = confidence_result.to_dict()
    risk_dict = risk_result.to_dict()

    all_warnings: list[str] = list(original_reading.warnings)
    if simulation_meta.note:
        all_warnings.append(simulation_meta.note)
    all_warnings.extend(risk_result.warnings)
    all_warnings.extend(confidence_result.warnings)
    deduped_warnings = list(dict.fromkeys(all_warnings))

    return {
        "requestId": request_id,
        "analyzedAt": _format_utc(analyzed_at_utc),
        "location": {
            "groundId": loc.ground_id,
            "groundName": loc.ground_name,
            "isSimulatedGround": loc.is_simulated_ground,
            "coordinates": {
                "lat": loc.latitude,
                "lon": loc.longitude,
            },
        },
        "activity": activity,
        "simulation": simulation_meta.to_dict(),
        "decision": final_decision.to_dict(),
        "scores": {
            "winterRisk": {
                "value": risk_dict["score"],
                "scale": "0-100",
                "level": risk_dict["level"],
                "riskDecision": risk_dict["riskDecision"],
                "profileUsed": risk_dict["profileUsed"],
                "availableWeight": risk_dict["availableWeight"],
                "completenessRatio": risk_dict["completenessRatio"],
                "isPartialData": risk_dict["isPartialData"],
                "components": risk_dict["components"],
                "overrideReasons": risk_dict["overrideReasons"],
                "warnings": risk_dict["warnings"],
                "provisional": risk_dict["provisional"],
            },
            "confidence": {
                "value": conf_dict["score"],
                "scale": "0-100",
                "tier": conf_dict["tier"],
                "scope": conf_dict["scope"],
                "dataSourceType": eff_aq.provenance.data_source_type,
                "components": conf_dict["components"],
                "warnings": conf_dict["warnings"],
                "provisional": conf_dict["provisional"],
            },
        },
        "weather": {
            "provenance": {
                "source": orig_weather.provenance.source,
                "dataSourceType": orig_weather.provenance.data_source_type,
                "fetchedAt": orig_weather.provenance.fetched_at,
                "validTime": orig_weather.provenance.valid_time,
                "sourceUpdatedAt": orig_weather.provenance.source_updated_at,
            },
            "timestamps": {
                "original": {
                    "validTime": orig_weather.provenance.valid_time,
                    "ageMinutes": _compute_age_minutes(
                        analyzed_at_utc, orig_weather.provenance.valid_time
                    ),
                },
                "effective": {
                    "validTime": eff_weather.provenance.valid_time,
                    "ageMinutes": _compute_age_minutes(
                        analyzed_at_utc, eff_weather.provenance.valid_time
                    ),
                },
            },
            "temperatureC": orig_weather.temp_c,
            "humidityPct": orig_weather.humidity_pct,
            "windSpeedKph": orig_weather.wind_speed_kmh,
            "weatherCode": orig_weather.weather_code,
            "precipitationMm": orig_weather.precipitation_mm,
            "precipitationIntervalSeconds": orig_weather.precipitation_interval_seconds,
            "visibilityKm": orig_weather.visibility_km,
        },
        "airQuality": {
            "provenance": {
                "source": orig_aq.provenance.source,
                "dataSourceType": orig_aq.provenance.data_source_type,
                "fetchedAt": orig_aq.provenance.fetched_at,
                "validTime": orig_aq.provenance.valid_time,
                "sourceUpdatedAt": orig_aq.provenance.source_updated_at,
            },
            "timestamps": {
                "original": {
                    "validTime": orig_aq.provenance.valid_time,
                    "ageMinutes": _compute_age_minutes(
                        analyzed_at_utc, orig_aq.provenance.valid_time
                    ),
                },
                "effective": {
                    "validTime": eff_aq.provenance.valid_time,
                    "ageMinutes": _compute_age_minutes(
                        analyzed_at_utc, eff_aq.provenance.valid_time
                    ),
                },
            },
            "station": {
                "available": orig_aq.station.available,
                "id": orig_aq.station.id,
                "name": orig_aq.station.name,
                "distanceKm": orig_aq.station.distance_km,
            },
            "aqi": {
                "value": orig_aq.aqi,
                "standard": orig_aq.aqi_scale,
                "isCpcbNationalAqi": orig_aq.is_cpcb_national_aqi,
                "note": (
                    "Open-Meteo us_aqi is model-based US AQI and must never be "
                    "labeled as CPCB National AQI."
                ),
            },
            "pollutants": {
                "pm25UgM3": orig_aq.pm25_ug_m3,
                "pm10UgM3": orig_aq.pm10_ug_m3,
                "unit": orig_aq.pm_unit,
            },
        },
        "recommendations": list(final_decision.recommendations),
        "precautions": list(final_decision.precautions),
        "ai": resolved_ai.to_dict(),
        "warnings": deduped_warnings,
    }


def _extract_remaining_gemini_budget_seconds(context: Any) -> float | None:
    """Compute remaining Lambda time available for Gemini calls, reserving safety margin."""
    get_remaining = getattr(context, "get_remaining_time_in_millis", None)
    if not callable(get_remaining):
        return None
    try:
        remaining_ms = get_remaining()
    except Exception:
        return None
    if isinstance(remaining_ms, bool) or not isinstance(remaining_ms, (int, float)):
        return None
    remaining_s = (float(remaining_ms) / 1000.0) - config.GEMINI_LAMBDA_SAFETY_MARGIN_SECONDS
    return max(0.0, remaining_s)


def handle_analyze_request(
    event: dict[str, Any] | None,
    context: Any = None,
    *,
    repository: Any = None,
    clock: Callable[[], datetime] | None = None,
    http_opener: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Execute the full AnalyzeActivity request-to-response pipeline."""
    safe_event = event if isinstance(event, dict) else {}
    request_id = _extract_request_id(safe_event, context)

    try:
        method = _extract_http_method(safe_event)
        if method != "POST":
            return _error_response(
                status_code=405,
                code="METHOD_NOT_ALLOWED",
                message="Only POST requests are supported.",
                request_id=request_id,
            )

        payload = parse_json_body(safe_event)
        validated = validate_analyze_request(payload)
        analyzed_at_utc = _resolve_analyzed_at(clock)

        active_repo = (
            repository if repository is not None else DynamoDBRepository.from_env()
        )
        raw_item = active_repo.get_latest_by_ground_id(validated.ground_id)
        if raw_item is None:
            return _error_response(
                status_code=404,
                code="LOCATION_DATA_NOT_FOUND",
                message=f"No environmental data found for groundId '{validated.ground_id}'.",
                request_id=request_id,
            )

        original_reading = normalize_dynamodb_item(raw_item)
        effective_reading, simulation_meta = apply_stale_simulation(
            original_reading,
            simulate_stale=validated.simulate_stale,
        )

        confidence_result = calculate_confidence(effective_reading, analyzed_at_utc)
        risk_result = calculate_winter_risk(original_reading, validated.activity)
        final_decision = orchestrate_decision(
            risk_result=risk_result,
            confidence_result=confidence_result,
            reading=original_reading,
        )

        gemini_result = generate_gemini_explanation(
            reading=effective_reading,
            confidence_result=confidence_result,
            risk_result=risk_result,
            activity=validated.activity,
            deterministic_decision=final_decision.status,
            user_question=validated.user_question,
            remaining_budget_seconds=_extract_remaining_gemini_budget_seconds(context),
            http_opener=http_opener,
        )
        resolved_ai = resolve_ai_response(
            reading=effective_reading,
            confidence_result=confidence_result,
            risk_result=risk_result,
            activity=validated.activity,
            deterministic_decision=final_decision.status,
            gemini_result=gemini_result,
            user_question=validated.user_question,
        )

        body = _build_api_response_body(
            request_id=request_id,
            analyzed_at_utc=analyzed_at_utc,
            original_reading=original_reading,
            effective_reading=effective_reading,
            simulation_meta=simulation_meta,
            activity=validated.activity,
            confidence_result=confidence_result,
            risk_result=risk_result,
            final_decision=final_decision,
            resolved_ai=resolved_ai,
        )
        return _json_response(200, body)

    except ValidationError as exc:
        return _error_response(
            status_code=400,
            code=exc.code,
            message=exc.message,
            request_id=request_id,
            details=exc.details,
        )
    except RepositoryError:
        return _error_response(
            status_code=503,
            code="DATA_STORE_UNAVAILABLE",
            message="Environmental data store is temporarily unavailable.",
            request_id=request_id,
        )
    except Exception:
        return _error_response(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
            request_id=request_id,
        )


def lambda_handler(event: dict[str, Any] | None, context: Any = None) -> dict[str, Any]:
    """AWS Lambda entrypoint for AnalyzeActivity."""
    return handle_analyze_request(event, context)
