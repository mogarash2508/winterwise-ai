# WinterWise AI — Frontend API Integration Contract

> **Status:** `backend/ingest/lambda_function.py` schema is **CONFIRMED** from the repository.
> `backend/analyze/` currently contains only `.gitkeep`, so all **Lambda #2 (`AnalyzeActivity`) Function URL** HTTP endpoints, request payloads, response payloads, and recommendation status enums below are **PROPOSED — PENDING CONFIRMATION** with `backend/analyze/` owner (**Karthikeyan S.**).

---

## 1. Confirmed DynamoDB Schema (`WinterWiseData`)

Verified directly from `backend/ingest/lambda_function.py` (AWS region: `ap-south-1`).

### Confirmed Ground Locations (Madurai, Tamil Nadu)

| `groundId` | `groundName` | `latitude` | `longitude` | `distanceKm` | Notes |
| --- | --- | --- | --- | --- | --- |
| `GROUND_EAST` | `East Hostel Ground` | `9.8821` | `78.0815` | `0.6` | Primary nearest ground |
| `GROUND_WEST` | `West Sports Complex` | `9.8950` | `78.0650` | `1.8` | Secondary campus ground |
| `GROUND_CITY` | `City Public Ground` | `9.9252` | `78.1198` | `3.2` | City reference ground |
| `GROUND_STALE` | `Simulated Stale Ground` | `9.9400` | `78.1400` | `6.2` | Demo stale record (`ageMinutes: 140`, `ingestConfidenceScore: 0`, `ingestConfidenceLabel: "LOW"`) |

### Confirmed Item Fields

```json
{
  "groundId": "GROUND_EAST",
  "timestamp": "2026-12-19T08:30:00Z",
  "groundName": "East Hostel Ground",
  "latitude": 9.8821,
  "longitude": 78.0815,
  "dataSourceType": "gridded-model",
  "fetchedAt": "2026-12-19T08:30:00Z",
  "sourceTimestamp": "2026-12-19T08:15:00Z",
  "weatherValidTime": "2026-12-19T08:15:00Z",
  "airQualityValidTime": "2026-12-19T08:00:00Z",
  "weatherSource": "open-meteo-forecast",
  "airQualitySource": "open-meteo-air-quality",
  "distanceKm": 0.6,
  "ageMinutes": 15,
  "tempC": 21.4,
  "humidity": 78,
  "windSpeedKmh": 11.2,
  "weatherCode": 2,
  "precipitationMm": 0.0,
  "precipitationIntervalSeconds": 900,
  "visibilityM": 7200,
  "pm25": 18.6,
  "pm10": 32.4,
  "aqi": 64,
  "aqiScale": "us_aqi",
  "pmUnit": "ug/m3",
  "ingestConfidenceScore": 90,
  "ingestConfidenceLabel": "HIGH"
}
```

### Confirmed Clear Air Confidence Formula

From `_compute_confidence(age_minutes, distance_km)`:

```text
score = max(0, min(100, round(100 - (0.5 * age_minutes) - (5 * distance_km))))
```

| Score Range | `ingestConfidenceLabel` |
| --- | --- |
| `75 – 100` | `"HIGH"` |
| `40 – 74` | `"MODERATE"` |
| `0 – 39` | `"LOW"` |

> **Note:** Open-Meteo ingest currently does **not** store `feelsLikeC` or `hourlyForecast` in `WinterWiseData`. In mock mode, those are flagged as mock-only preview data (`isMockPreview: true`). Lambda #2 should either compute/attach them or confirm whether they should be omitted.

---

## 2. Proposed Lambda #2 Function URL Contract (PENDING CONFIRMATION)

Frontend reads base URL from `import.meta.env.VITE_API_URL` (no trailing slash).
All requests use standard CORS-compatible `fetch()` with `Content-Type: application/json` (no custom auth headers, no AWS credentials, no Gemini API keys in frontend).

### CORS Requirements on Lambda #2 Function URL

Allow:
- `Access-Control-Allow-Origin`: Amplify frontend origin (or `*` for hackathon demo)
- `Access-Control-Allow-Methods`: `GET, POST, OPTIONS`
- `Access-Control-Allow-Headers`: `Content-Type`

---

### Proposed Action A — Latest Environmental Snapshot (`GET` or `POST`)

**Request:**
`GET {VITE_API_URL}?groundId=GROUND_EAST` (or `POST` with `{ "action": "conditions", "groundId": "GROUND_EAST" }` — **pending confirmation** of routing convention).

> Current frontend implementation calls `GET {VITE_API_URL}/conditions?groundId=GROUND_EAST` or `GET {VITE_API_URL}?groundId=GROUND_EAST` — see `src/services/api.js` (single constant to change once Karthikeyan confirms route path vs query param vs single POST body).

