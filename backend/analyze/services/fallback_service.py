"""Deterministic Python fallback and AI response resolution (Module 2.8).

Keeps fallback prose generation cleanly separated from ``gemini_client.py``.

Guarantees:
- Never calculates, modifies, or overrides Confidence Score, Winter Risk Score,
  risk level, or the final deterministic decision.
- Never substitutes ``risk_result.risk_decision`` for ``deterministic_decision``.
- Sets ``fallback_used=True`` and ``provider="deterministic_fallback"`` ONLY
  when deterministic fallback content is actually generated and supplied.
- Preserves the exact Gemini failure status in ``ai.status``.
- Always keeps ``can_override_decision=False``.
- Enforces the same length and item limits as Gemini output validation.
- Never exposes API keys, HTTP headers, raw provider responses, or arbitrary
  exception messages.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import config
from engine.confidence_engine import ConfidenceResult
from engine.risk_engine import WinterRiskResult
from normalizers.reading_normalizer import NormalizedReading
from services.gemini_client import GEMINI_PROVIDER, GeminiContent, GeminiResult


FALLBACK_PROVIDER = "deterministic_fallback"
_ALLOWED_DECISIONS: frozenset[str] = frozenset(
    {"GO", "CAUTION", "DELAY", "INSUFFICIENT_DATA"}
)

_SAFE_ERROR_MESSAGES: dict[str, str] = {
    "skipped_no_key": "Gemini API key is not configured; deterministic fallback supplied.",
    "http_error": "Gemini API returned an HTTP error; deterministic fallback supplied.",
    "timeout": "Gemini API request timed out; deterministic fallback supplied.",
    "tls_error": "Gemini API TLS connection failed; deterministic fallback supplied.",
    "network_error": "Gemini API network request failed; deterministic fallback supplied.",
    "oversized_response": "Gemini API response exceeded size limit; deterministic fallback supplied.",
    "empty_candidates": "Gemini returned no usable output; deterministic fallback supplied.",
    "safety_blocked": "Gemini output was blocked by safety filters; deterministic fallback supplied.",
    "truncated_response": "Gemini output was truncated; deterministic fallback supplied.",
    "invalid_json": "Gemini output was not valid JSON; deterministic fallback supplied.",
    "invalid_schema": "Gemini output failed schema validation; deterministic fallback supplied.",
    "config_error": "Gemini client configuration is invalid; deterministic fallback supplied.",
}

_ACTIVITY_PRECAUTIONS: dict[str, tuple[str, ...]] = {
    "walking": (
        "Wear comfortable layered clothing suited to current temperature and wind.",
        "Stay on well-lit paths and adjust pace if visibility drops.",
    ),
    "running": (
        "Reduce running intensity or move indoors if air quality or breathing feels harsh.",
        "Hydrate before heading out and choose routes with good footing and sightlines.",
    ),
    "jogging": (
        "Reduce jogging intensity or move indoors if air quality or breathing feels harsh.",
        "Hydrate before heading out and choose routes with good footing and sightlines.",
    ),
    "cycling": (
        "Use front/rear lights and reflective gear if visibility is reduced.",
        "Anticipate crosswinds and allow extra braking distance on damp surfaces.",
    ),
    "commuting": (
        "Allow extra travel time and use reflective gear or lights in low visibility.",
        "Be cautious of crosswinds and slippery road surfaces.",
    ),
    "kids_play": (
        "Limit outdoor playtime and watch children closely for coughing or discomfort.",
        "Keep warm, dry layers on hand and schedule frequent indoor breaks.",
    ),
    "elderly_walk": (
        "Keep walks short, choose flat sheltered routes, and carry needed medication.",
        "Monitor for respiratory discomfort, fatigue, or temperature sensitivity.",
    ),
    "outdoor_work": (
        "Schedule regular indoor/shaded recovery breaks and stay hydrated.",
        "Use appropriate protective gear for air quality, wind, or wet conditions.",
    ),
    "default": (
        "Dress appropriately for current conditions and monitor how you feel outdoors.",
        "Recheck updated environmental readings before extending outdoor time.",
    ),
}


@dataclass(frozen=True)
class FallbackContent:
    """Validated deterministic fallback text matching Gemini response bounds."""

    summary: str
    activity_impact: str
    precautions: tuple[str, ...]
    timing_advice: str
    explanation: str
    answer_to_user: str

    def to_dict(self) -> dict[str, Any]:
        """Return API-contract-aligned dictionary representation."""
        return {
            "summary": self.summary,
            "activityImpact": self.activity_impact,
            "precautions": list(self.precautions),
            "timingAdvice": self.timing_advice,
            "explanation": self.explanation,
            "answer": self.answer_to_user,
        }


@dataclass(frozen=True)
class ResolvedAIResponse:
    """Final ``ai`` payload conforming to ``API_CONTRACT_DRAFT.md``."""

    status: str
    provider: str
    model: str
    summary: str
    activity_impact: str
    precautions: tuple[str, ...]
    timing_advice: str
    explanation: str
    answer: str
    can_override_decision: bool = False
    fallback_used: bool = False
    error_code: str | None = None
    error_message: str | None = None
    http_status: int | None = None
    attempts: int | None = None
    total_duration_ms: int | None = None
    provider_request_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of the ``ai`` object."""
        payload: dict[str, Any] = {
            "status": self.status,
            "provider": self.provider,
            "model": self.model,
            "summary": self.summary,
            "activityImpact": self.activity_impact,
            "precautions": list(self.precautions),
            "timingAdvice": self.timing_advice,
            "explanation": self.explanation,
            "answer": self.answer,
            "canOverrideDecision": False,
            "fallbackUsed": self.fallback_used,
        }
        if self.error_code is not None:
            payload["errorCode"] = self.error_code
        if self.error_message is not None:
            payload["errorMessage"] = self.error_message
        if self.http_status is not None:
            payload["httpStatus"] = self.http_status
        if self.attempts is not None:
            payload["attempts"] = self.attempts
        if self.total_duration_ms is not None:
            payload["totalDurationMs"] = self.total_duration_ms
        if self.provider_request_id is not None:
            payload["providerRequestId"] = self.provider_request_id
        return payload


