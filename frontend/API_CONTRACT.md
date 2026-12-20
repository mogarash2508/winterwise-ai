# WinterWise AI — Frontend API Integration Contract

> **Status:** Updated to match the confirmed **AWS Lambda #2 (`AnalyzeActivity`)** POST-only contract and `backend/ingest/lambda_function.py` DynamoDB schema.

---

## 1. Live Lambda #2 Endpoint

- **Method:** `POST` only (do **not** open in a browser with `GET`; non-`POST` returns `405 METHOD_NOT_ALLOWED`).
- **Headers:** `Content-Type: application/json`
- **Frontend configuration:** Set `VITE_USE_MOCK_API=false` and `VITE_API_URL=<Function URL without trailing slash>` in `frontend/.env` (gitignored).
- **CORS owner:** AWS Lambda Function URL CORS configuration (`OPTIONS` preflight handled by AWS, not Lambda Python code).

---

## 2. Confirmed Request Body (`POST`)

Both activity analysis and Ask WinterWise chat use the **same** endpoint:

```json
{
  "groundId": "GROUND_EAST",
  "activity": "walking",
  "simulateStale": false,
  "userQuestion": null
}
```

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `groundId` | `string` | Yes | `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, `GROUND_STALE` (demo record) |
| `activity` | `string` | Yes | `walking`, `cycling`, `travelling`, `outdoor_sports`, `college_commute`, `outdoor_events` |
| `simulateStale` | `boolean` | No (default `false`) | Shifts effective `airQuality` timestamp in memory without modifying DynamoDB |
| `userQuestion` | `string \| null` | No (default `null`) | Used by Ask WinterWise chat (max `300` chars enforced by backend validator & frontend) |

*(Note: `date`, `startTime`, and `durationMinutes` remain client-side metadata stored only in `My Schedule` and are **not** sent to Lambda #2.)*

---

## 3. Confirmed Response Fields (`200 OK`)

Translated to UI models by `src/services/responseAdapter.js` (never coerces `null` to `0`, never invents missing fields):

- `requestId`, `analyzedAt`
- `location`: `groundId`, `groundName`, `isSimulatedGround`, `coordinates: { lat, lon }`
- `activity`
- `simulation`: `simulateStale`, `simulatedAgeOffsetMinutes`, `agedDomains[]`, `note`
- `decision`: `status` (`GO` | `CAUTION` | `DELAY` | `INSUFFICIENT_DATA`), `label`, `summary`, `determinedBy`, `reasons[]`
- `scores.winterRisk`: `value` (number or `null`), `scale`, `level`, `profileUsed`, `isPartialData`, `overrideReasons[]`, `warnings[]`, `provisional`
- `scores.confidence`: `value` (number or `null`), `scale`, `tier`, `scope`, `dataSourceType`, `warnings[]`, `provisional`
- `weather`: `provenance`, `timestamps`, `temperatureC`, `humidityPct`, `windSpeedKph`, `weatherCode`, `precipitationMm`, `precipitationIntervalSeconds`, `visibilityKm`
- `airQuality`: `provenance`, `timestamps`, `station: { available, id, name, distanceKm }`, `aqi: { value, standard, isCpcbNationalAqi, note }`, `pollutants: { pm25UgM3, pm10UgM3, unit }`
- `recommendations[]` (deterministic string list)
- `precautions[]` (deterministic string list)
- `ai`: `status`, `provider`, `model`, `summary`, `activityImpact`, `precautions[]`, `timingAdvice`, `explanation`, `answer`, `canOverrideDecision` (always `false`), `fallbackUsed`, `errorCode?`, `errorMessage?`
- `warnings[]`

### Fields NOT Returned by Lambda #2 (Handled Gracefully)
- `feelsLikeC` → shown as `—` in live mode
- `hourlyForecast[]` → shows clean empty state in live mode
- `betterTimings[]` / `alternatives[]` → hidden in live mode (deterministic `recommendations[]` and `ai.timingAdvice` shown instead)
- `followUpSuggestions[]` → omitted in live mode
- Physical `station.distanceKm` → `null` for model-based Open-Meteo data (never coerced to `0`)

---

## 4. Data Source Types, Station Metadata & Display Rules

### Meaning of `dataSourceType`
`dataSourceType` identifies whether environmental readings come from a physical monitoring station or from a numerical/gridded weather and air-quality model (Open-Meteo).

| Layer | `dataSourceType` Value | `distanceKm` Meaning |
| --- | --- | --- |
| **Lambda #1 (`IngestWinterData` → DynamoDB `WinterWiseData`)** | `"gridded-model"` | Configured ingest/demo parameter per ground (`0.6`, `1.8`, `3.2`, `6.2`). **Not** a verified physical weather-station or air-quality station distance. |
| **Lambda #2 (`AnalyzeActivity` → HTTP response)** | `"model_based"` | Normalized from `"gridded-model"`. Returned under `weather.provenance.dataSourceType`, `airQuality.provenance.dataSourceType`, and `scores.confidence.dataSourceType`. |

### Why Model-Based Open-Meteo Data Has No Physical Station Distance
Open-Meteo weather and air-quality endpoints provide **gridded model output** interpolated for the ground's latitude/longitude — they do not report measurements from a nearby physical CPCB or meteorological station. Showing `distanceKm` as a physical station distance would misrepresent model output as a physical sensor reading.

### `airQuality.station` Behavior (Lambda #2)
- For Open-Meteo model-based records:
  - `station.available` is `false`
  - `station.id` is `null`
  - `station.name` is `null`
  - `station.distanceKm` is `null`
- `src/services/responseAdapter.js` strictly preserves `null` (never converts `null` to `0`) and forces `record.distanceKm = null` whenever `dataSourceType` is `"gridded-model"` or `"model_based"`, or whenever `station.available === false`. The original `dataSourceType` string from the backend is preserved verbatim.

### Frontend Display Rules for Model-Based Data
- **Dashboard (`Data Source` field):** Displays `"Model-based"` when `dataSourceType` is `"gridded-model"` or `"model_based"`. Only displays a `km` value when data is **not** model-based, `stationAvailable === true`, and `distanceKm` is a finite number. Otherwise displays `"No station"`. Never uses the misleading `"Station Dist."` label or `"0 km"` fallback.
- **Stale / Low-Confidence Banners:** Never displays `"km away"` for model-based data or when `stationAvailable === false`.
- **Air Quality Telemetry Subtitle:** Labels Open-Meteo sources with `Model-based`.
- **Activity Planner Dropdown:** Displays ground names (and the `Simulated Stale Demo` marker on `GROUND_STALE`) with no hardcoded `distanceKm` values.
- **Mock vs. Live Confidence:** Mock mode (`src/services/mockApi.js` + `src/utils/confidence.js`) uses a demo ingest heuristic solely for local preview and does not apply any distance penalty when `distanceKm` is `null`/unavailable. Live Lambda #2 computes Clear Air Confidence from air-quality freshness, completeness, and provenance only.

---

## 5. Error Response Format

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Human-readable error summary.",
    "details": [{ "field": "activity", "issue": "Field is required." }]
  },
  "requestId": "req-example-err"
}
```

Frontend `src/services/api.js` extracts `error.code`, `error.message`, `error.details`, and `requestId`. When `VITE_USE_MOCK_API=false`, failed live requests **never** fall back to mock data.

---

## 6. Mock Mode

Set `VITE_USE_MOCK_API=true` (default in `.env.example`) to run all views locally using `src/services/mockApi.js`. Mock and live `My Schedule` entries use separate `localStorage` keys:
- Mock: `winterwise_schedule_mock_v1`
- Live: `winterwise_schedule_live_v1`

---

## 7. Remaining Backend Items to Confirm During Live Testing

1. Confirm AWS Lambda Function URL CORS allows `http://localhost:5173` (and future Amplify origin), method `POST`, and header `content-type`.
2. Confirm whether `GROUND_STALE` is seeded in the live DynamoDB table (otherwise `POST` with `GROUND_STALE` returns `404 LOCATION_DATA_NOT_FOUND`; `simulateStale: true` works on live grounds without modifying DynamoDB).
