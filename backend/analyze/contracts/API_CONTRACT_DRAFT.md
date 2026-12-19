# API Contract — `AnalyzeActivity` (Verified Implemented Contract)

> **Status:** **VERIFIED LIVE IMPLEMENTATION CONTRACT** *(filename preserved as `API_CONTRACT_DRAFT.md` so existing links remain valid)*
> **AWS Lambda:** `AnalyzeActivity` (`ap-south-1`, Python 3.12, `arm64`, `256 MB`, `25 s`, handler `lambda_function.lambda_handler`)
> **Live Function URL:** `https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws/`
> **Auth Type:** `NONE` *(publicly invokable — **CORS is not authentication**)*
> **HTTP Method:** `POST` only (`OPTIONS` preflight handled by AWS Lambda Function URL CORS)
> **Content-Type:** `application/json`

> **Data Source Notice:** Weather and air-quality values come from **Open-Meteo gridded model data** (`dataSourceType: "model_based"`). Physical monitoring-station metadata (`station.id`, `station.name`, `station.distanceKm`) is **unavailable** (`station.available: false`, `distanceKm: null`). `airQuality.aqi.standard` is **`"us_aqi"`** and is **never** CPCB National AQI (`isCpcbNationalAqi: false`). The backend does **not** return `hourlyForecast` or `feelsLikeC`.

---

## 1. Request Format (`POST`)

### Headers
- `Content-Type: application/json`

### Request Body JSON

```json
{
  "groundId": "GROUND_EAST",
  "activity": "walking",
  "simulateStale": false,
  "userQuestion": null
}
```

### Field Rules (Implemented in `validators/request_validator.py`)

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `groundId` | `string` | Yes | `.strip().upper()`, max `64` chars. Must be one of the 4 supported IDs below. |
| `activity` | `string` | Yes | Non-empty string, `.strip().lower()`, max `64` chars. Six frontend IDs map to dedicated profiles below; unknown non-empty strings fall back to `default` with a warning. |
| `simulateStale` | `boolean` | No (`false`) | Strict JSON boolean (strings/ints/`null` rejected). Shifts **only** effective `airQuality.timestamps.effective.validTime` backward by `360` minutes in memory (`agedDomains: ["air_quality"]`). Original timestamps, weather, `analyzedAt`, and DynamoDB are never modified. |
| `userQuestion` | `string \| null` | No (`null`) | Optional string, trimmed; blank becomes `null`. Max `300` chars. Passed inside untrusted data section to Gemini (or keyword-routed fallback when Gemini fails/unavailable). |

### Supported Ground IDs

| `groundId` | Name | Status |
| --- | --- | --- |
| `GROUND_EAST` | East Hostel Ground | Live Open-Meteo gridded model |
| `GROUND_WEST` | West Sports Complex | Live Open-Meteo gridded model |
| `GROUND_CITY` | City Public Ground | Live Open-Meteo gridded model |
| `GROUND_STALE` | Simulated Stale Ground | **Demo/testing record only** (`isSimulatedGround: true`; never receives unqualified `GO`) |

### Supported Frontend Activity IDs & Provisional Risk Profiles

| Activity ID | Profile Status | Mapping | AQI | Temp | Visibility | Wind | Precip | Total |
| --- | --- | --- | :---: | :---: | :---: | :---: | :---: | :---: |
| `walking` | Retained | `walking` | 35 | 20 | 20 | 15 | 10 | 100 |
| `cycling` | Retained | `cycling` | 30 | 10 | 30 | 20 | 10 | 100 |
| `travelling` | Provisional | `commuting` | 30 | 10 | 30 | 20 | 10 | 100 |
| `outdoor_sports` | Provisional | `running` | 45 | 20 | 15 | 10 | 10 | 100 |
| `college_commute` | Provisional | `commuting` | 30 | 10 | 30 | 20 | 10 | 100 |
| `outdoor_events` | Provisional | `outdoor_work` | 35 | 25 | 15 | 10 | 15 | 100 |

*(Backend also retains `running`, `jogging`, `commuting`, `kids_play`, `elderly_walk`, and `outdoor_work`.)*

---

## 2. Success Response Contract (`200 OK`)

Top-level keys returned by `lambda_function.py`:

- `requestId` (`string | null`)
- `analyzedAt` (`string`, ISO-8601 UTC — always real request time)
- `location` (`{ groundId, groundName, isSimulatedGround, coordinates: { lat, lon } }`)
- `activity` (`string`, normalized)
- `simulation` (`{ simulateStale, simulatedAgeOffsetMinutes, agedDomains, note }`)
- `decision` (`{ status, label, summary, determinedBy, reasons }`)
- `scores.winterRisk` (`{ value, scale, level, riskDecision, profileUsed, availableWeight, completenessRatio, isPartialData, components, overrideReasons, warnings, provisional }`)
- `scores.confidence` (`{ value, scale, tier, scope, dataSourceType, components, warnings, provisional }`)
- `weather` (`{ provenance, timestamps: { original, effective }, temperatureC, humidityPct, windSpeedKph, weatherCode, precipitationMm, precipitationIntervalSeconds, visibilityKm }`)
- `airQuality` (`{ provenance, timestamps: { original, effective }, station, aqi, pollutants }`)
- `recommendations` (`string[]` — deterministic top-level)
- `precautions` (`string[]` — deterministic top-level, separate from `ai.precautions`)
- `ai` (`{ status, provider, model, summary, activityImpact, precautions, timingAdvice, explanation, answer, canOverrideDecision, fallbackUsed, [errorCode], [errorMessage] }`)
- `warnings` (`string[]` — deduplicated combined warnings)

### Exact Response Example (from Live `AnalyzeActivity`, `GROUND_EAST` / `walking`)

> A verbatim, freshly captured `200 OK` response from the public Function URL is stored in [`SAMPLE_SUCCESS_RESPONSE.json`](SAMPLE_SUCCESS_RESPONSE.json) (`requestId: "f2471dff-c15c-4a22-b00d-c6e01643668f"`, `analyzedAt: "2026-12-19T13:14:24Z"`). The snippet below shows the same schema with representative earlier live values and summarized AI strings:

```json
{
  "requestId": "test-walking",
  "analyzedAt": "2026-12-19T11:18:26Z",
  "location": {
    "groundId": "GROUND_EAST",
    "groundName": "East Hostel Ground",
    "isSimulatedGround": false,
    "coordinates": { "lat": 9.8821, "lon": 78.0815 }
  },
  "activity": "walking",
  "simulation": {
    "simulateStale": false,
    "simulatedAgeOffsetMinutes": null,
    "agedDomains": [],
    "note": null
  },
  "decision": {
    "status": "GO",
    "label": "Safe to Proceed",
    "summary": "Conditions support GO: Winter Risk 20/100 (LOW), Confidence 100/100 (HIGH), complete data, no overrides.",
    "determinedBy": "deterministic_engine",
    "reasons": ["low_risk_verified_complete"]
  },
  "scores": {
    "winterRisk": {
      "value": 20,
      "scale": "0-100",
      "level": "LOW",
      "riskDecision": "GO",
      "profileUsed": "walking",
      "availableWeight": 100,
      "completenessRatio": 1.0,
      "isPartialData": false,
      "components": {
        "aqi": { "score": 41.5, "weight": 35, "available": true, "value": 93, "unit": "us_aqi", "note": "US AQI (not CPCB National AQI)" },
        "temp": { "score": 14, "weight": 20, "available": true, "value": 28.4, "unit": "C", "note": null },
        "visibility": { "score": 0, "weight": 20, "available": true, "value": 20.3, "unit": "km", "note": null },
        "wind": { "score": 19.15, "weight": 15, "available": true, "value": 20.3, "unit": "km/h", "note": null },
        "precipitation": { "score": 0, "weight": 10, "available": true, "value": 0, "unit": "mm/h", "note": "Converted from 0 mm over 900 s" }
      },
      "overrideReasons": [],
      "warnings": [],
      "provisional": true
    },
    "confidence": {
      "value": 100,
      "scale": "0-100",
      "tier": "HIGH",
      "scope": "air_quality",
      "dataSourceType": "model_based",
      "components": {
        "freshness": { "score": 60, "maximum": 60, "age_minutes": 18.45 },
        "completeness": { "score": 30, "maximum": 30, "available_fields": ["pm25", "pm10", "aqi"] },
        "provenance": { "score": 10, "maximum": 10, "data_source_type": "model_based" }
      },
      "warnings": [],
      "provisional": true
    }
  },
  "weather": {
    "provenance": {
      "source": "open-meteo-forecast",
      "dataSourceType": "model_based",
      "fetchedAt": "2026-12-19T11:09:08Z",
      "validTime": "2026-12-19T11:00:00Z",
      "sourceUpdatedAt": null
    },
    "timestamps": {
      "original": { "validTime": "2026-12-19T11:00:00Z", "ageMinutes": 18.45 },
      "effective": { "validTime": "2026-12-19T11:00:00Z", "ageMinutes": 18.45 }
    },
    "temperatureC": 28.4,
    "humidityPct": 51,
    "windSpeedKph": 20.3,
    "weatherCode": 3,
    "precipitationMm": 0,
    "precipitationIntervalSeconds": 900,
    "visibilityKm": 20.3
  },
  "airQuality": {
    "provenance": {
      "source": "open-meteo-air-quality",
      "dataSourceType": "model_based",
      "fetchedAt": "2026-12-19T11:09:08Z",
      "validTime": "2026-12-19T11:00:00Z",
      "sourceUpdatedAt": null
    },
    "timestamps": {
      "original": { "validTime": "2026-12-19T11:00:00Z", "ageMinutes": 18.45 },
      "effective": { "validTime": "2026-12-19T11:00:00Z", "ageMinutes": 18.45 }
    },
    "station": { "available": false, "id": null, "name": null, "distanceKm": null },
    "aqi": {
      "value": 93,
      "standard": "us_aqi",
      "isCpcbNationalAqi": false,
      "note": "Open-Meteo us_aqi is model-based US AQI and must never be labeled as CPCB National AQI."
    },
    "pollutants": { "pm25UgM3": 26.3, "pm10UgM3": 28.5, "unit": "ug/m3" }
  },
  "recommendations": [
    "Current deterministic assessment supports proceeding with your planned activity.",
    "Choose comfortable layered clothing and well-lit walking routes."
  ],
  "precautions": [
    "Monitor weather and air-quality updates if staying outdoors longer."
  ],
  "ai": {
    "status": "ok",
    "provider": "google_gemini",
    "model": "gemini-3.5-flash-lite",
    "summary": "Grounded summary from Gemini.",
    "activityImpact": "Activity impact grounded in deterministic metrics.",
    "precautions": ["Supplementary AI precaution."],
    "timingAdvice": "Timing guidance consistent with the deterministic decision.",
    "explanation": "Explanation of deterministic scores and data provenance.",
    "answer": "",
    "canOverrideDecision": false,
    "fallbackUsed": false
  },
  "warnings": []
}
```