def _truncate(text: str, max_len: int) -> str:
    """Cleanly bound text to max_len characters without trailing whitespace."""
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    if max_len <= 3:
        return cleaned[:max_len]
    cut = cleaned[: max_len - 3].rstrip()
    return f"{cut}..."


def _format_confidence_phrase(confidence_result: ConfidenceResult) -> str:
    if confidence_result.score is None:
        return "UNAVAILABLE (score could not be calculated)"
    return f"{confidence_result.score}/100 ({confidence_result.tier})"


def _format_risk_phrase(risk_result: WinterRiskResult) -> str:
    if risk_result.score is None:
        return "UNKNOWN (insufficient inputs)"
    return f"{risk_result.score}/100 ({risk_result.level})"


def _format_station_provenance_phrase(reading: NormalizedReading) -> str:
    data_type = reading.air_quality.provenance.data_source_type
    if reading.air_quality.station.available:
        return "physical monitoring-station metadata is available"
    if data_type == "model_based":
        return (
            "this dataset uses Open-Meteo model-based data and does not include "
            "physical monitoring-station metadata"
        )
    return "physical monitoring-station metadata is not available in this dataset"


def _build_missing_metrics_list(
    reading: NormalizedReading,
    risk_result: WinterRiskResult,
) -> list[str]:
    missing: list[str] = []
    if reading.air_quality.aqi is None or not risk_result.components["aqi"].available:
        missing.append("US AQI")
    if reading.weather.temp_c is None:
        missing.append("temperature")
    if reading.weather.visibility_km is None:
        missing.append("visibility")
    if reading.weather.wind_speed_kmh is None:
        missing.append("wind speed")
    if (
        reading.weather.precipitation_mm is None
        or reading.weather.precipitation_interval_seconds is None
    ):
        missing.append("precipitation rate/interval")
    return missing


