# Backend Release Summary — `AnalyzeActivity` (Module 4.1)

> **For:** Pranesh (`docs/` & Team Lead)
> **From:** Karthikeyan S. (AI Backend, API & Live Deployment Lead — `backend/analyze/`)
> **Date:** 2026-12-19
> **Status:** **Backend Release-Ready & Live in `ap-south-1`**

---

## 1. AWS Architecture

```text
React Frontend (AWS Amplify Hosting — pending)
        │  HTTPS POST (Content-Type: application/json)
        ▼
AWS Lambda Function URL (AuthType: NONE, CORS: AWS-managed)
        │
        ▼
Lambda #2: AnalyzeActivity (Python 3.12, arm64, 256 MB, 25 s)
   ├── Read-only DynamoDB Query (WinterWiseData, PK=groundId, SK=timestamp desc, Limit=1)
   ├── Deterministic Engines (Confidence 60+30+10, Winter Risk 0–100, Decision Orchestrator)
   └── Gemini REST Client (urllib.request, 12 s timeout) + Deterministic Python Fallback
```

- **Separation of ownership:** Mohanraja owns Lambda #1 (`IngestWinterData`) and DynamoDB ingestion; Karthikeyan owns Lambda #2 (`AnalyzeActivity`), Gemini integration, and live API deployment; Akchith owns `frontend/`.
- **Account / Region:** `939385660076` / `ap-south-1` (IAM profile `winterwise-karthi`).
- **Concurrency:** Account limit is `10` concurrent executions (`FunctionCount: 2`). Reserved concurrency is intentionally unset to avoid starving `IngestWinterData`.

## 2. DynamoDB Integration

- **Table:** `WinterWiseData` (`ACTIVE`, `PAY_PER_REQUEST`, `22` items observed)
- **Keys:** Partition key `groundId` (String), sort key `timestamp` (String, ISO-8601 UTC = `fetchedAt`)
- **Access pattern:** Strictly read-only `Query` (`ScanIndexForward=False`, `Limit=1`). No `Scan`, `PutItem`, `UpdateItem`, or `DeleteItem`.
- **Supported grounds:** `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, and `GROUND_STALE` (demo/testing record; never receives unqualified `GO`).
- **Data caveats:**
  - Open-Meteo **gridded model** data (`dataSourceType: "model_based"`). No physical monitoring-station ID, name, or distance exists (`station.available: false`, `station.distanceKm: null`).
  - AQI is **US AQI** (`us_aqi`), **never** CPCB National AQI (`isCpcbNationalAqi: false`).
  - `precipitationIntervalSeconds` is captured live (`900` s observed from `origin/main` commit `779f71b`), enabling exact mm/hour rate conversion without assuming an interval.
  - Ingestion-time snapshot fields (`ageMinutes`, `ingestConfidenceScore`, `ingestConfidenceLabel`, hardcoded `distanceKm`) are ignored by authoritative live scoring.

## 3. Lambda Configuration

| Setting | Value |
| --- | --- |
| Function name | `AnalyzeActivity` |
| Runtime / Architecture | `python3.12` / `arm64` |
| Handler | `lambda_function.lambda_handler` |
| Memory / Timeout | `256 MB` / `25 s` |
| Execution role | `WinterWiseAnalyzeLambdaRole` (read-only DynamoDB `Query` + CloudWatch Logs) |
| State / Update status | `Active` / `Successful` |
| Deployment package | `analyze_activity.zip` (`16` Python files, `48,595` bytes, stdlib + AWS-provided `boto3`) |
| `CodeSha256` (local = deployed) | `8T6AiIDVf4CT3JaWuUnKzTtjrYN47r1bSGmqiyAB0kk=` |
| Environment variable names | `DYNAMODB_TABLE_NAME`, `GEMINI_API_KEY` *(key value never stored in repo or printed)* |

## 4. Gemini Integration

- **Endpoint:** `https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent` (standard-library `urllib.request`, header `x-goog-api-key`)
- **Default model:** `gemini-3.5-flash-lite`
- **Safeguards:** `12 s` timeout, bounded output tokens (`512`) and HTTP response size (`65,536` bytes), strict JSON schema + Python length validation, `userQuestion` isolated in untrusted data section, and **`ai.canOverrideDecision = false`**.
- **Fallback:** On any Gemini error/timeout/missing key/invalid output, Lambda returns `HTTP 200 OK` with identical deterministic scores/decision, `ai.provider: "deterministic_fallback"`, `ai.fallbackUsed: true`, and exact safe `ai.status`.

## 5. Six Activity Risk Profiles (`RISK_ACTIVITY_WEIGHTS`)

All six frontend activity IDs resolve to dedicated weight profiles summing to `100` (no default-profile warning):

| Activity ID | Status | Baseline Mapping | AQI | Temp | Visibility | Wind | Precip | Total |
| --- | --- | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `walking` | Retained | `walking` | 35 | 20 | 20 | 15 | 10 | 100 |
| `cycling` | Retained | `cycling` | 30 | 10 | 30 | 20 | 10 | 100 |
| `travelling` | Provisional | `commuting` | 30 | 10 | 30 | 20 | 10 | 100 |
| `outdoor_sports` | Provisional | `running` | 45 | 20 | 15 | 10 | 10 | 100 |
| `college_commute` | Provisional | `commuting` | 30 | 10 | 30 | 20 | 10 | 100 |
| `outdoor_events` | Provisional | `outdoor_work` | 35 | 25 | 15 | 10 | 15 | 100 |

## 6. Testing & Verification Results

- **Offline unit tests:** `156 passed, 0 failed` (`0.101 s`, Python `unittest`)
- **Compile & diff checks:** `python -m compileall -q .` exit `0`; `git diff --check` exit `0`
- **ZIP & deployment parity:** `16` runtime files verified byte-for-byte against `analyze_activity.zip`; local SHA-256 matches deployed `CodeSha256` exactly
- **Live public API verification:** `16/16` checks passed (all 6 activities, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE`, Gemini chatbot Q&A, `simulateStale` with DynamoDB unchanged, `400` validation errors, `405` on `GET`, allowed/disallowed CORS origins)
- **CloudWatch log audit (2 h window):** `232` events (`75` START / `75` END / `75` REPORT), `0` runtime/import/DynamoDB/Gemini errors, `0` tracebacks/timeouts, `0` secret leaks, max memory `96 MB`, avg duration `551.26 ms` (max `3,601.30 ms`)
- **Automation scripts:** `backend/analyze/scripts/{verify_deployment,verify_live_api,run_all_checks}.ps1`

