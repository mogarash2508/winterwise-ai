"""External explanation and deterministic fallback services for AnalyzeActivity."""

from services.fallback_service import (
    FALLBACK_PROVIDER,
    FallbackContent,
    ResolvedAIResponse,
    build_deterministic_fallback_content,
    resolve_ai_response,
)
from services.gemini_client import (
    GEMINI_PROVIDER,
    GEMINI_RESPONSE_JSON_SCHEMA,
    GeminiContent,
    GeminiResult,
    build_gemini_context,
    build_gemini_endpoint_url,
    build_gemini_request_body,
    generate_gemini_explanation,
    validate_gemini_content_json,
)

__all__ = [
    "FALLBACK_PROVIDER",
    "GEMINI_PROVIDER",
    "GEMINI_RESPONSE_JSON_SCHEMA",
    "FallbackContent",
    "GeminiContent",
    "GeminiResult",
    "ResolvedAIResponse",
    "build_deterministic_fallback_content",
    "build_gemini_context",
    "build_gemini_endpoint_url",
    "build_gemini_request_body",
    "generate_gemini_explanation",
    "resolve_ai_response",
    "validate_gemini_content_json",
]
