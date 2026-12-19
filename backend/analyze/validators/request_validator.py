"""Input parsing and validation for AnalyzeActivity HTTP POST requests.

Uses Python standard library only. Does not finalize an activity enum because
frontend confirmation is still pending.
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
import json
from typing import Any

import config


class ValidationError(Exception):
    """Structured error raised when an incoming API request is invalid."""

    def __init__(
        self,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details if details is not None else []


@dataclass(frozen=True)
class ValidatedRequest:
    """Normalized, validated input payload for AnalyzeActivity."""

    ground_id: str
    activity: str
    simulate_stale: bool
    user_question: str | None
    is_simulated_ground: bool


def _decode_raw_body(event: dict[str, Any], max_body_bytes: int) -> bytes:
    """Extract and size-check the raw UTF-8 request body from a Lambda event."""
    raw_body = event.get("body")
    if raw_body is None:
        raise ValidationError(
            code="INVALID_JSON",
            message="Request body is required and must be valid JSON.",
        )
    if not isinstance(raw_body, str):
        raise ValidationError(
            code="INVALID_JSON",
            message="Request body must be a JSON string.",
        )
    if not raw_body.strip():
        raise ValidationError(
            code="INVALID_JSON",
            message="Request body cannot be empty.",
        )

    is_base64 = bool(event.get("isBase64Encoded", False))
    if is_base64:
        try:
            body_bytes = base64.b64decode(raw_body, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValidationError(
                code="INVALID_JSON",
                message="Request body contains invalid base64 encoding.",
            ) from exc
    else:
        body_bytes = raw_body.encode("utf-8")

    if len(body_bytes) > max_body_bytes:
        raise ValidationError(
            code="INVALID_REQUEST",
            message=f"Request body exceeds the maximum allowed size of {max_body_bytes} bytes.",
        )

    return body_bytes


def parse_json_body(
    event: dict[str, Any],
    max_body_bytes: int = config.MAX_REQUEST_BODY_BYTES,
) -> dict[str, Any]:
    """Parse a Lambda Function URL event body into a JSON object dict."""
    if not isinstance(event, dict):
        raise ValidationError(
            code="INVALID_JSON",
            message="Invalid request event format.",
        )

    body_bytes = _decode_raw_body(event, max_body_bytes)

    try:
        decoded_text = body_bytes.decode("utf-8")
        payload = json.loads(decoded_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError(
            code="INVALID_JSON",
            message="Request body must be valid UTF-8 JSON.",
        ) from exc

    if not isinstance(payload, dict):
        raise ValidationError(
            code="INVALID_REQUEST",
            message="Request body must be a JSON object.",
        )

    return payload


def _validate_ground_id(
    value: Any,
    supported_ground_ids: frozenset[str],
    max_length: int,
    errors: list[dict[str, str]],
) -> str | None:
    """Validate required groundId against supported identifiers."""
    if value is None:
        errors.append({"field": "groundId", "issue": "Field is required."})
        return None
    if not isinstance(value, str):
        errors.append({"field": "groundId", "issue": "Must be a string."})
        return None

    normalized = value.strip().upper()
    if not normalized:
        errors.append({"field": "groundId", "issue": "Must be a non-empty string."})
        return None
    if len(normalized) > max_length:
        errors.append(
            {
                "field": "groundId",
                "issue": f"Must not exceed {max_length} characters.",
            }
        )
        return None
    if normalized not in supported_ground_ids:
        supported_list = ", ".join(sorted(supported_ground_ids))
        errors.append(
            {
                "field": "groundId",
                "issue": f"Unsupported groundId. Supported values: {supported_list}.",
            }
        )
        return None

    return normalized


def _validate_activity(
    value: Any,
    max_length: int,
    errors: list[dict[str, str]],
) -> str | None:
    """Validate required activity as a non-empty string (enum pending confirmation)."""
    if value is None:
        errors.append({"field": "activity", "issue": "Field is required."})
        return None
    if not isinstance(value, str):
        errors.append({"field": "activity", "issue": "Must be a string."})
        return None

    normalized = value.strip().lower()
    if not normalized:
        errors.append({"field": "activity", "issue": "Must be a non-empty string."})
        return None
    if len(normalized) > max_length:
        errors.append(
            {
                "field": "activity",
                "issue": f"Must not exceed {max_length} characters.",
            }
        )
        return None

    return normalized


def _validate_simulate_stale(
    payload: dict[str, Any],
    errors: list[dict[str, str]],
) -> bool:
    """Validate optional boolean simulateStale flag (defaults to False)."""
    if "simulateStale" not in payload:
        return False

    value = payload["simulateStale"]
    if not isinstance(value, bool):
        errors.append({"field": "simulateStale", "issue": "Must be a boolean."})
        return False

    return value


def _validate_user_question(
    payload: dict[str, Any],
    max_length: int,
    errors: list[dict[str, str]],
) -> str | None:
    """Validate optional userQuestion string with a configurable length limit."""
    if "userQuestion" not in payload or payload["userQuestion"] is None:
        return None

    value = payload["userQuestion"]
    if not isinstance(value, str):
        errors.append({"field": "userQuestion", "issue": "Must be a string."})
        return None

    normalized = value.strip()
    if not normalized:
        return None
    if len(normalized) > max_length:
        errors.append(
            {
                "field": "userQuestion",
                "issue": f"Must not exceed {max_length} characters.",
            }
        )
        return None

    return normalized


def validate_analyze_request(
    payload: dict[str, Any],
    supported_ground_ids: frozenset[str] = config.SUPPORTED_GROUND_IDS,
    simulated_ground_ids: frozenset[str] = config.SIMULATED_GROUND_IDS,
    max_ground_id_length: int = config.MAX_GROUND_ID_LENGTH,
    max_activity_length: int = config.MAX_ACTIVITY_LENGTH,
    max_user_question_length: int = config.MAX_USER_QUESTION_LENGTH,
) -> ValidatedRequest:
    """Validate and normalize a decoded JSON request payload."""
    if not isinstance(payload, dict):
        raise ValidationError(
            code="INVALID_REQUEST",
            message="Request body must be a JSON object.",
        )

    errors: list[dict[str, str]] = []

    ground_id = _validate_ground_id(
        payload.get("groundId"),
        supported_ground_ids=supported_ground_ids,
        max_length=max_ground_id_length,
        errors=errors,
    )
    activity = _validate_activity(
        payload.get("activity"),
        max_length=max_activity_length,
        errors=errors,
    )
    simulate_stale = _validate_simulate_stale(payload, errors=errors)
    user_question = _validate_user_question(
        payload,
        max_length=max_user_question_length,
        errors=errors,
    )

    if errors:
        raise ValidationError(
            code="INVALID_REQUEST",
            message="Request validation failed.",
            details=errors,
        )

    assert ground_id is not None and activity is not None

    return ValidatedRequest(
        ground_id=ground_id,
        activity=activity,
        simulate_stale=simulate_stale,
        user_question=user_question,
        is_simulated_ground=ground_id in simulated_ground_ids,
    )