## 7. Public API Endpoint

- **Function URL:** `https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws/`
- **Method / Content-Type:** `POST` only / `application/json` (`OPTIONS` preflight handled by AWS Function URL CORS)
- **AuthType:** `NONE` *(publicly invokable — **CORS is not authentication**)*
- **Current CORS:** `AllowOrigins: ["http://localhost:5173"]`, `AllowMethods: ["POST"]`, `AllowHeaders: ["content-type"]`, `AllowCredentials: false`, `MaxAge: 600`
- **Contracts & sample:**
  - `backend/analyze/contracts/API_CONTRACT_DRAFT.md`
  - `backend/analyze/contracts/FRONTEND_INTEGRATION_HANDOFF.md`
  - `backend/analyze/contracts/SAMPLE_SUCCESS_RESPONSE.json`

## 8. Remaining Production Tasks

1. **Frontend wiring (Akchith):** Update `src/services/api.js` (remove `GET` and `{ action }` wrapper; parse `errJson?.error?.message`), stop recomputing confidence client-side (`src/utils/confidence.js`), guard unavailable fields (`hourlyForecast`, `feelsLikeC`, `distanceKm`), set `VITE_USE_MOCK_API=false` & `VITE_API_URL`, and add `amplify.yml`.
2. **Hosting & CORS:** Create AWS Amplify Hosting app (requires Amplify IAM/admin access) and add the production `https://*.amplifyapp.com` origin to Lambda Function URL CORS `AllowOrigins`.
3. **Observability & governance (admin):** Set CloudWatch log retention (`7–14 days`) on `/aws/lambda/AnalyzeActivity` (currently never expires) and configure CloudWatch alarms (`cloudwatch:DescribeAlarms` denied for `user/karthi-winterwise`).
4. **Git synchronization:** Approve committing/pushing `feature/module-1-context`, then merge `feature/module-1-context` and `feature/akchithbalaji-frontend` into `main` (which already contains Mohanraja's `779f71b`).
