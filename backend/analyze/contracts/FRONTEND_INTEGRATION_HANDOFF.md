# Frontend Integration Handoff — `AnalyzeActivity` Lambda #2

> **For:** Akchithbalaji K. (`frontend/`)
> **From:** Karthikeyan S. (`backend/analyze/`)
> **Status:** Backend is **LIVE** in `ap-south-1` with Gemini configured.
> **Verbatim Live Sample:** See [`SAMPLE_SUCCESS_RESPONSE.json`](SAMPLE_SUCCESS_RESPONSE.json) for an unmodified `200 OK` response from the public Function URL.

Everything below distinguishes **actual live backend behavior** from **recommended frontend handling**.

---

## 1. Endpoint & Method

- **URL:** `https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws/`
- **Method:** **`POST` only** (`GET` returns `405 Method Not Allowed`; `OPTIONS` preflight is handled automatically by AWS Function URL CORS).
- **Header:** `Content-Type: application/json`
- **Frontend env vars (non-secret):**
  - `VITE_USE_MOCK_API=false`
  - `VITE_API_URL=https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws` *(no trailing slash)*
- **Timeout recommendation:** Use `25000–30000 ms` (Lambda timeout is `25 s`, Gemini timeout is `12 s`).

---

## 2. Exact Request JSON

```json
{
  "groundId": "GROUND_EAST",
  "activity": "walking",
  "simulateStale": false,
  "userQuestion": null
}
```

- Do **not** wrap with `action: "analyze"` or `action: "chat"`. Every screen (dashboard conditions, activity analysis, and Ask WinterWise Q&A) calls this single `POST` endpoint.
- `simulateStale` must be a strict JSON boolean (`true` or `false`, never string or `null`).
- `userQuestion` is optional (`null` or string up to `300` chars).

---

## 3. Supported Activity IDs & Ground IDs

- **Six Activity IDs (all have dedicated profiles):**
  - `walking`, `cycling`, `travelling` *(provisional)*, `outdoor_sports` *(provisional)*, `college_commute` *(provisional)*, `outdoor_events` *(provisional)*
- **Four Ground IDs:**
  - Live: `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`
  - Demo/testing only: `GROUND_STALE` (`location.isSimulatedGround === true`; never receives unqualified `GO`)

---

## 4. Complete Nested Response Structure (`200 OK`)

```text
requestId, analyzedAt, activity, recommendations[], precautions[], warnings[]
location:   { groundId, groundName, isSimulatedGround, coordinates: { lat, lon } }
simulation: { simulateStale, simulatedAgeOffsetMinutes, agedDomains[], note }
decision:   { status, label, summary, determinedBy, reasons[] }
scores:
  winterRisk: { value, scale, level, riskDecision, profileUsed, availableWeight, completenessRatio, isPartialData, components: { aqi, temp, visibility, wind, precipitation }, overrideReasons[], warnings[], provisional }
  confidence: { value, scale, tier, scope, dataSourceType, components: { freshness, completeness, provenance }, warnings[], provisional }
weather:    { provenance: { source, dataSourceType, fetchedAt, validTime, sourceUpdatedAt }, timestamps: { original: { validTime, ageMinutes }, effective: { validTime, ageMinutes } }, temperatureC, humidityPct, windSpeedKph, weatherCode, precipitationMm, precipitationIntervalSeconds, visibilityKm }
airQuality: { provenance: { ... }, timestamps: { original, effective }, station: { available, id, name, distanceKm }, aqi: { value, standard, isCpcbNationalAqi, note }, pollutants: { pm25UgM3, pm10UgM3, unit } }
ai:         { status, provider, model, summary, activityImpact, precautions[], timingAdvice, explanation, answer, canOverrideDecision, fallbackUsed, [errorCode], [errorMessage] }
```

---

## 5. Frontend Field Mapping Table

