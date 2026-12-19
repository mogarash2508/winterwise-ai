# API Contract Draft — `AnalyzeActivity`

> **Status:** **DRAFT** — Pending confirmation from Frontend (`Akchithbalaji K.`) and Team Lead (`Mohanraja S.`).
> **Endpoint:** AWS Lambda Function URL (**exact URL TBD after deployment**)
> **Methods:** `POST` (analyze activity); `OPTIONS` preflight is handled solely by AWS Lambda Function URL CORS configuration
> **Content-Type:** `application/json`

> **Important:** All field names, enum values, coordinate rules, and CORS origins in this document are **proposed** until jointly approved by backend and frontend owners.

---

## 1. Request Format (`POST`)

### Headers
- `Content-Type: application/json`

### Request Body Schema

```json
{
  "groundId": "GROUND_EAST",
  "activity": "string (allowed enum TBD)",
  "simulateStale": false,
  "userQuestion": "string (optional)"
}
```

### Field Definitions

| Field | Type | Required | Description & Validation Rules |
| --- | --- | --- | --- |
| `groundId` | `string` | Yes | **Proposed change (pending frontend confirmation):** replaces ambiguous `location` field. Supported values from `backend/ingest/lambda_function.py`: `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE` (`GROUND_STALE` is a testing/demo record, not a live location). Explicit mapping from user input to `groundId` is required because DynamoDB cannot query arbitrary names or coordinates on the `groundId` partition key. |
| `activity` | `string` | Yes | Selected outdoor winter activity. Candidate enum (**TBD** with frontend): e.g., `walking`, `running`, `cycling`, `commuting`, `outdoor_work`, `kids_play`, `trekking`. Case-normalized server-side. |
| `simulateStale` | `boolean` | No (default: `false`) | Demo flag. When `true`, computes simulated effective age using an in-memory offset for the current request only. `analyzedAt` stays at the real request time, original timestamps are preserved, and DynamoDB is **never** modified. |
| `userQuestion` | `string` | No (default: `null`) | Optional follow-up question passed to Gemini for grounded explanation (e.g., `"Should I wear an N95 mask?"`). Max length **TBD** (proposed: `300` chars). |

### Example Request

```json
{
  "groundId": "GROUND_EAST",
  "activity": "running",
  "simulateStale": false,
  "userQuestion": "Is early morning better or should I shift indoors?"
}
```

---

## 2. Success Response (`200 OK`)

> All numeric values below are **illustrative placeholders**, not live data or finalized thresholds.

