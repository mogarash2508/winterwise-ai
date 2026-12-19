"""Deterministic Decision Orchestrator (Module 2.9).

Combines already-computed ``WinterRiskResult``, ``ConfidenceResult``, data
availability, severe/extreme overrides, and simulated-ground status into the
single authoritative outdoor activity decision:

    GO | CAUTION | DELAY | INSUFFICIENT_DATA

Precedence (highest to lowest):
1. Severe weather or extreme hazard overrides -> DELAY
2. Insufficient risk data -> INSUFFICIENT_DATA (except WMO 65/75 CAUTION floor)
3. HIGH risk -> DELAY
4. MODERATE risk -> CAUTION
5. LOW risk with confidence unavailable or < MIN_CONFIDENCE_FOR_GO (40) -> CAUTION
6. LOW risk with partial risk data -> CAUTION
7. LOW risk on GROUND_STALE (simulated test ground) -> CAUTION
8. Otherwise -> GO

Note: confidence == 40 may permit GO if all other conditions are satisfied.
Gemini must never modify or override this result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import config
from engine.confidence_engine import ConfidenceResult
from engine.risk_engine import WinterRiskResult
from normalizers.reading_normalizer import NormalizedReading


_DECISION_LABELS: dict[str, str] = {
    "GO": "Safe to Proceed",
    "CAUTION": "Proceed with Caution",
    "DELAY": "Delay Outdoor Activity",
    "INSUFFICIENT_DATA": "Insufficient Data",
}

_ACTIVITY_RECOMMENDATIONS: dict[str, str] = {
    "walking": "Choose comfortable layered clothing and well-lit walking routes.",
    "running": "Pace your run according to breathing comfort and stay hydrated.",
    "jogging": "Pace your jog according to breathing comfort and stay hydrated.",
    "cycling": "Use visible lights and stay alert for crosswinds and damp road edges.",
    "commuting": "Allow extra transit buffer time if weather or visibility changes.",
    "kids_play": "Supervise children closely and schedule periodic indoor breaks.",
    "elderly_walk": "Prefer flat, sheltered routes and keep outdoor sessions short.",
    "outdoor_work": "Plan hydration and recovery breaks suited to exposure duration.",
    "default": "Adjust outdoor duration and gear based on current conditions.",
}


@dataclass(frozen=True)
class FinalDecisionResult:
    """Immutable final deterministic decision and baseline guidance."""

    status: str
    label: str
    summary: str
    reasons: tuple[str, ...]
    recommendations: tuple[str, ...]
    precautions: tuple[str, ...]
    determined_by: str = "deterministic_engine"

    def to_dict(self) -> dict[str, Any]:
        """Return API-contract-aligned ``decision`` dictionary."""
        return {
            "status": self.status,
            "label": self.label,
            "summary": self.summary,
            "determinedBy": self.determined_by,
            "reasons": list(self.reasons),
        }


def _build_deterministic_recommendations(
    status: str,
    activity: str,
    reasons: tuple[str, ...],
) -> tuple[str, ...]:
    recs: list[str] = []
    if status == "DELAY":
        recs.append("Postpone outdoor activity or move indoors until conditions improve.")
        recs.append("Monitor updated readings before rescheduling.")
    elif status == "INSUFFICIENT_DATA":
        recs.append("Wait for complete environmental measurements before deciding.")
        recs.append("Verify local weather and air-quality conditions directly.")
    elif status == "CAUTION":
        recs.append("Proceed only with added caution, shorter duration, or lower intensity.")
        if "simulated_test_ground" in reasons:
            recs.append("Select a live ground (GROUND_EAST, GROUND_WEST, or GROUND_CITY) for real planning.")
        elif "confidence_below_go_threshold" in reasons or "confidence_unavailable" in reasons:
            recs.append("Confirm current air-quality conditions locally before strenuous exertion.")
    else:
        recs.append("Current deterministic assessment supports proceeding with your planned activity.")

    act_key = activity.strip().lower() if isinstance(activity, str) else "default"
    recs.append(_ACTIVITY_RECOMMENDATIONS.get(act_key, _ACTIVITY_RECOMMENDATIONS["default"]))
    return tuple(recs)


def _build_deterministic_precautions(
    status: str,
    reading: NormalizedReading,
    risk_result: WinterRiskResult,
    confidence_result: ConfidenceResult,
    reasons: tuple[str, ...],
) -> tuple[str, ...]:
    precautions: list[str] = []

    if status == "DELAY":
        precautions.append("Avoid prolonged or strenuous outdoor exposure.")
    if any(r.startswith("severe_weather_code_") for r in risk_result.override_reasons):
        precautions.append("Stay clear of exposed open grounds, tall trees, and flooded paths.")
    if any(r.startswith("caution_weather_code_") for r in risk_result.override_reasons):
        precautions.append("Heavy rain or snowfall reported without interval rate; expect hazardous surfaces.")
    if "extreme_aqi" in risk_result.override_reasons:
        precautions.append("Minimize outdoor inhalation during elevated US AQI conditions.")
    if reading.weather.visibility_km is not None and reading.weather.visibility_km < 2:
        precautions.append("Use reflective clothing or lights in low visibility.")
    if "partial_risk_data" in reasons:
        precautions.append("Some weather or air-quality inputs are missing and are not assumed safe.")
    if "confidence_unavailable" in reasons or "confidence_below_go_threshold" in reasons:
        precautions.append("Air-quality reliability is limited or unavailable; verify conditions locally.")
    if reading.location.is_simulated_ground:
        precautions.append("GROUND_STALE is a testing/demo record, not a live location observation.")
    if not precautions:
        precautions.append("Monitor weather and air-quality updates if staying outdoors longer.")

    return tuple(precautions)


def _build_summary(
    status: str,
    risk_result: WinterRiskResult,
    confidence_result: ConfidenceResult,
    reasons: tuple[str, ...],
) -> str:
    risk_text = (
        f"Winter Risk {risk_result.score}/100 ({risk_result.level})"
        if risk_result.score is not None
        else "Winter Risk UNKNOWN"
    )
    conf_text = (
        f"Confidence {confidence_result.score}/100 ({confidence_result.tier})"
        if confidence_result.score is not None
        else "Confidence UNAVAILABLE"
    )
    if status == "GO":
        return f"Conditions support GO: {risk_text}, {conf_text}, complete data, no overrides."
    reason_text = ", ".join(reasons) if reasons else "precautionary rule"
    return f"Decision is {status} ({reason_text}): {risk_text}, {conf_text}."


def orchestrate_decision(
    *,
    risk_result: WinterRiskResult,
    confidence_result: ConfidenceResult,
    reading: NormalizedReading,
    min_confidence_for_go: int = config.MIN_CONFIDENCE_FOR_GO,
) -> FinalDecisionResult:
    """Combine risk, confidence, completeness, and overrides deterministically."""
    if isinstance(min_confidence_for_go, bool) or not isinstance(
        min_confidence_for_go, int
    ):
        raise ValueError("min_confidence_for_go must be an integer.")
    if not (0 <= min_confidence_for_go <= 100):
        raise ValueError("min_confidence_for_go must be between 0 and 100.")

    delay_overrides = tuple(
        r
        for r in risk_result.override_reasons
        if r.startswith("severe_weather_code_") or r.startswith("extreme_")
    )
    caution_overrides = tuple(
        r
        for r in risk_result.override_reasons
        if r.startswith("caution_weather_code_")
    )

    reasons: list[str] = []

    # 1. Severe weather and extreme hazard overrides -> DELAY
    if delay_overrides:
        status = "DELAY"
        reasons.extend(delay_overrides)
    # 2. Insufficient risk data -> INSUFFICIENT_DATA (except WMO 65/75 CAUTION floor)
    elif risk_result.score is None or risk_result.level == "UNKNOWN":
        if caution_overrides:
            status = "CAUTION"
            reasons.extend(caution_overrides)
            reasons.append("insufficient_risk_data")
        else:
            status = "INSUFFICIENT_DATA"
            reasons.append("insufficient_risk_data")
    # 3. HIGH risk -> DELAY
    elif risk_result.level == "HIGH":
        status = "DELAY"
        reasons.append("high_winter_risk")
    # 4. MODERATE risk -> CAUTION
    elif risk_result.level == "MODERATE":
        status = "CAUTION"
        reasons.append("moderate_winter_risk")
        if caution_overrides:
            reasons.extend(caution_overrides)
        if confidence_result.score is None:
            reasons.append("confidence_unavailable")
        elif confidence_result.score < min_confidence_for_go:
            reasons.append("confidence_below_go_threshold")
        if risk_result.is_partial_data:
            reasons.append("partial_risk_data")
        if reading.location.is_simulated_ground:
            reasons.append("simulated_test_ground")
    # 5-7. LOW risk downgrade checks -> CAUTION
    else:
        if confidence_result.score is None:
            reasons.append("confidence_unavailable")
        elif confidence_result.score < min_confidence_for_go:
            reasons.append("confidence_below_go_threshold")
        if caution_overrides:
            reasons.extend(caution_overrides)
        if risk_result.is_partial_data:
            reasons.append("partial_risk_data")
        if reading.location.is_simulated_ground:
            reasons.append("simulated_test_ground")

        if reasons:
            status = "CAUTION"
        else:
            status = "GO"
            reasons.append("low_risk_verified_complete")

    reason_tuple = tuple(dict.fromkeys(reasons))
    recommendations = _build_deterministic_recommendations(
        status, risk_result.activity, reason_tuple
    )
    precautions = _build_deterministic_precautions(
        status, reading, risk_result, confidence_result, reason_tuple
    )
    summary = _build_summary(status, risk_result, confidence_result, reason_tuple)

    return FinalDecisionResult(
        status=status,
        label=_DECISION_LABELS[status],
        summary=summary,
        reasons=reason_tuple,
        recommendations=recommendations,
        precautions=precautions,
        determined_by="deterministic_engine",
    )