*(When Gemini is unavailable or fails, `ai.status` preserves the exact failure status, `ai.provider` becomes `"deterministic_fallback"`, `ai.fallbackUsed` becomes `true`, and safe `ai.errorCode` + `ai.errorMessage` are included. `ai.explanation` explains the overall deterministic result; `ai.answer` directly answers `userQuestion` and is `""` when no question is supplied.)*

### Canonical Enums

- **`decision.status`:** `GO` | `CAUTION` | `DELAY` | `INSUFFICIENT_DATA` (`determinedBy` is always `"deterministic_engine"`).
- **`scores.winterRisk.level`:** `LOW` (`0–29`) | `MODERATE` (`30–59`) | `HIGH` (`60–100`) | `UNKNOWN` (`null`).
- **`scores.confidence.tier`:** `HIGH` (`80–100`) | `MODERATE` (`55–79`) | `LOW` (`30–54`) | `VERY_LOW` (`0–29`) | `UNAVAILABLE` (`null`).
- **`ai.status`:** `ok`, `skipped_no_key`, `http_error`, `timeout`, `tls_error`, `network_error`, `oversized_response`, `empty_candidates`, `safety_blocked`, `truncated_response`, `invalid_json`, `invalid_schema`, `config_error`.
- **`ai.provider`:** `"google_gemini"` (on `status: "ok"`) | `"deterministic_fallback"` (on any fallback).

---

## 3. Error Responses

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Request validation failed.",
    "details": [{ "field": "activity", "issue": "Field is required." }]
  },
  "requestId": "example-req-id"
}
```

| HTTP Status | `error.code` | Cause |
| --- | --- | --- |
| `400` | `INVALID_JSON` | Empty, malformed, non-UTF-8, or invalid base64 body |
| `400` | `INVALID_REQUEST` | Missing/invalid field, unsupported `groundId`, non-bool `simulateStale`, oversized body/`userQuestion` |
| `404` | `LOCATION_DATA_NOT_FOUND` | No DynamoDB record for the requested `groundId` |
| `405` | `METHOD_NOT_ALLOWED` | Non-`POST` method reaching Lambda |
| `500` | `INTERNAL_ERROR` | Unexpected internal error (generic safe message; no tracebacks) |
| `503` | `DATA_STORE_UNAVAILABLE` | DynamoDB query failure (generic safe message; no ARNs/account IDs) |

*(Gemini failures still return `200 OK` with deterministic results and `ai.fallbackUsed: true`.)*

---

## 4. Function URL, CORS & Security Implications

- **Current CORS origins:** `["http://localhost:5173"]` (no wildcard `*`). Production Amplify Hosting origin must be added after Amplify deploys.
- **Allowed methods / headers:** `POST` (`OPTIONS` preflight handled by AWS), `content-type`, `AllowCredentials: false`, `MaxAge: 600`.
- **Single CORS owner:** Python emits **zero** `Access-Control-*` headers.
- **Public access (`AuthType: NONE`):** The Function URL is publicly invokable by non-browser HTTP clients (`curl`, scripts, etc.). **CORS is not authentication.** Server-side safeguards include strict input/size validation, bounded Gemini token/response limits, `12 s` Gemini timeout, and keeping `GEMINI_API_KEY` strictly inside Lambda environment variables.