| UI Concept | Exact Backend Path | Notes |
| --- | --- | --- |
| Overall Decision Badge | `decision.status` | `GO` \| `CAUTION` \| `DELAY` \| `INSUFFICIENT_DATA` |
| Decision Label & Summary | `decision.label`, `decision.summary` | Computed deterministically by Python |
| Decision Reasons | `decision.reasons[]` | Machine-readable reason codes |
| Winter Risk Score (`0–100` or `null`) | `scores.winterRisk.value` | Higher = riskier |
| Winter Risk Level | `scores.winterRisk.level` | `LOW` \| `MODERATE` \| `HIGH` \| `UNKNOWN` |
| Profile Used | `scores.winterRisk.profileUsed` | Matches requested activity ID |
| Confidence Score (`0–100` or `null`) | `scores.confidence.value` | **Do NOT recompute client-side!** |
| Confidence Tier | `scores.confidence.tier` | `HIGH` \| `MODERATE` \| `LOW` \| `VERY_LOW` \| `UNAVAILABLE` |
| Temperature (°C) | `weather.temperatureC` | May be `null` |
| Humidity (%) | `weather.humidityPct` | May be `null` |
| Wind Speed (km/h) | `weather.windSpeedKph` | May be `null` |
| Visibility (km) | `weather.visibilityKm` | Already converted from meters to km |
| Precipitation | `weather.precipitationMm`, `weather.precipitationIntervalSeconds` | Rate in `scores.winterRisk.components.precipitation.value` (`mm/h`) |
| US AQI | `airQuality.aqi.value` | **Always label as US AQI** (`us_aqi`), **never** CPCB National AQI |
| PM2.5 / PM10 (`µg/m³`) | `airQuality.pollutants.pm25UgM3`, `pm10UgM3` | May be `null` |
| Original vs. Effective AQ Age | `airQuality.timestamps.original`, `airQuality.timestamps.effective` | Differs when `simulateStale: true` |
| Deterministic Guidance | `recommendations[]`, `precautions[]` | Top-level deterministic arrays |
| AI Summary & Explanation | `ai.summary`, `ai.explanation`, `ai.activityImpact`, `ai.timingAdvice` | Supplementary to deterministic decision |
| AI Supplementary Precautions | `ai.precautions[]` | Separate from top-level `precautions[]` |
| Chatbot Answer | `ai.answer` | Always `string` (`""` when no `userQuestion`) |
| Fallback Indicator | `ai.fallbackUsed`, `ai.provider`, `ai.status` | Badge when `ai.fallbackUsed === true` |

---

## 6. Decision Enum Handling

| `decision.status` | Recommended UI Treatment |
| --- | --- |
| `GO` | Green badge — safe to proceed (still show standard seasonal notes) |
| `CAUTION` | Amber badge — show `decision.reasons`, `precautions[]`, and any low-confidence/partial-data warning |
| `DELAY` | Red badge — advise postponing or moving indoors (`overrideReasons` may include severe weather/extreme hazard) |
| `INSUFFICIENT_DATA` | Neutral/gray badge — do **not** show as safe or `GO`; prompt user to check locally / wait for fresh data |

---

## 7. Confidence Score Handling (Incl. `null` / `UNAVAILABLE`)

- **Do NOT use `src/utils/confidence.js` to recompute confidence in live mode.** The backend's `60 + 30 + 10` air-quality Confidence Score is authoritative.
- **`value === null` (`tier === "UNAVAILABLE"`):** render as `"Unavailable"` — **never** render as `0`!
- **`value === 0` (`tier === "VERY_LOW"`):** render as `0/100 (VERY_LOW)` — distinct from `Unavailable`.
- Tier bands: `HIGH` (`80–100`), `MODERATE` (`55–79`), `LOW` (`30–54`), `VERY_LOW` (`0–29`), `UNAVAILABLE` (`null`).
- Any `confidence < 40` or `null` never allows an unqualified `GO` (backend already downgrades to `CAUTION`).

---

## 8. Winter Risk Score Handling

- Higher = greater risk (`0–100`), `LOW` (`0–29`), `MODERATE` (`30–59`), `HIGH` (`60–100`), `UNKNOWN` (`null`).
- When `scores.winterRisk.isPartialData === true`, show a small "Partial data" note (`availableWeight` / `completenessRatio`).
- Never coerce `null` risk to `0` (`LOW`).