```json
{
  "requestId": "req-example-001",
  "analyzedAt": "2026-12-19T00:00:00Z",
  "location": {
    "groundId": "GROUND_EAST",
    "groundName": "East Hostel Ground",
    "isSimulatedGround": false,
    "coordinates": {
      "lat": 9.8821,
      "lon": 78.0815
    }
  },
  "activity": "running",
  "simulation": {
    "simulateStale": false,
    "simulatedAgeOffsetMinutes": null,
    "agedDomains": [],
    "note": null
  },
  "decision": {
    "status": "CAUTION",
    "label": "Proceed with Caution",
    "summary": "Deterministic summary explaining the combined risk and confidence outcome.",
    "determinedBy": "deterministic_engine"
  },
  "scores": {
    "winterRisk": {
      "value": 58,
      "scale": "0-100",
      "level": "MODERATE",
      "factors": [
        {
          "name": "temperature_chill",
          "impact": "moderate",
          "detail": "Illustrative factor breakdown."
        }
      ],
      "provisional": true
    },
    "confidence": {
      "value": 74,
      "scale": "0-100",
      "tier": "MODERATE",
      "scope": "air_quality_reliability (recommended; TBD)",
      "dataSourceType": "model_based",
      "warnings": [
        "Air quality data is model-based (Open-Meteo gridded-model); no physical station distance was used."
      ],
      "factors": [
        {
          "name": "air_quality_age",
          "impact": "low_penalty",
          "detail": "Illustrative provenance-aware factor using airQualityValidTime."
        }
      ],
      "provisional": true
    }
  },
  "weather": {
    "provenance": {
      "source": "open-meteo-forecast",
      "dataSourceType": "model_based",
      "fetchedAt": "2026-12-19T06:10:00Z",
      "validTime": "2026-12-19T06:00:00Z",
      "sourceUpdatedAt": null
    },
    "timestamps": {
      "original": {
        "validTime": "2026-12-19T06:00:00Z",
        "ageMinutes": 10
      },
      "effective": {
        "validTime": "2026-12-19T06:00:00Z",
        "ageMinutes": 10
      }
    },
    "temperatureC": null,
    "humidityPct": null,
    "windSpeedKph": null,
    "weatherCode": null,
    "precipitationMm": null,
    "visibilityKm": null
  },
  "airQuality": {
    "provenance": {
      "source": "open-meteo-air-quality",
      "dataSourceType": "model_based",
      "fetchedAt": "2026-12-19T06:10:00Z",
      "validTime": "2026-12-19T06:00:00Z",
      "sourceUpdatedAt": null
    },
    "timestamps": {
      "original": {
        "validTime": "2026-12-19T06:00:00Z",
        "ageMinutes": 10
      },
      "effective": {
        "validTime": "2026-12-19T06:00:00Z",
        "ageMinutes": 10
      }
    },
    "station": {
      "available": false,
      "id": null,
      "name": null,
      "distanceKm": null
    },
    "aqi": {
      "value": null,
      "standard": "us_aqi",
      "isCpcbNationalAqi": false,
      "note": "Open-Meteo us_aqi is model-based and must never be labeled as CPCB National AQI."
    },
    "pollutants": {
      "pm25UgM3": null,
      "pm10UgM3": null,
      "unit": "ug/m3"
    }
  },
  "recommendations": [
    "Deterministic baseline recommendation 1.",
    "Deterministic baseline recommendation 2."
  ],
  "precautions": [
    "Deterministic safety precaution 1.",
    "Deterministic safety precaution 2."
  ],
  "ai": {
    "status": "ok",
    "provider": "google_gemini",
    "model": "TBD",
    "explanation": "Concise natural-language explanation grounded in deterministic scores and data.",
    "answer": "Direct response to userQuestion when provided, else null.",
    "canOverrideDecision": false,
    "fallbackUsed": false
  }
}
```

### Important Response Guarantees
1. **Metric separation:** `airQuality.aqi`, `scores.winterRisk`, and `scores.confidence` are always distinct objects and never merged or aliased.
2. **Separate provenance & timestamps:** `weather.provenance` and `airQuality.provenance` are separate, keeping `fetchedAt`, `validTime`, and `sourceUpdatedAt` distinct (unavailable provider fields are `null` / **TBD**).
3. **`simulateStale` timestamp truthfulness:** `analyzedAt` is always the real UTC request time. When `simulateStale` is `true`, `timestamps.original` preserves the true observation timestamp and age, while `timestamps.effective` reflects the in-memory offset. `simulation.agedDomains` explicitly lists whether `["air_quality"]`, `["weather"]`, or `["weather", "air_quality"]` were aged (**default policy TBD**).
4. **Truthful station provenance:** `airQuality.provenance.dataSourceType` explicitly declares `"physical_station"`, `"model_based"`, or `"unknown"`. When `"model_based"`, `airQuality.station.available` is `false` and `distanceKm` is `null`.
5. **Missing vs. zero Confidence:** `scores.confidence.value: null` with `tier: "UNAVAILABLE"` means confidence could not be computed due to missing data/metadata. It is distinct from a calculated `value: 0` with `tier: "VERY_LOW"`.
6. **CPCB National AQI safeguard:** `airQuality.aqi.isCpcbNationalAqi` is `true` **only** when required pollutant concentrations and a valid CPCB calculation are confirmed.
7. **AI authority safeguard:** `ai.canOverrideDecision` is always `false`. Even when `ai.status` indicates a fallback, `decision` and `scores` remain intact.

