# Scoring Specification Draft — Winter Risk, Confidence & Decision

> **Status:** **DRAFT — PROVISIONAL**
> **Scope:** `backend/analyze/` deterministic engines
> **Rule:** All weights, cutoffs, and tier boundaries in this document are **provisional proposals** pending team approval and validation against real sample data.

---

## 1. Fundamental Separation of Metrics

`AnalyzeActivity` keeps three concepts strictly distinct:

| Concept | Question It Answers | Source |
| --- | --- | --- |
| **AQI** | How polluted is the air according to a specific standard/source? | External data (with explicit standard & provenance label) |
| **Winter Risk Score** | How hazardous are current winter + air conditions for **this specific activity**? | Deterministic **Winter Risk Engine** |
| **Confidence Score (0–100)** | How reliable is the underlying air-quality data based on freshness, completeness, and recognized source provenance? | Deterministic **Confidence Engine (Clear Air Window)** |

**Key invariants:**
- **Gemini must never calculate, adjust, or override** any score, tier, or decision.
- **High Confidence ≠ Safe.** A fresh, nearby physical station confirming hazardous conditions yields *high confidence* AND *high risk*.
- **Low Confidence ≠ Safe.** Missing, stale, or distant data must never be defaulted to low risk.
- **Model-based AQI ≠ CPCB National AQI** unless required pollutant inputs, averaging periods, and a valid CPCB calculation exist.

---

## 2. Clear Air Window — Confidence Score (`0–100`, PROVISIONAL)

> **Status:** Approved provisional **60 + 30 + 10** heuristic implemented in `backend/analyze/engine/confidence_engine.py`. Still marked **PROVISIONAL** pending final team review and field validation.

### 2.0 Scope Definition
- **Scope:** **Air-quality data reliability only** (`scope: "air_quality"`).
- **Does NOT measure:** weather safety, outdoor activity risk, AQI severity, or Winter Risk.
- **Weather provenance separation:** Weather validity (`weatherValidTime`) and weather provenance remain available **separately** in `NormalizedReading`.
- **Sign-off note:** Final team sign-off on **air-quality-only** vs. **combined weather + air-quality** reliability remains pending.

### 2.1 Authoritative Scoring & Untrusted Ingest Snapshots
- `AnalyzeActivity` computes the **authoritative** live Confidence Score deterministically at caller-supplied timezone-aware `analyzed_at` (never calls `datetime.now()` inside the engine).
- **Do NOT trust or reuse:**
  - `ingestConfidenceScore` (computed at ingest time using hardcoded `distanceKm`)
  - `ingestConfidenceLabel`
  - `ageMinutes` (frozen at ingest time; grows stale as time passes)
  - `distanceKm` (hardcoded simulated proxy in `backend/ingest/lambda_function.py`, **not** physical monitoring-station distance)
- Never apply physical station-distance penalties to `model_based` data.

### 2.2 Provisional `60 + 30 + 10` Formula (Maximum: 100)

#### A. Data Freshness — `60` points max
- Uses **`air_quality.provenance.valid_time`** (`airQualityValidTime`) only — never `fetchedAt` or `sourceTimestamp`.
- `age_minutes = (analyzed_at_utc - air_quality_valid_time_utc) / 60`
- Continuous piecewise formula:
  - `0 <= age <= 60`: `freshness = 60`
  - `60 < age <= 180`: `freshness = 60 - ((age - 60) * 30 / 120)`
  - `180 < age <= 360`: `freshness = 30 - ((age - 180) * 30 / 180)`
  - `age > 360`: `freshness = 0`

#### B. Data Completeness — `30` points max (`10` points each)
- **PM2.5 (`10` pts):** numeric (non-bool), finite, `>= 0`, and recognized PM unit (`ug/m3`).
- **PM10 (`10` pts):** numeric (non-bool), finite, `>= 0`, and recognized PM unit (`ug/m3`).
- **AQI (`10` pts):** numeric (non-bool), finite, `>= 0`, and recognized AQI scale (`us_aqi`).
- Missing or invalid values earn `0` points and are never replaced with `0`.

