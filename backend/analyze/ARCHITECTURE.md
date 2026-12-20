# `AnalyzeActivity` Lambda — Architecture Design

> **Status:** Draft (Module 1 — Documentation Only; No Implementation Yet)
> **Scope:** `backend/analyze/`
> **Runtime Target:** AWS Lambda (Python 3.12, standard library + AWS-provided `boto3`)

---

## 1. Purpose

`AnalyzeActivity` is the read-and-analyze backend Lambda for **WinterWise AI × Clear Air Window**. Exposed behind an **AWS Lambda Function URL**, it accepts user activity-planning requests from the React + Tailwind frontend, retrieves the relevant environmental reading from DynamoDB (read-only), evaluates data reliability and winter activity risk deterministically, enriches the response with an optional Google Gemini explanation, and returns a structured JSON decision payload.

---

## 2. High-Level Request Flow

```text
Frontend (React + Tailwind)
        │
        │  HTTP POST (JSON body)  /  OPTIONS (handled by Function URL CORS)
        ▼
┌─────────────────────────────────────────────────────────────────┐
│             AWS Lambda Function URL (Single CORS Owner)         │
│   Handles OPTIONS preflight & attaches CORS headers             │
│   NOTE: AuthType NONE = publicly invokable (CORS ≠ auth)        │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    AnalyzeActivity Lambda                       │
│                                                                 │
│  1. Handler & HTTP Method Router (POST only; else 405)          │
│        │                                                        │
│        ▼                                                        │
│  2. Input Validator & Request Normalizer                        │
│        │  (invalid/oversized input → 400 structured error)      │
│        ▼                                                        │
│  3. DynamoDB Access Layer (read-only, boto3)                    │
│        │  (missing record → explicit no-data handling)          │
│        ▼                                                        │
│  4. Record Normalizer & simulateStale (in-memory offset only)   │
│        │  (preserves real analyzedAt & original timestamps)     │
│        ├──────────────────────────┐                             │
│        ▼                          ▼                             │
│  5. Confidence Engine       6. Winter Risk Engine               │
│     (Clear Air Window)         (Activity-Specific)              │
│     (pure, deterministic)      (pure, deterministic)            │
│        │                          │                             │
│        └────────────┬─────────────┘                             │
│                     ▼                                           │
│  7. Decision Engine (pure, deterministic)                       │
│     (combines risk + confidence [incl. null] + completeness)    │
│                     │                                           │
│                     ▼                                           │
│  8. Gemini Explanation Service (urllib.request, bounded)        │
│     (read-only context; cannot alter scores/decision)           │
│     │ on timeout / missing key / error / invalid output         │
│     ▼                                                           │
│  9. Deterministic Fallback Explanation Builder                  │
│                     │                                           │
│                     ▼                                           │
│ 10. Response Builder (JSON + Content-Type + status code)        │
│     (NO application-generated CORS headers)                     │
└─────────────────────────────────────────────────────────────────┘
        │
        ▼
HTTP JSON Response (Function URL adds configured CORS headers)
```

---

## 3. Component Breakdown

### 3.1 Function URL vs. Lambda Handler Responsibilities

**AWS Lambda Function URL (Single CORS Owner & Entry Boundary)**
- Owns **all** CORS configuration (`AllowOrigins`, `AllowMethods`, `AllowHeaders`, `MaxAge`).
- Handles browser `OPTIONS` preflight requests automatically before invoking the Lambda.
- Attaches configured `Access-Control-*` response headers to responses.
- **Security note:** With `AuthType: NONE`, the Function URL is **publicly invokable**. **CORS is not authentication** — it only governs browser JavaScript access and does not block direct HTTP clients (`curl`, scripts, etc.).

**Lambda Handler & HTTP Method Router (`backend/analyze/`)**
- Parses AWS Lambda Function URL v2 event format (`requestContext.http.method`, `body`, `isBase64Encoded`, headers).
- Does **not** implement redundant `OPTIONS` preflight handling.
- Does **not** generate `Access-Control-*` response headers (preventing duplicate/conflicting headers).
- Accepts `POST` for analysis requests; rejects unsupported methods reaching the handler with `405 Method Not Allowed`.
- Wraps execution in a top-level exception boundary to guarantee safe JSON error responses without exposing stack traces or secrets.