def _build_summary(
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    deterministic_decision: str,
) -> str:
    loc_label = reading.location.ground_name or reading.location.ground_id or "Selected ground"
    sim_tag = " [simulated test ground]" if reading.location.is_simulated_ground else ""
    text = (
        f"Decision: {deterministic_decision} for {loc_label}{sim_tag}. "
        f"Winter Risk: {_format_risk_phrase(risk_result)}. "
        f"Air-quality Confidence: {_format_confidence_phrase(confidence_result)}."
    )
    return _truncate(text, config.GEMINI_SUMMARY_MAX_LEN)


def _build_activity_impact(
    reading: NormalizedReading,
    risk_result: WinterRiskResult,
    activity: str,
) -> str:
    norm_activity = activity.strip().lower() if isinstance(activity, str) and activity.strip() else "outdoor activity"
    parts: list[str] = [f"For {norm_activity}"]
    if risk_result.profile_used == "default" and norm_activity not in {"default", "walking"}:
        parts[0] += " (default profile)"

    available_notes: list[str] = []
    aq = reading.air_quality
    weather = reading.weather

    if aq.aqi is not None and risk_result.components["aqi"].available:
        available_notes.append(f"US AQI {aq.aqi} (not CPCB National AQI)")
    if weather.temp_c is not None:
        available_notes.append(f"temp {weather.temp_c} C")
    if weather.visibility_km is not None:
        available_notes.append(f"visibility {weather.visibility_km} km")
    if weather.wind_speed_kmh is not None:
        available_notes.append(f"wind {weather.wind_speed_kmh} km/h")

    precip_comp = risk_result.components.get("precipitation")
    if precip_comp is not None and precip_comp.available and precip_comp.value is not None:
        available_notes.append(f"precip {precip_comp.value} mm/h")

    if available_notes:
        text = f"{parts[0]}: " + ", ".join(available_notes) + "."
    else:
        text = f"{parts[0]}: usable environmental measurements are unavailable."

    missing = _build_missing_metrics_list(reading, risk_result)
    if missing:
        text += f" Unavailable/excluded: {', '.join(missing)} (not treated as zero risk)."

    return _truncate(text, config.GEMINI_ACTIVITY_IMPACT_MAX_LEN)


def _build_precautions(
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    activity: str,
    deterministic_decision: str,
) -> tuple[str, ...]:
    items: list[str] = []

    def _add(message: str) -> None:
        bounded = _truncate(message, config.GEMINI_PRECAUTION_MAX_LEN)
        if bounded and bounded not in items and len(items) < config.GEMINI_MAX_PRECAUTIONS:
            items.append(bounded)

    # 1. Decision-aligned baseline precaution
    if deterministic_decision == "DELAY":
        _add("Postpone outdoor activity or move indoors until hazardous conditions improve.")
    elif deterministic_decision == "CAUTION":
        _add("Proceed carefully, shorten duration if needed, and verify local conditions directly.")
    elif deterministic_decision == "INSUFFICIENT_DATA":
        _add("Do not assume conditions are safe; wait for complete, fresh data or check locally.")
    else:
        _add("Conditions appear favorable; continue monitoring updates during your activity.")

    # 2. Override / hazard-specific precautions
    if any(r.startswith("severe_weather_code_") for r in risk_result.override_reasons):
        _add("Severe weather alert active; avoid exposed areas, trees, and open grounds.")
    if any(r.startswith("caution_weather_code_") for r in risk_result.override_reasons):
        _add("Heavy rain/snowfall code reported without interval rate; treat surfaces as hazardous.")
    if "extreme_aqi" in risk_result.override_reasons:
        _add("US AQI is in an extreme range; avoid strenuous outdoor breathing exposure.")
    if reading.weather.visibility_km is not None and reading.weather.visibility_km < 2:
        _add("Low visibility detected; wear bright or reflective gear and slow down.")
    if (
        reading.weather.precipitation_mm is not None
        and reading.weather.precipitation_interval_seconds is None
    ):
        _add("Precipitation interval metadata is missing; watch for wet or slippery ground.")

    # 3. Confidence / simulated ground caveats
    if confidence_result.score is None:
        _add("Air-quality confidence is unavailable; do not treat missing data as safe.")
    elif confidence_result.score < config.MIN_CONFIDENCE_FOR_GO:
        _add("Air-quality data confidence is below threshold; verify current conditions locally.")
    if reading.location.is_simulated_ground:
        _add("GROUND_STALE is a testing/demo record and not a live environmental observation.")

    # 4. Activity-specific supplementary precautions
    norm_activity = activity.strip().lower() if isinstance(activity, str) else "default"
    activity_key = norm_activity if norm_activity in _ACTIVITY_PRECAUTIONS else "default"
    for tip in _ACTIVITY_PRECAUTIONS[activity_key]:
        _add(tip)

    return tuple(items[: config.GEMINI_MAX_PRECAUTIONS])