#### C. Recognized Source Provenance — `10` points max
- Awards `10` points **only** when:
  - `air_quality.provenance.source` ∈ `RECOGNIZED_AIR_QUALITY_SOURCES` (`{"open-meteo-air-quality"}`), AND
  - `air_quality.provenance.data_source_type` ∈ `RECOGNIZED_AIR_QUALITY_SOURCE_TYPES` (`{"model_based"}`).
- Otherwise awards `0` points and adds a warning.
- This reflects recognized integration provenance only — **not** proof of physical measurement accuracy.

#### D. Total Score & Rounding Rule
- Freshness decay and component summation use exact **`decimal.Decimal` arithmetic** throughout (no intermediate binary `float` division before rounding).
- `raw_total = freshness + completeness + provenance`
- **Rounding rule:** Round `raw_total` to the nearest integer using `ROUND_HALF_UP` (so `.5` rounds up deterministically; e.g., `59.5 → 60`, `59.25 → 59`) and clamp to `[0, 100]`.
- Each component is independently clamped to `[0, component_max]`.

### 2.3 `UNAVAILABLE` Conditions (vs. Calculated `0`)
Return `score = None` and `tier = "UNAVAILABLE"` (with explicit warnings) when **any** of the following hold:
1. Air-quality valid timestamp is missing.
2. Air-quality valid timestamp is invalid.
3. Air-quality valid timestamp is in the future relative to `analyzed_at`. In this case, **`components.freshness.age_minutes` is set to `null`** (negative time is never represented as a valid data age), `components.freshness.score` is `null`, and an explicit future-timestamp warning is included.
4. No usable PM2.5, PM10, or AQI value exists (after numeric/non-negative/unit/scale checks).

> **Note:** `score = None` (`UNAVAILABLE`) is strictly distinct from a calculated `score = 0` (`VERY_LOW`). Under the default `60 + 30 + 10` weights, because at least one usable metric earns `10` completeness points whenever the score is computable, the lowest reachable calculated score is `10` (`VERY_LOW`), while `classify_confidence_tier(0)` still maps to `"VERY_LOW"` (never `"UNAVAILABLE"`).

### 2.4 Worked Examples (Provisional Formula)
- **Fresh & complete (age = `20` min, PM2.5/PM10/AQI valid, Open-Meteo `model_based`):**
  `freshness = 60` + `completeness = 30` + `provenance = 10` = **`100` (`HIGH`)**.
- **Stale & partial (age = `240` min, PM2.5 & AQI valid, Open-Meteo `model_based`):**
  `freshness = 30 - ((240 - 180) * 30 / 180) = 20` + `completeness = 20` + `provenance = 10` = **`50` (`LOW`)**.
- **Unavailable (missing `airQualityValidTime`, PM2.5/PM10/AQI valid):**
  **`score = null` (`UNAVAILABLE`)** with explicit warning.

### 2.5 Provisional Confidence Tiers (PROVISIONAL)

| Score Range (Provisional) | Tier | Meaning |
| --- | --- | --- |
| `80–100` | `HIGH` | Fresh, complete, recognized source data |
| `55–79` | `MODERATE` | Usable with minor age, completeness, or provenance caveats |
| `30–54` | `LOW` | Significantly stale, incomplete, or unrecognized; verify locally |
| `0–29` | `VERY_LOW` | **Calculated** very low reliability snapshot (includes `0`); do not treat as authoritative |
| `null` | `UNAVAILABLE` | Confidence could **not** be computed (missing/invalid/future timestamp or no usable AQ metric) — distinct from calculated `0` |

### 2.6 `simulateStale` Behavior
- `analyzedAt` **always** remains the actual analysis request time (never shifted).
- Original observation timestamps (`fetchedAt`, `validTime`, `sourceUpdatedAt`) are **preserved unchanged**.
- When `simulateStale=true`, an **in-memory age offset** (`SIMULATE_STALE_HOURS`, default **TBD**) is added to derive `effective.validTime` / `effective.ageMinutes` solely for the current request's Confidence Engine evaluation.
- **Which domains are aged (TBD):** Whether `simulateStale` ages **both** weather and air-quality timestamps or **only air quality** (the relevant observation) is **TBD**; the response explicitly lists `simulation.agedDomains`.
- The Confidence Engine runs the exact same deterministic logic on the effective in-memory age, naturally lowering the Confidence Score and surfacing staleness warnings.
- **Never modifies DynamoDB.**