### 3.2 Input Validator
- Enforces maximum raw request body size (**TBD**) to guard against oversized payloads.
- Parses JSON body safely (handles empty/malformed JSON and base64-encoded bodies).
- Validates required fields (`groundId` — proposed pending frontend confirmation; `activity`) and optional fields (`simulateStale`, `userQuestion`).
- Uses an explicit mapping from user input to supported `groundId` values (`GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE`), since DynamoDB cannot query arbitrary names or coordinates on the `groundId` partition key.
- Enforces type checks, allowed activity values (**TBD**), and string length limits.
- Returns structured validation errors (`400 Bad Request`) with field-level details.

### 3.3 DynamoDB Access Layer (Read-Only)
- Uses `boto3` DynamoDB resource/client configured via environment variables (defaults match confirmed ingest: table `WinterWiseData`, region `ap-south-1`).
- **Query pattern:** `Query` on partition key `groundId` (`S`) with sort key `timestamp` (`S`, equal to `fetchedAt`), `ScanIndexForward=False`, `Limit=1`.
- **Least-privilege IAM (intended):** Role `WinterWiseAnalyzeLambdaRole` with `dynamodb:Query` restricted to the `WinterWiseData` table ARN (add `dynamodb:GetItem` only if actually needed). No write permissions. *(Actual AWS IAM policy is not verified by repository inspection.)*
- Handles missing records, missing attributes, and explicit DynamoDB `NULL` values safely.
- Converts DynamoDB `Decimal` values to standard Python `int`/`float` during normalization.
- Encapsulates table access behind a single repository module so unit tests can mock reads offline.

### 3.4 Record Normalizer & `simulateStale` Behavior
- Maps actual DynamoDB attributes from `backend/ingest/lambda_function.py` into the canonical internal Python structure (see `contracts/DATA_CONTRACT_DRAFT.md`):
  - Maps `dataSourceType: "gridded-model"` → internal `"model_based"`.
  - Keeps **separate** `weather.provenance` and `air_quality.provenance` objects even though DynamoDB currently stores one shared `dataSourceType`.
  - Keeps distinct timestamp concepts: `fetchedAt` (ingestion retrieval time), `weatherValidTime` / `airQualityValidTime` (domain valid times), and `sourceUpdatedAt` (`None` — not provided by ingest). Treats `sourceTimestamp` strictly as `min(weatherValidTime, airQualityValidTime)`, **never** as `sourceUpdatedAt`.
  - Converts `precipitationMm` → `precipitation_mm`, and `visibilityM` → `visibility_km` (`value / 1000.0`, preserving `None` if `null`).
  - Explicitly flags `GROUND_STALE` with `is_simulated_ground = True`.
  - Marks `air_quality.station.available = False` and `distance_km = None`. Preserves hardcoded `distanceKm` only as unverified audit metadata — **never** used in station-distance penalties.
  - Ignores `ageMinutes`, `ingestConfidenceScore`, and `ingestConfidenceLabel` for authoritative live scoring.
  - Marks `is_cpcb_national_aqi = False` for Open-Meteo `us_aqi`.
- **`simulateStale` behavior (critical rules):**
  - `analyzedAt` **always** records the actual UTC time the analysis request runs. It is **never** shifted.
  - Original observation timestamps (`fetchedAt`, `weatherValidTime`, `airQualityValidTime`, `sourceUpdatedAt`) are **preserved unchanged** in the normalized structure and response.
  - When `simulateStale` is `true`, the normalizer computes an **in-memory simulated effective age** by applying a configurable offset (`SIMULATE_STALE_HOURS`, default **TBD**) to derive `effectiveTimestamp` / `effectiveAgeMinutes` solely for the current request's Confidence Engine evaluation.
  - **Scope of aging (TBD):** Clearly indicate in `simulation.agedDomains` whether **both** weather and air-quality timestamps or **only air-quality** are aged for the demo.
  - **Never** modifies, updates, or writes back to DynamoDB.
  - Because current Open-Meteo data is `model_based` with no physical station metadata, `simulateStale` must not fabricate station distance or claim a physical station became stale.

