# `backend/analyze/` — AnalyzeActivity Lambda

> **Owner:** Karthikeyan S. (AI Backend, API & Live Deployment Lead)
> **Status:** Module 1 — Documentation Draft Complete (No Implementation Code Yet)

This directory will contain the **`AnalyzeActivity`** AWS Lambda function for **WinterWise AI × Clear Air Window**. It runs behind a Lambda Function URL and provides:

1. Read-only retrieval of environmental data from DynamoDB (`WinterWiseData`, `ap-south-1`, PK `groundId`, SK `timestamp`, `Query` descending `Limit=1`).
2. Normalization of actual Open-Meteo `gridded-model` items (`model_based`, `visibilityM` → `visibility_km`, `Decimal` → `float`/`int`), ignoring untrusted ingest-time snapshots (`ageMinutes`, `ingestConfidenceScore`, `ingestConfidenceLabel`) and hardcoded `distanceKm`.
3. Deterministic **Clear Air Window Confidence Score (0–100)** evaluation (recommended scope: air-quality reliability via `airQualityValidTime`; no station-distance penalty on model-based data).
4. Deterministic activity-specific **Winter Risk Score** and **Decision** computation.
5. Optional **Google Gemini API** natural-language explanations (via Python standard library `urllib.request`) with full deterministic fallback.
6. Non-destructive `simulateStale` demo support (in-memory offset only; never modifies DynamoDB).

---

## Documentation Index

| Document | Description |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Persistent engineering, security, runtime (Python 3.12), and testing rules for this module |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Component architecture, request flow, Gemini fallback, `simulateStale`, env vars, and testing strategy |
| [contracts/API_CONTRACT_DRAFT.md](contracts/API_CONTRACT_DRAFT.md) | Proposed HTTP `POST` request/response JSON contract and error formats |
| [contracts/DATA_CONTRACT_DRAFT.md](contracts/DATA_CONTRACT_DRAFT.md) | Draft DynamoDB attributes required by `AnalyzeActivity` (unconfirmed items marked **TBD**) |
| [contracts/SCORING_SPEC_DRAFT.md](contracts/SCORING_SPEC_DRAFT.md) | Draft Winter Risk Score, Confidence Score, and Decision specifications (provisional) |

For overall project vision, team ownership, and high-level architecture, see [`../../WINTERWISE_PROJECT_CONTEXT.md`](../../WINTERWISE_PROJECT_CONTEXT.md).

---

## Key Rules at a Glance

- **Runtime:** Python 3.12, standard library + AWS-provided `boto3` only.
- **Single CORS owner:** AWS Lambda Function URL CORS configuration owns CORS headers and `OPTIONS` preflight; Lambda application code does not emit CORS headers.
- **Function URL security:** `AuthType: NONE` is publicly invokable and CORS is **not** authentication. Enforce input validation, bounded Gemini calls, timeouts, safe logging, and usage safeguards.
- **Gemini calls:** `urllib.request` REST calls using `GEMINI_API_KEY` from environment variables.
- **Never commit secrets.**
- **Gemini cannot calculate or override scores or decisions.**
- **Gemini failures must never prevent a deterministic API response.**
- **Strict separation of metrics & timestamps:** AQI ≠ Winter Risk Score ≠ Confidence Score; `null` Confidence (`UNAVAILABLE`) ≠ calculated `0`; keep `fetchedAt`, `validTime`, and `sourceUpdatedAt` distinct with separate weather and air-quality provenance metadata.
- **Strict provenance labeling:** Map `gridded-model` → `model_based`; keep weather & air-quality provenance separate; never use hardcoded `distanceKm` as station distance; never label Open-Meteo `us_aqi` as CPCB National AQI; flag `GROUND_STALE` as simulated/testing.
- **Intended IAM:** `WinterWiseAnalyzeLambdaRole` with read-only `dynamodb:Query` on `WinterWiseData` ARN (`GetItem` only if needed); actual AWS policy unverified by repo inspection.
- **Non-destructive `simulateStale`:** Keeps real `analyzedAt` and original observation timestamps intact; applies an in-memory age offset only and never modifies DynamoDB.
- **Strict scope:** Do not modify `backend/ingest/`, `frontend/`, `docs/`, or root `README.md`.

---

## Current Status & Next Steps

- [x] Repository audit complete.
- [x] Audit of `backend/ingest/lambda_function.py` complete.
- [x] Documentation updated to match actual ingestion schema.
- [ ] Confirm `groundId` request field & activity list with Akchithbalaji K. (`frontend/`).
- [ ] Confirm DynamoDB table key DDL and `WinterWiseAnalyzeLambdaRole` IAM policy in AWS.
- [ ] Finalize scoring weights/thresholds in `SCORING_SPEC_DRAFT.md`.
- [ ] Begin Python 3.12 implementation and `unittest` suite inside `backend/analyze/`.