---

## 3. WinterWise AI — Winter Risk Score (`0–100`, PROVISIONAL)

> **Status:** Approved provisional heuristic implemented in `backend/analyze/engine/risk_engine.py` (exact `Decimal` + `ROUND_HALF_UP`). **Not** an officially validated meteorological or occupational safety standard.
> **Supersedes** the earlier 5-level (`LOW`/`GUARDED`/`MODERATE`/`HIGH`/`SEVERE` + `DELAY_OR_AVOID`) draft.

### 3.1 Inputs & Safeguards
- **Normalized inputs:** `air_quality.aqi` (strictly `aqi_scale == "us_aqi"`, never labeled CPCB National AQI), `weather.temp_c` (°C), `weather.visibility_km` (km), `weather.wind_speed_kmh` (km/h), `weather.precipitation_mm` + `weather.precipitation_interval_seconds` (positive integral seconds), `weather.weather_code` (WMO code), and `activity`.
- **Never reads** Clear Air Window Confidence Score or ingestion-time snapshots (`ageMinutes`, `ingestConfidenceScore`, `ingestConfidenceLabel`, `distanceKm`).
- **Precipitation interval rule:** Never assume `900 s` or `3600 s`. Convert to hourly equivalent via:
  `precipitation_rate_mm_h = precipitation_mm * 3600 / precipitation_interval_seconds`.
  Missing/invalid interval excludes precipitation from `available_weight` with a warning.

### 3.2 Provisional Sub-Score Curves (`0–100` each)
- **US AQI:** `(0→0), (50→20), (100→45), (150→70), (200→85), (300→95), (500→100)`
- **Temperature (°C, comfort band `18–26 °C`):** Cold `(18→0), (10→30), (0→70), (-10→100)`; Heat `(26→0), (32→35), (38→75), (43→100)`
- **Visibility (km):** `(10→0), (5→25), (2→55), (0.5→85), (0→100)` with WMO fog floors `45 → 45`, `48 → 60` applied **only** when `visibility_km` is present (never fabricates visibility or adds weight).
- **Wind speed (km/h):** `(12→0), (25→30), (40→65), (60→90), (80→100)`
- **Precipitation rate (mm/h):** `(0→0), (1→25), (5→60), (15→85), (25→100)`

### 3.3 Activity Weight Profiles (Each Sums to `100`)

| Activity | AQI | Temp | Visibility/Fog | Wind | Precip |
| --- | :---: | :---: | :---: | :---: | :---: |
| `default` / `walking` | 35 | 20 | 20 | 15 | 10 |
| `running` / `jogging` / `outdoor_sports` *(provisional)* | 45 | 20 | 15 | 10 | 10 |
| `cycling` / `commuting` / `travelling` *(provisional)* / `college_commute` *(provisional)* | 30 | 10 | 30 | 20 | 10 |
| `kids_play` / `elderly_walk` | 45 | 25 | 10 | 10 | 10 |
| `outdoor_work` / `outdoor_events` *(provisional)* | 35 | 25 | 15 | 10 | 15 |

> **Frontend Activity Note:** All six frontend activity IDs (`walking`, `cycling`, `travelling`, `outdoor_sports`, `college_commute`, `outdoor_events`) have dedicated keys in `RISK_ACTIVITY_WEIGHTS`. The mappings for **`travelling`**, **`outdoor_sports`**, **`college_commute`**, and **`outdoor_events`** are **provisional** activity profiles reusing existing `commuting`, `running`, `commuting`, and `outdoor_work` weights respectively.

Unknown activities use `default` with an explicit warning.

### 3.4 Missing-Data Aggregation
- `available_weight = sum(weight of usable components)`.
- If `available_weight < MIN_RISK_AVAILABLE_WEIGHT (60)` **OR** both `aqi` and `temp_c` are missing: `score = None`, `level = "UNKNOWN"`.
- Otherwise: `raw_score = sum(sub_score * weight) / available_weight`, rounded with `ROUND_HALF_UP`, clamped to `[0, 100]`.