### 3.5 Confidence Engine (Clear Air Window)
- Pure, deterministic Python module that calculates the **authoritative** Confidence Score at request time (never trusts `ingestConfidenceScore`, `ingestConfidenceLabel`, or `ageMinutes`).
- **Recommended scope:** Air-quality data reliability using `airQualityValidTime` (keeping weather validity and weather provenance available separately; final confirmation **TBD**).
- Evaluates data reliability independently from weather/air-quality severity.
- Enforces provenance-aware logic:
  - Applies reading-age and station-distance penalties **only** when physical station metadata is actually present.
  - For current `model_based` (`gridded-model`) Open-Meteo data, applies a separate model-based reliability approach **without** physical station-distance penalties (**thresholds & weights TBD** in `SCORING_SPEC_DRAFT.md`).
  - Distinguishes a **missing/uncomputable Confidence Score (`null`, tier `UNAVAILABLE`)** from a **calculated score of `0` (`VERY_LOW`)**.
- Outputs numeric score (`0–100` or `null` if uncomputable), tier label (**TBD**), contributing factors, and human-readable data-quality warnings.

### 3.6 Winter Risk Engine
- Pure, deterministic Python module.
- Evaluates activity-specific winter risk independently from the Confidence Score.
- Consumes normalized weather fields, valid air-quality metrics, and the selected activity's sensitivity profile (**TBD**).
- Never equates AQI directly with Winter Risk Score and never treats missing fields as "safe" (`0`).
- Outputs numeric score (scale **TBD**, provisionally `0–100`), risk level label (**TBD**), and structured risk factor breakdown.

### 3.7 Decision Engine
- Pure, deterministic Python module.
- Combines **Winter Risk Score**, **Confidence Score**, and **data completeness** into a single actionable decision (e.g., `GO`, `CAUTION`, `DELAY_OR_AVOID`, `INSUFFICIENT_DATA` — exact enum **TBD**).
- Applies safety-first precedence rules (e.g., high risk cannot become `GO` regardless of confidence; very low confidence flags caution/verification even when reported risk appears low).
- Generates deterministic baseline **recommendations** and **precautions** so the API is always useful even without Gemini.

### 3.8 Gemini Explanation Service
- Uses Python 3.12 standard library **`urllib.request`** to call the Google Gemini REST API.
- Reads `GEMINI_API_KEY` from `os.environ` (and configurable model ID, **TBD**, from environment variables).
- Sends a bounded, structured prompt containing **only** the already-computed deterministic decision, scores, risk/confidence factors, weather/air snapshot, provenance label, and optional `userQuestion`.
- Explicitly instructs Gemini **not** to invent pollutant values, **not** to mislabel model data as CPCB National AQI, and **not** to recalculate or contradict scores/decisions.
- Enforces an explicit HTTP request timeout so Lambda execution remains bounded.
- Parses and validates the Gemini response shape before attaching it to the API response.

### 3.9 Deterministic Fallback Handling
If Gemini is skipped, unconfigured, or fails for any reason:
- `GEMINI_API_KEY` missing → `aiStatus: "skipped_no_key"` (or enum **TBD**)
- Timeout / network error → `aiStatus: "fallback_timeout"` / `"fallback_error"`
- HTTP non-200 or malformed response → `aiStatus: "fallback_error"`

In all failure cases:
- The HTTP response still succeeds (`200 OK`) with the full deterministic analysis, decision, scores, recommendations, and precautions.
- Deterministic fallback explanation text is returned in place of AI text.
- No internal exception details or credentials are exposed.

### 3.10 Response Builder
- Assembles the JSON payload conforming to `contracts/API_CONTRACT_DRAFT.md`.
- Ensures clean JSON serialization (no `Decimal` errors, consistent ISO-8601 UTC timestamps).
- Sets `Content-Type: application/json` and HTTP status code only.
- Does **not** emit CORS headers (`Access-Control-*`) — those are owned exclusively by the AWS Lambda Function URL CORS configuration.

---

## 4. Security & Usage Safeguards (Function URL)

