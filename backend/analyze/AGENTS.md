# AGENTS.md — Persistent Instructions for `backend/analyze/`

These rules govern **all** future work performed inside `backend/analyze/` for the **AnalyzeActivity** AWS Lambda module. Follow them strictly in every task and session.

---

## 1. Scope & Boundary Rules

- Work **only** inside `backend/analyze/`.
- Do **not** modify `backend/ingest/`, `frontend/`, `docs/`, or root `README.md` without explicit user permission.
- Do **not** install third-party packages or add unnecessary external dependencies.
- Do **not** create, modify, or deploy AWS resources (Lambda, IAM, DynamoDB, Function URL, Amplify, EventBridge) without explicit approval.
- Do **not** run `git commit` or `git push` without explicit approval.
- Keep documentation-first discipline: do not write implementation code until the user approves the design/documentation.

---

## 2. Runtime & Technology Constraints

- **Language / Runtime:** Python **3.12**.
- **Allowed dependencies:** Python 3.12 **standard library** and AWS Lambda-provided **`boto3`** / **`botocore`**.
- **Gemini HTTP client:** Use **`urllib.request`** (standard library) for Google Gemini REST API requests. Do not add `requests`, `httpx`, `google-genai`, or other third-party HTTP/SDK packages unless explicitly approved.
- **No packaging bloat:** Keep the module directly deployable as a lightweight Lambda zip artifact.

---

## 3. Security & Secrets Rules

- **Never** hardcode, commit, print, log, or include API keys, bearer tokens, or AWS credentials in code, tests, docs, or example payloads.
- Read `GEMINI_API_KEY` exclusively from `os.environ` at runtime inside the Gemini client layer.
- Redact or omit query parameters / headers containing credentials if logging HTTP errors (note: prefer header-based key passing `x-goog-api-key` over URL query string where supported, and never log request headers).
- **Public Function URL awareness:** `AuthType: NONE` makes the Lambda Function URL **publicly invokable**. **CORS is not authentication** and must not be treated as an access control.
- **Usage & abuse safeguards:** Enforce payload size limits, strict input validation, bounded `userQuestion` length, bounded Gemini prompt/output size, explicit Gemini HTTP timeouts, safe non-leaking logging (never log secrets or raw untrusted payloads blindly), and document AWS-side concurrency/throttling/billing-alert safeguards (**exact thresholds TBD**).
- Validate and bound user-supplied strings (e.g., `location`, `activity`, `userQuestion`) before using them in queries or Gemini prompts to avoid injection and oversized requests.
- **Intended IAM policy (least privilege):** `dynamodb:Query` on the `WinterWiseData` table ARN (`ap-south-1`), plus `dynamodb:GetItem` only if actually needed. No write permissions. Intended role name: `WinterWiseAnalyzeLambdaRole` (actual AWS IAM policy is **not verified** by repository inspection).
- Return safe, structured error messages to clients — never leak raw stack traces, IAM details, internal ARNs, or environment variables.

---

## 4. Architectural & Correctness Rules

- **Deterministic calculations only:** Both **Winter Risk Score** and **Confidence Score** (and the derived **Decision**) must be computed by pure, deterministic Python functions.
- **Gemini is explanation-only:** Google Gemini must **never** calculate, modify, or override numeric scores, confidence tiers, risk levels, or safety decisions. It may only explain and contextualize the already-computed deterministic outputs and answer optional `userQuestion` inputs grounded in those facts.
- **Graceful deterministic fallback:** Any Gemini failure (missing `GEMINI_API_KEY`, network error, HTTP 4xx/5xx, timeout, malformed JSON) must **not** crash or fail the request. Return the complete deterministic analysis with a structured fallback explanation and accurate `aiStatus`.
- **Distinct metrics & provenance:**
  - Keep **AQI**, **Winter Risk Score**, and **Confidence Score** strictly separate in code, types, and API responses.
  - Map actual DynamoDB `dataSourceType: "gridded-model"` to internal canonical `"model_based"`.
  - Keep weather and air-quality provenance separate in the internal Python model even though DynamoDB currently stores one shared `dataSourceType`.
  - Never treat ingestion `distanceKm` as physical monitoring-station distance, and never apply station-distance penalties when actual station metadata is unavailable.
  - Never trust ingestion-time snapshots (`ageMinutes`, `ingestConfidenceScore`, `ingestConfidenceLabel`) for authoritative live confidence calculation.
  - Never label Open-Meteo `us_aqi` as **CPCB National AQI**.
  - Explicitly mark `GROUND_STALE` as a simulated/testing ground (never treat it as a real live location).
  - Use explicit mapping from user input to `groundId` (`GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE`).
  - Handle `Decimal` → `float`/`int`, missing attributes, explicit `NULL` values, `precipitationMm` → `precipitation_mm`, and `visibilityM` → `visibility_km` (`/ 1000.0`, preserving `null`).
- **Provisional rules:** Treat all unconfirmed thresholds, weights, and schema fields as provisional/configurable constants — never bury magic numbers inside handler logic.
- **Non-destructive `simulateStale`:** `simulateStale` must only apply an in-memory age offset for the current request. `analyzedAt` must always represent the actual request time, original observation timestamps must be preserved unchanged, and DynamoDB must **never** be modified.
- **Single CORS owner:** AWS Lambda Function URL CORS configuration is the sole owner of CORS headers and `OPTIONS` preflight handling. Do **not** generate CORS headers or redundant `OPTIONS` handling inside Lambda application code.
- **Timestamp precision:** Keep `fetchedAt`, `validTime` (`weatherValidTime` / `airQualityValidTime`), and `sourceUpdatedAt` distinct for both weather and air-quality data. Never treat `fetchedAt` as source valid time, and never treat `sourceTimestamp` (`min(weatherValidTime, airQualityValidTime)`) as `sourceUpdatedAt`.

---

## 5. Error Handling & Validation

- Validate every incoming HTTP `POST` request body (malformed JSON, missing/invalid fields, unsupported activity, out-of-range coordinates, overly long `userQuestion`, non-boolean `simulateStale`).
- Handle missing DynamoDB records, partial attributes, `Decimal` serialization, and invalid timestamps cleanly without unhandled exceptions.
- Include explicit timeouts on external Gemini HTTP calls so the Lambda remains responsive and within its configured execution timeout.

---

## 6. Testing Standards

- Write **unit tests** (using Python standard library `unittest`) for every independent module:
  - Input validation & request parsing
  - DynamoDB item normalization & `simulateStale` non-mutating behavior
  - Confidence Score engine (fresh station, stale station, distant station, model-based data, missing metadata)
  - Winter Risk Score engine (across activities, missing weather/air fields, edge values)
  - Decision engine (combinations of risk, confidence, and missing data)
  - Gemini client & deterministic fallback (mocked HTTP responses, timeouts, missing API key, malformed responses)
  - Response builder & JSON serialization (including `Decimal` handling and verifying Lambda does **not** emit duplicate CORS headers)
- Tests must **not** make live AWS calls or live Gemini API calls.

---

## 7. Code Organization Expectations (for future implementation phase)

Keep concerns cleanly separated inside `backend/analyze/` so calculation modules are pure, readable, and independently testable:
- Entry point / Lambda handler & HTTP method routing (no application-level CORS headers or redundant `OPTIONS` handler)
- Request validator
- DynamoDB repository (read-only) & normalizer
- Confidence engine (pure)
- Winter Risk engine (pure)
- Decision engine (pure)
- Gemini explanation client + prompt builder + deterministic fallback
- Response builder
- Unit tests (`tests/`)