def _build_timing_advice(
    deterministic_decision: str,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
) -> str:
    if deterministic_decision == "DELAY":
        text = "Delay outdoor activity now and recheck updated readings before going out."
    elif deterministic_decision == "INSUFFICIENT_DATA":
        text = "Wait until complete environmental readings are available before scheduling."
    elif deterministic_decision == "CAUTION":
        if risk_result.is_partial_data or confidence_result.score is None:
            text = "Data is incomplete or confidence is unavailable; check local conditions before starting."
        else:
            text = "Use shorter sessions or less intense timing and recheck fresher updates."
    else:
        text = "Current window aligns with a GO decision; monitor updates if staying out longer."
    return _truncate(text, config.GEMINI_TIMING_ADVICE_MAX_LEN)


def _build_explanation(
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    deterministic_decision: str,
) -> str:
    age = confidence_result.components.freshness.age_minutes
    age_text = f"air-quality age {age} min" if age is not None else "air-quality age unavailable"
    overrides = (
        f" Overrides: {', '.join(risk_result.override_reasons)}."
        if risk_result.override_reasons
        else ""
    )
    partial = (
        f" Risk uses {risk_result.available_weight}% available weight (partial data)."
        if risk_result.is_partial_data and risk_result.score is not None
        else ""
    )
    text = (
        f"Deterministic fallback explanation (AI service unavailable). "
        f"Final decision is {deterministic_decision}. "
        f"Winter Risk: {_format_risk_phrase(risk_result)}.{partial}{overrides} "
        f"Clear Air Window Confidence: {_format_confidence_phrase(confidence_result)}; {age_text}. "
        f"AQI uses US AQI (us_aqi), not CPCB National AQI. "
        f"Note: {_format_station_provenance_phrase(reading)}."
    )
    return _truncate(text, config.GEMINI_EXPLANATION_MAX_LEN)