Because `AuthType: NONE` makes the Lambda Function URL **publicly invokable**, and **CORS is not authentication**, apply defense-in-depth safeguards:

1. **Strict input validation:** Reject malformed JSON, unknown fields/activities, invalid coordinate ranges, non-boolean `simulateStale`, and oversized bodies or `userQuestion` strings before touching DynamoDB or Gemini.
2. **Bounded Gemini requests:** Enforce strict prompt length limits, `userQuestion` character limits, output token limits (`maxOutputTokens`, **TBD**), and explicit HTTP request timeout (`GEMINI_TIMEOUT_SECONDS`, **TBD**).
3. **Safe logging:** Never log `GEMINI_API_KEY`, request auth headers, raw stack traces returned to clients, or unbounded untrusted request bodies.
4. **Usage & cost controls (AWS-side, TBD):** Configure Lambda reserved concurrency (**TBD**), memory/timeout caps, and billing/quota alerts so public traffic cannot cause runaway Gemini or Lambda usage.
5. **Single CORS owner:** Restrict Function URL `AllowOrigins` to approved local dev and Amplify Hosting origins only (**TBD**), while understanding that non-browser clients bypass CORS.

---

## 5. Planned Environment Variables (Names Only — No Secrets)

| Variable | Purpose | Required | Notes |
| --- | --- | --- | --- |
| `DYNAMODB_TABLE_NAME` | Target DynamoDB table name | Yes (default: `WinterWiseData`) | Confirmed in `backend/ingest/lambda_function.py` |
| `AWS_REGION` | AWS region | Standard Lambda env (`ap-south-1`) | Confirmed in `backend/ingest/lambda_function.py` |
| `GEMINI_API_KEY` | Google Gemini API key | Optional (fallback if missing) | Secret — store only in Lambda env vars / Secrets Manager; never commit |
| `GEMINI_MODEL` | Target Gemini model ID | Optional (default **TBD**) | Allows model updates without code changes |
| `GEMINI_TIMEOUT_SECONDS` | HTTP timeout for Gemini call | Optional | Keeps latency bounded |
| `GEMINI_MAX_OUTPUT_TOKENS` | Max Gemini output tokens | Optional | Keeps response bounded (**TBD**) |
| `MAX_REQUEST_BODY_BYTES` | Request payload size guard | Optional | Default **TBD** |
| `SIMULATE_STALE_HOURS` | In-memory age offset used by `simulateStale` | Optional | Default **TBD** |

> Note: `CORS_ALLOWED_ORIGINS` is **not** a Lambda runtime environment variable because CORS is owned exclusively by AWS Lambda Function URL CORS configuration.

---

## 6. Testing Strategy

All modules inside `backend/analyze/` are designed for offline unit testing using Python's built-in `unittest` framework:

- **No live network or AWS calls in unit tests.** Mock DynamoDB reads and `urllib.request.urlopen` calls.
- **Handler & routing tests:** Verify `POST` succeeds, non-`POST` methods reaching the handler return `405`, and Lambda responses do **not** emit `Access-Control-*` CORS headers (no redundant `OPTIONS` handler inside Lambda).
- **Pure calculation tests:** Exhaustive boundary, missing-field, `null` vs. `0` confidence, and separate weather/air-quality provenance tests for Confidence Engine, Winter Risk Engine, and Decision Engine.
- **Non-mutation & timestamp tests:** Verify `simulateStale=True` keeps `analyzedAt` at the actual request time, preserves original timestamps unchanged, computes effective age via in-memory offset, never mutates the original fixture dictionary, and never calls any write method on the DynamoDB layer.
- **Fallback tests:** Verify Gemini missing-key, timeout, HTTP 500, HTTP 429, and invalid-JSON paths all return `200 OK` with deterministic scores/decisions intact.
- **Validation & security tests:** Malformed JSON, oversized request body / `userQuestion`, unsupported activity, invalid coordinates, and verification that error responses do not expose tracebacks or secrets.
- **Fixture alignment:** Once `docs/` publishes sample test scenarios, mirror representative fresh, stale, distant, and model-based fixtures in unit tests.
