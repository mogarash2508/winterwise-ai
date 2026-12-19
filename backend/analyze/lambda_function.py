"""AWS Lambda entrypoint for AnalyzeActivity (Module 2.1 & 2.2).

Scope of current milestone:
- HTTP method routing (POST only; CORS & OPTIONS owned by Function URL)
- Request parsing and structured validation
- Safe error responses with no Python traceback exposure

Downstream modules (DynamoDB repository, normalization, scoring engines, and
Gemini explanation service) are intentionally not implemented yet.
"""

from __future__ import annotations

import json
from typing import Any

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


def lambda_handler(event: dict[str, Any] | None, context: Any = None) -> dict[str, Any]:
    """Handle incoming HTTP requests for AnalyzeActivity."""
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

        return _json_response(
            501,
            {
                "status": "NOT_IMPLEMENTED",
                "message": (
                    "Request validation succeeded, but analysis pipeline modules "
                    "(DynamoDB, scoring, Gemini) are not yet implemented."
                ),
                "requestId": request_id,
                "validatedRequest": {
                    "groundId": validated.ground_id,
                    "activity": validated.activity,
                    "simulateStale": validated.simulate_stale,
                    "userQuestion": validated.user_question,
                    "isSimulatedGround": validated.is_simulated_ground,
                },
            },
        )
    except ValidationError as exc:
        return _error_response(
            status_code=400,
            code=exc.code,
            message=exc.message,
            request_id=request_id,
            details=exc.details,
        )
    except Exception:
        return _error_response(
            status_code=500,
            code="INTERNAL_ERROR",
            message="An unexpected internal error occurred.",
            request_id=request_id,
        )