**Expected Response (`200 OK`):**
```json
{
  "record": { "...confirmed WinterWiseData fields above..." },
  "feelsLikeC": 21.8,
  "hourlyForecast": [
    {
      "time": "2026-12-19T09:00:00Z",
      "tempC": 22.1,
      "feelsLikeC": 22.4,
      "humidity": 74,
      "windSpeedKmh": 12.0,
      "precipitationMm": 0.0,
      "visibilityM": 7800,
      "weatherCode": 2,
      "aqi": 61,
      "riskScore": 28
    }
  ]
}
```
*(Fields `feelsLikeC` and `hourlyForecast` are optional in frontend mapping; the UI handles their absence gracefully without breaking.)*

---

### Proposed Action B — Activity Risk Analysis (`POST {VITE_API_URL}`)

**Request Body (proposed):**
```json
{
  "action": "analyze",
  "groundId": "GROUND_EAST",
  "activity": "cycling",
  "date": "2026-12-19",
  "startTime": "06:30",
  "durationMinutes": 60
}
```

Supported frontend activity IDs:
- `walking` — Walking
- `cycling` — Cycling
- `travelling` — Travelling
- `outdoor_sports` — Outdoor Sports
- `college_commute` — College Commute
- `outdoor_events` — Outdoor Events

**Expected Response Body (`200 OK`, proposed):**
```json
{
  "groundId": "GROUND_EAST",
  "groundName": "East Hostel Ground",
  "activity": "cycling",
  "activityLabel": "Cycling",
  "plannedWindow": {
    "date": "2026-12-19",
    "startTime": "06:30",
    "durationMinutes": 60
  },
  "riskScore": 38,
  "riskLevel": "MODERATE",
  "recommendationStatus": "CAUTION",
  "confidenceScore": 90,
  "confidenceLabel": "HIGH",
  "staleWarning": null,
  "summary": "Cool morning air with light mist reduces visibility slightly along open stretches.",
  "weatherImpact": "Relative humidity at 78% and 11.2 km/h crosswind increase perceived chill during early cycling.",
  "precautions": [
    "Wear reflective layers and keep a front beam light active.",
    "Pack a breathable windproof shell for the first 20 minutes."
  ],
  "betterTimings": [
    {
      "window": "08:00 – 09:00",
      "riskScore": 22,
      "reason": "Improved visibility and milder breeze after mist clears."
    }
  ],
  "alternatives": [
    {
      "activity": "walking",
      "label": "Brisk Walking",
      "reason": "Lower wind chill exposure and safer stopping distance in light mist."
    }
  ],
  "metrics": { "...confirmed WinterWiseData fields..." },
  "analyzedAt": "2026-12-19T08:31:12Z",
  "model": "gemini"
}
```

#### Proposed `recommendationStatus` Enum (PENDING CONFIRMATION)

| Value | UI Treatment |
| --- | --- |
| `"RECOMMENDED"` | Emerald/teal positive badge |
| `"CAUTION"` | Amber advisory badge |
| `"AVOID"` | Rose high-risk badge |
| `"LOW_CONFIDENCE"` | Slate/amber data-freshness warning badge (when `confidenceLabel === "LOW"`) |

> Confirm exact status strings with Karthikeyan S. before switching `VITE_USE_MOCK_API=false`.

---

### Proposed Action C — Ask WinterWise Conversational AI (`POST {VITE_API_URL}`)

**Request Body (proposed):**
```json
{
  "action": "chat",
  "groundId": "GROUND_EAST",
  "message": "Is it safe to cycle at East Hostel Ground tomorrow at 6 AM?",
  "context": {
    "selectedActivity": "cycling",
    "history": [
      { "role": "user", "content": "..." },
      { "role": "assistant", "content": "..." }
    ]
  }
}
```

**Expected Response Body (`200 OK`, proposed):**
```json
{
  "reply": "Based on the latest reading for East Hostel Ground (confidence 90/100, HIGH), early cycling carries a moderate risk score of 38/100...",
  "confidenceScore": 90,
  "confidenceLabel": "HIGH",
  "groundId": "GROUND_EAST",
  "referencedMetrics": {
    "tempC": 21.4,
    "humidity": 78,
    "windSpeedKmh": 11.2,
    "visibilityM": 7200,
    "aqi": 64,
    "pm25": 18.6
  },
  "followUpSuggestions": [
    "What is the best time window today?",
    "Compare with West Sports Complex"
  ],
  "answeredAt": "2026-12-19T08:32:00Z"
}
```

---

## 3. Environment Configuration

Copy `frontend/.env.example` to `frontend/.env`:

```env
VITE_USE_MOCK_API=true
VITE_API_URL=
```

When Lambda #2 is deployed:

```env
VITE_USE_MOCK_API=false
VITE_API_URL=https://<your-id>.lambda-url.ap-south-1.on.aws
```

**Strict isolation rule:** When `VITE_USE_MOCK_API=false`, the frontend will **never** silently fall back to mock data. If `VITE_API_URL` is missing or the backend returns an error/invalid JSON, the UI surfaces a clear error state.