### Proposed `ai.status` Enum (TBD)
| Value | Meaning |
| --- | --- |
| `ok` | Gemini responded with valid explanation text |
| `skipped_no_key` | `GEMINI_API_KEY` not configured; deterministic fallback returned |
| `fallback_timeout` | Gemini request exceeded timeout; deterministic fallback returned |
| `fallback_error` | Gemini returned HTTP error, network error, or invalid output; deterministic fallback returned |

### Proposed `decision.status` Enum (TBD)
| Value | Meaning |
| --- | --- |
| `GO` | Low risk and adequate confidence |
| `CAUTION` | Moderate risk or reduced confidence requiring precautions |
| `DELAY_OR_AVOID` | High/severe risk; recommend delaying or moving indoors |
| `INSUFFICIENT_DATA` | Missing or unusable environmental data; cannot make a safe activity recommendation |

---

## 3. Error Responses

All error responses use a consistent JSON structure and never expose stack traces, IAM details, or secrets:

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Human-readable error summary.",
    "details": [
      {
        "field": "activity",
        "issue": "Field is required."
      }
    ]
  },
  "requestId": "req-example-err"
}
```

| HTTP Status | `error.code` | When Returned |
| --- | --- | --- |
| `400` | `INVALID_JSON` | Request body cannot be parsed as JSON |
| `400` | `INVALID_REQUEST` | Missing/invalid required fields, unsupported activity, out-of-range coordinates, non-boolean `simulateStale`, oversized `userQuestion` |
| `404` | `LOCATION_DATA_NOT_FOUND` | No environmental record found for the requested location (**TBD:** whether to return `404` or `200` with `decision.status: "INSUFFICIENT_DATA"`) |
| `405` | `METHOD_NOT_ALLOWED` | Non-`POST` HTTP method reaching the Lambda handler (`OPTIONS` preflight is handled by Function URL CORS) |
| `500` | `INTERNAL_ERROR` | Unexpected server error (safe generic message only) |
| `503` | `DATA_STORE_UNAVAILABLE` | DynamoDB unreachable or throttled |

> **Note:** Gemini failures do **not** return `5xx` errors. They return `200 OK` with deterministic results and `ai.fallbackUsed: true`.

---

## 4. CORS Ownership & Function URL Security

- **Single CORS owner:** AWS Lambda Function URL CORS configuration is the **sole owner** of `OPTIONS` preflight handling and `Access-Control-*` response headers. Lambda application code does **not** emit CORS headers or handle `OPTIONS`.
- **Function URL CORS settings (TBD):**
  - `AllowOrigins`: React local dev origin (e.g., `http://localhost:5173`) and production AWS Amplify Hosting URL (**TBD**).
  - `AllowMethods`: `["POST"]` (preflight `OPTIONS` is handled by Function URL automatically).
  - `AllowHeaders`: `["content-type"]`
- **Auth & public exposure notice:**
  - If configured with `AuthType: NONE`, the Lambda Function URL is **publicly invokable**.
  - **CORS is not authentication** — it only governs browser access and does not prevent direct HTTP calls from non-browser clients.
  - Mitigation relies on strict input validation, bounded payload and `userQuestion` sizes, bounded Gemini prompts/output tokens, explicit Gemini timeouts, safe non-leaking logging, and AWS-side usage/concurrency/budget safeguards (**exact limits TBD**).

---

## 5. Open Questions for Frontend Confirmation (`Akchithbalaji K.`)

1. Confirm adopting **`groundId`** (`GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE`) in place of the earlier ambiguous `location` field (or confirm an explicit dropdown/label mapping).
2. What is the exact final list of supported `activity` values?
3. When no DynamoDB record exists for a `groundId`, does the UI prefer `200 OK` with `decision.status: "INSUFFICIENT_DATA"` or `404 Not Found`?
4. Are the nested response keys (`decision`, `scores.winterRisk`, `scores.confidence`, `weather`, `airQuality`, `recommendations`, `precautions`, `ai`) acceptable, or does the UI expect flatter field names?
5. Should `ai.answer` be returned separately from `ai.explanation` when `userQuestion` is sent?
6. What local dev port and Amplify domain should be configured for Function URL CORS?