def _build_keyword_answer(
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    deterministic_decision: str,
    user_question: str | None,
) -> str:
    if not isinstance(user_question, str) or not user_question.strip():
        return ""

    q = user_question.strip().lower()
    aq = reading.air_quality
    weather = reading.weather

    if any(k in q for k in ("aqi", "pm2.5", "pm25", "pm10", "air", "mask", "pollut", "cpcb")):
        pm25 = f"{aq.pm25_ug_m3} {aq.pm_unit}" if aq.pm25_ug_m3 is not None and aq.pm_unit else "unavailable"
        pm10 = f"{aq.pm10_ug_m3} {aq.pm_unit}" if aq.pm10_ug_m3 is not None and aq.pm_unit else "unavailable"
        aqi_txt = f"{aq.aqi} (US AQI / us_aqi)" if aq.aqi is not None and aq.aqi_scale == "us_aqi" else "unavailable"
        text = (
            f"Deterministic summary (AI unavailable): Air quality shows US AQI {aqi_txt}, "
            f"PM2.5 {pm25}, PM10 {pm10}. This is not CPCB National AQI. "
            f"Current decision remains {deterministic_decision}."
        )
    elif any(k in q for k in ("rain", "precip", "umbrella", "wet", "drizzle", "shower", "snow")):
        precip_comp = risk_result.components["precipitation"]
        if precip_comp.available and precip_comp.value is not None:
            text = (
                f"Deterministic summary (AI unavailable): Precipitation rate is "
                f"{precip_comp.value} mm/h (from {weather.precipitation_mm} mm over "
                f"{weather.precipitation_interval_seconds} s). Decision remains {deterministic_decision}."
            )
        elif weather.precipitation_mm is not None and weather.precipitation_interval_seconds is None:
            text = (
                f"Deterministic summary (AI unavailable): Raw precipitation amount is "
                f"{weather.precipitation_mm} mm, but precipitationIntervalSeconds is missing "
                f"so hourly intensity cannot be determined. Decision remains {deterministic_decision}."
            )
        else:
            text = (
                f"Deterministic summary (AI unavailable): Precipitation data is unavailable "
                f"and is not treated as dry/safe. Decision remains {deterministic_decision}."
            )
    elif any(k in q for k in ("fog", "visib", "mist", "haze", "sight")):
        vis_txt = f"{weather.visibility_km} km" if weather.visibility_km is not None else "unavailable"
        code_txt = f", WMO weather code {weather.weather_code}" if weather.weather_code is not None else ""
        text = (
            f"Deterministic summary (AI unavailable): Visibility is {vis_txt}{code_txt}. "
            f"Missing visibility is not assumed clear. Decision remains {deterministic_decision}."
        )
    elif any(k in q for k in ("temp", "cold", "heat", "warm", "wind", "jacket", "chill", "hot")):
        temp_txt = f"{weather.temp_c} C" if weather.temp_c is not None else "unavailable"
        wind_txt = f"{weather.wind_speed_kmh} km/h" if weather.wind_speed_kmh is not None else "unavailable"
        text = (
            f"Deterministic summary (AI unavailable): Temperature is {temp_txt} and "
            f"wind speed is {wind_txt}. Decision remains {deterministic_decision}."
        )
    elif any(k in q for k in ("fresh", "stale", "confidence", "reliab", "station", "age", "source", "old")):
        age = confidence_result.components.freshness.age_minutes
        age_txt = f"{age} min" if age is not None else "unavailable"
        text = (
            f"Deterministic summary (AI unavailable): Clear Air Window Confidence is "
            f"{_format_confidence_phrase(confidence_result)} (air-quality age: {age_txt}). "
            f"Note: {_format_station_provenance_phrase(reading)}."
        )
    elif any(k in q for k in ("go", "safe", "should i", "can i", "delay", "avoid", "outdoor")):
        reason = (
            f" Override(s): {', '.join(risk_result.override_reasons)}."
            if risk_result.override_reasons
            else ""
        )
        text = (
            f"Deterministic summary (AI unavailable): Current decision is {deterministic_decision} "
            f"(Winter Risk: {_format_risk_phrase(risk_result)}; "
            f"Confidence: {_format_confidence_phrase(confidence_result)}).{reason}"
        )
    else:
        text = (
            f"AI Q&A is temporarily unavailable; using deterministic summary only. "
            f"Current decision is {deterministic_decision} "
            f"(Winter Risk: {_format_risk_phrase(risk_result)}; "
            f"Confidence: {_format_confidence_phrase(confidence_result)})."
        )

    return _truncate(text, config.GEMINI_ANSWER_MAX_LEN)