---

## 9. AI Explanation & Chatbot Behaviour

- **`ai.explanation`:** explains the overall deterministic decision, risk, confidence, and provenance.
- **`ai.answer`:** directly answers `userQuestion` (always `string`; `""` when no `userQuestion` was supplied).
- **`ai.canOverrideDecision`:** always `false` — never display AI text as overriding `decision.status`.

---

## 10. Gemini Fallback Behaviour

- On any Gemini issue (missing key, timeout, HTTP 429/500, invalid JSON/schema, safety block), the Lambda **still returns `HTTP 200 OK`** with:
  - Identical deterministic scores and `decision.status`
  - `ai.provider: "deterministic_fallback"`
  - `ai.fallbackUsed: true`
  - `ai.status`: exact failure reason (e.g., `"timeout"`, `"http_error"`, `"skipped_no_key"`)
  - Safe `ai.errorCode` and `ai.errorMessage`
- **Recommended UI:** show a subtle `"Deterministic summary (AI unavailable)"` badge when `ai.fallbackUsed === true`, and keep rendering the full card normally.

---

## 11. Missing-Data Handling

- Check `!== null && !== undefined` before formatting any metric (`temperatureC`, `visibilityKm`, `aqi.value`, `pm25UgM3`, etc.).
- Display `"Unavailable"` or `"—"` for `null` values — never `0`.
- Surface `warnings[]` concisely when non-empty.

---

## 12. HTTP Error Handling

Backend returns structured JSON:

```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Request validation failed.",
    "details": [{ "field": "activity", "issue": "Field is required." }]
  },
  "requestId": "..."
}
```

- **Important fix needed in `src/services/api.js`:** read `errJson?.error?.message` (NOT `String(errJson.error)`, which renders `"[object Object]"`).
- Statuses: `400` (`INVALID_JSON` / `INVALID_REQUEST`), `404` (`LOCATION_DATA_NOT_FOUND`), `405` (`METHOD_NOT_ALLOWED`), `500` (`INTERNAL_ERROR`), `503` (`DATA_STORE_UNAVAILABLE`).

---

## 13. CORS Configuration

- Currently allowed origin: **`http://localhost:5173`** (Methods: `POST`, Headers: `content-type`, Credentials: `false`).
- Once AWS Amplify Hosting deploys, share the exact `https://<branch>.<app-id>.amplifyapp.com` URL so it can be added to Lambda Function URL `AllowOrigins` (no wildcard `*`).

---

## 14. Fields the Frontend Must NOT Fabricate

- **`hourlyForecast`:** Not returned by Lambda #2 — hide/disable the hourly chart in live mode or clearly mark it unavailable until a forecast endpoint exists.
- **`feelsLikeC`:** Not returned by Lambda #2 — do not display a made-up feels-like temperature.
- **Physical station distance (`distanceKm`):** `airQuality.station.available` is `false` and `airQuality.station.distanceKm` is `null` (Open-Meteo is a gridded model). Do **not** display hardcoded `distanceKm` values from `constants/grounds.js` as real monitoring-station distance.
- **CPCB National AQI:** Always label `airQuality.aqi.value` as **US AQI** (`us_aqi`), never CPCB National AQI.

---

## 15. Example Chatbot Request (With `userQuestion`)

```json
{
  "groundId": "GROUND_EAST",
  "activity": "outdoor_sports",
  "simulateStale": false,
  "userQuestion": "Is the air safe for football practice right now, and should I wear a mask?"
}
```

Read the reply from `response.ai.answer` (and display `response.decision.status` alongside it).

---

## 16. Example Activity-Analysis Request (Without `userQuestion`)

```json
{
  "groundId": "GROUND_EAST",
  "activity": "college_commute",
  "simulateStale": false,
  "userQuestion": null
}
```

Read `response.decision`, `response.scores.winterRisk`, `response.scores.confidence`, `response.recommendations`, `response.precautions`, and `response.ai.explanation` (`response.ai.answer` will be `""`).