### 3.5 Canonical Risk Levels & Overrides

| Score Range | Level |
| --- | --- |
| `0–29` | `LOW` |
| `30–59` | `MODERATE` |
| `60–100` | `HIGH` |
| `null` | `UNKNOWN` |

- **Severe WMO weather overrides (force `DELAY` even with low score or missing data):**
  - Thunderstorms: `95, 96, 97, 99`
  - Freezing drizzle/rain: `56, 57, 66, 67`
  - Violent rain showers: `82`
  - Heavy snow showers: `86`
- **Extreme single-hazard overrides (force `DELAY`):** `aqi > 200`, `temp_c < -5` or `> 40`, `visibility_km < 0.25`, `wind_speed_kmh > 60`, `precipitation_rate_mm_h > 15`.
- **`CAUTION` floor when precipitation interval is unavailable:** WMO `65` (heavy rain) and `75` (heavy snowfall).

### 3.6 Risk-Only Decision (`riskDecision`)
1. Severe WMO code or extreme metric override → **`DELAY`**
2. `score is None` (`UNKNOWN`) → **`CAUTION`** if `65`/`75` floor applies, else **`INSUFFICIENT_DATA`**
3. `HIGH` (`>= 60`) → **`DELAY`**
4. `MODERATE` (`30–59`) → **`CAUTION`**
5. `65`/`75` `CAUTION` floor or `is_partial_data` (`completeness_ratio < 1.0`) → **`CAUTION`**
6. `LOW` (`0–29`) + complete data → **`GO`**

---

## 4. Deterministic Decision Orchestrator (Reserved for Module 2.9)

Combines `WinterRiskResult`, `ConfidenceResult`, and data availability **outside Gemini**:
- **`MIN_CONFIDENCE_FOR_GO = 40`** (configurable in `config.py`).
- `confidence.score < 40` or `confidence.score is None` (`UNAVAILABLE`) must **never** allow an unqualified `GO` (downgrades to `CAUTION`).
- `confidence.score == 40` may allow `GO` subject to all other conditions (`LOW` risk, complete data, no overrides).
- High-risk / severe-weather `DELAY` always takes precedence regardless of confidence.
- Gemini explains already-computed deterministic outputs only and cannot override scores or decisions.

---

## 5. Unresolved Decisions & Items Marked TBD

1. **Final Confidence Score scope sign-off:** Confirm provisional **air-quality-only** reliability (`scope: "air_quality"`) vs. combined weather + air-quality reliability.
2. **Exact Confidence Score thresholds:** Maximum acceptable reading age (minutes/hours) and maximum physical station distance (km) before penalties start and max out.
3. **Timestamp fallback precedence:** Exact preference order among `validTime`, `sourceUpdatedAt`, and `fetchedAt` when one is absent.
4. **Model-based reliability cap/baseline:** Should model-based air-quality data be capped (e.g., max `75` or `80`) or penalized differently?
5. **Winter Risk Score weights & activity profiles:** Exact weight matrix per activity (`walking`, `running`, `cycling`, `commuting`, etc.) and temperature/wind/visibility breakpoints (especially for regional winter climates).
6. **AQI standard & pollutant conversion:** Which upstream AQI standard is ingested, and whether raw PM2.5/PM10 are sufficient to compute any standardized index. Never claim CPCB National AQI without complete required inputs and valid CPCB calculation.
7. **Partial data policy:** Exact rule for how many missing fields trigger `INSUFFICIENT_DATA` vs. partial weighted scoring with warnings.
8. **Unverified low-risk policy:** When `winterRisk` is `LOW`/`GUARDED` and `confidence` is `null`/`UNAVAILABLE`, confirm `CAUTION` (with unverified warning) vs. `INSUFFICIENT_DATA`.
9. **`simulateStale` offset & scope:** Default hours to offset in memory, and whether **both** weather and air-quality timestamps or **only air quality** are aged.