def build_deterministic_fallback_content(
    *,
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    activity: str,
    deterministic_decision: str,
    user_question: str | None = None,
) -> FallbackContent:
    """Build bounded deterministic fallback prose from already-computed results."""
    if deterministic_decision not in _ALLOWED_DECISIONS:
        raise ValueError(f"Unsupported deterministic decision: {deterministic_decision}")

    return FallbackContent(
        summary=_build_summary(
            reading, confidence_result, risk_result, deterministic_decision
        ),
        activity_impact=_build_activity_impact(reading, risk_result, activity),
        precautions=_build_precautions(
            reading, confidence_result, risk_result, activity, deterministic_decision
        ),
        timing_advice=_build_timing_advice(
            deterministic_decision, confidence_result, risk_result
        ),
        explanation=_build_explanation(
            reading, confidence_result, risk_result, deterministic_decision
        ),
        answer_to_user=_build_keyword_answer(
            reading, confidence_result, risk_result, deterministic_decision, user_question
        ),
    )


def _safe_error_code(status: str, raw_code: str | None) -> str:
    if isinstance(raw_code, str) and raw_code.strip():
        cleaned = raw_code.strip()
        if all(ch.isalnum() or ch in {"_", "-"} for ch in cleaned) and len(cleaned) <= 48:
            return cleaned
    return status.upper()


def resolve_ai_response(
    *,
    reading: NormalizedReading,
    confidence_result: ConfidenceResult,
    risk_result: WinterRiskResult,
    activity: str,
    deterministic_decision: str,
    gemini_result: GeminiResult,
    user_question: str | None = None,
) -> ResolvedAIResponse:
    """Resolve the final ``ai`` response object from Gemini or fallback.

    Preserves validated Gemini output on ``status == "ok"`` with valid content;
    otherwise supplies bounded deterministic fallback content with
    ``provider="deterministic_fallback"``, ``fallback_used=True``, and the
    exact failure status preserved.
    """
    if deterministic_decision not in _ALLOWED_DECISIONS:
        raise ValueError(f"Unsupported deterministic decision: {deterministic_decision}")

    if gemini_result.status == "ok" and isinstance(gemini_result.content, GeminiContent):
        content = gemini_result.content
        return ResolvedAIResponse(
            status="ok",
            provider=GEMINI_PROVIDER,
            model=gemini_result.model,
            summary=content.summary,
            activity_impact=content.activity_impact,
            precautions=content.precautions,
            timing_advice=content.timing_advice,
            explanation=content.explanation,
            answer=content.answer_to_user,
            can_override_decision=False,
            fallback_used=False,
            attempts=gemini_result.attempt_count,
            total_duration_ms=gemini_result.total_duration_ms,
            provider_request_id=gemini_result.provider_request_id,
        )

    # Defensive check: status == "ok" with missing or invalid content object.
    if gemini_result.status == "ok":
        effective_status = "invalid_schema"
        error_code = "INVALID_CONTENT"
    else:
        effective_status = gemini_result.status
        error_code = _safe_error_code(effective_status, gemini_result.error_code)

    safe_message = _SAFE_ERROR_MESSAGES.get(
        effective_status,
        "Gemini explanation is unavailable; deterministic fallback supplied.",
    )

    fallback = build_deterministic_fallback_content(
        reading=reading,
        confidence_result=confidence_result,
        risk_result=risk_result,
        activity=activity,
        deterministic_decision=deterministic_decision,
        user_question=user_question,
    )

    return ResolvedAIResponse(
        status=effective_status,
        provider=FALLBACK_PROVIDER,
        model=gemini_result.model,
        summary=fallback.summary,
        activity_impact=fallback.activity_impact,
        precautions=fallback.precautions,
        timing_advice=fallback.timing_advice,
        explanation=fallback.explanation,
        answer=fallback.answer_to_user,
        can_override_decision=False,
        fallback_used=True,
        error_code=error_code,
        error_message=safe_message,
        http_status=gemini_result.http_status,
        attempts=gemini_result.attempt_count,
        total_duration_ms=gemini_result.total_duration_ms,
        provider_request_id=gemini_result.provider_request_id,
    )
