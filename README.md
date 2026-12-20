# WinterWise AI × Clear Air Window

**WinterWise AI × Clear Air Window** is an AWS serverless outdoor activity decision-support system that evaluates weather conditions, air-quality readings (`US AQI`), **data reliability (Confidence Score)**, and **activity-specific hazard (Winter Risk Score)** before recommending whether to proceed (`GO`, `CAUTION`, `DELAY`, or `INSUFFICIENT_DATA`).

All scores and final decisions are computed deterministically in Python. Google Gemini provides natural-language explanations and Q&A only and can never override deterministic decisions (`canOverrideDecision: false`).

> **Provisional MVP Disclaimer:** Winter Risk Score, Clear Air Window Confidence Score, and activity risk profiles are **provisional MVP heuristics**, not officially validated meteorological, occupational safety, or medical ratings. Both scores explicitly emit provisional flags in the API response:
> - `scores.winterRisk.provisional = true`
> - `scores.confidence.provisional = true`

---

## Live Production URLs (`ap-south-1`)

| Surface | Live URL | Branch / Notes | Status |
| --- | --- | --- | :---: |
| **Production Frontend (AWS Amplify)** | https://winterwise-ai.amplify.app | `feature/akchithbalaji-frontend` | **LIVE** |
| **Preview Frontend (AWS Amplify)** | https://preview-5vic--winterwise-ai.amplify.app | Preview environment undergoing end-to-end testing *(not production)* | **PREVIEW** |
| **AnalyzeActivity Lambda Function URL** | https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws | `POST` JSON · CORS allows exactly `http://localhost:5173`, `https://winterwise-ai.amplify.app`, and `https://preview-5vic--winterwise-ai.amplify.app` | **LIVE** |

---

## Architecture Diagram

![WinterWise AI AWS Architecture](WINTERWISE_ARCHITECTURE.png)

- Editable Mermaid source: [`WINTERWISE_ARCHITECTURE.mmd`](WINTERWISE_ARCHITECTURE.mmd)
- Standalone interactive HTML diagram: [`WINTERWISE_ARCHITECTURE.html`](WINTERWISE_ARCHITECTURE.html)

---

## Confirmed Live AWS Infrastructure (`ap-south-1`)

| Component | Resource / Endpoint | Status | Details |
| --- | --- | :---: | --- |
| **AWS Region** | `ap-south-1` | **LIVE** | Primary deployment region for ingestion, storage, analysis, and hosting |
| **Amazon EventBridge** | `WinterWise30MinIngest` | **LIVE** | Scheduled rule triggering `IngestWinterData` every **30 minutes** |
| **AWS Lambda #1** | `IngestWinterData` | **LIVE** | Fetches Open-Meteo Weather & Air Quality APIs (`UTC`), normalizes units, computes ingest snapshot (`ingestConfidenceScore`), writes 28-attribute items to DynamoDB (`GROUND_STALE` seeded when `seed_stale=true`) |
| **Amazon DynamoDB** | `WinterWiseData` | **LIVE** | Shared store keyed by `groundId` (PK) and `timestamp` (SK = `fetchedAt`). Supports `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, and `GROUND_STALE` *(demo/test record)* |
| **IAM Role (Lambda #2)** | `WinterWiseAnalyzeLambdaRole` | **LIVE** | Least-privilege role: **CloudWatch Logs** + read-only **`Query` / `GetItem`** access on `WinterWiseData` |
| **AWS Lambda #2** | `AnalyzeActivity` | **LIVE** | Live-verified on commit `b7bee0a` (`backend/analyze/`). Computes Confidence (`60+30+10`), Winter Risk (`0–100`, 13 activity profiles), decision, and supports in-memory `simulateStale` (`−360` min AQ only) |
| **Google Gemini API** | `v1beta` REST | **LIVE** | Explanation-only JSON + optional Q&A with deterministic Python fallback (`canOverrideDecision: false`) |
| **Lambda Function URL** | `https://w444z7mxvdorokzszayyeadxom0cmbwf.lambda-url.ap-south-1.on.aws` | **LIVE** | Public `POST` JSON endpoint; sole owner of CORS & `OPTIONS` preflight |
| **CORS Policy** | Function URL CORS | **LIVE** | Permits **exactly** three origins: `http://localhost:5173`, `https://winterwise-ai.amplify.app`, and `https://preview-5vic--winterwise-ai.amplify.app` *(preview environment undergoing end-to-end testing)* |
| **AWS Amplify Hosting** | `https://winterwise-ai.amplify.app` | **LIVE** | Production React/Vite/Tailwind build deployed from branch `feature/akchithbalaji-frontend` *(separate preview environment: `https://preview-5vic--winterwise-ai.amplify.app`, undergoing end-to-end testing)* |

---

## Live-Verified Scoring Configuration (`b7bee0a`)

### Confidence Tier Thresholds (`scope: "air_quality"`, `60 + 30 + 10 = 100`)
- **`HIGH`:** `75–100`
- **`MODERATE`:** `40–74`
- **`LOW`:** `0–39`
- **`UNAVAILABLE`:** `null` (missing, invalid, or future timestamp, or no usable AQ metrics)
- **`MIN_CONFIDENCE_FOR_GO = 40`:** Scores `< 40` (`LOW`) downgrade `LOW` risk to `CAUTION` (`confidence_below_go_threshold`); score `40` is classified as **`MODERATE`** and permits `GO` when Winter Risk is `LOW` and all other deterministic checks pass.

### Activity Weight Profiles (`13` Total Profiles)
Includes all **6 frontend activities** plus 7 baseline/additional profiles in `backend/analyze/config.py`:
- **Frontend activities (6):** `walking`, `cycling`, `travelling`, `outdoor_sports`, `college_commute`, `outdoor_events`
- **Additional backend profiles (7):** `default`, `running`, `jogging`, `commuting`, `kids_play`, `elderly_walk`, `outdoor_work`

---

## Frontend Application Overview

Hosted live at **https://winterwise-ai.amplify.app** (`feature/akchithbalaji-frontend`), built with **React, Vite, and Tailwind CSS**:
- **Dashboard** — Current weather, `US AQI` (distinct from CPCB National AQI), Confidence, Winter Risk, and decision status
- **Activity Planner** — Activity-specific risk & guidance across the 6 frontend activities
- **AI Insights** — Grounded Gemini explanation (or deterministic fallback summary)
- **Ask WinterWise** — Optional Q&A grounded in deterministic readings (`userQuestion`)
- **My Schedule** — Outdoor session planning view

---

## V2 Test Dataset & Edge-Case Scenarios

All five synthetic fixtures follow the exact **28-attribute** schema written by `IngestWinterData`, have unique `(groundId, timestamp)` keys (no DynamoDB collisions), use Python's actual `round()` (round-half-to-even) for `ingestConfidenceScore`, and include illustrative `precipitationIntervalSeconds: 900`.

| Fixture | Scenario | `groundId` / `timestamp` | Offline Baseline (`@ 09:00:00Z`, `walking`)* | Updated `b7bee0a` Tier / Key Behaviour |
| --- | --- | --- | --- | --- |
| `test_normal.json` | Fresh normal reading | `GROUND_EAST` / `09:00:00Z` | Conf **`100` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Complete baseline path; `100%` risk weight; `simulateStale` baseline |
| `test_moderately_stale.json` | Moderately stale reading | `GROUND_EAST` / `08:30:00Z` | Conf **`70` (`MODERATE`)** · Risk **`11` (`LOW`)** · **`GO`** | Linear freshness decay (`60 < age ≤ 180` min); `78 (MODERATE)` at `08:30:00Z` |
| `test_distant.json` | Distant model-based reading (`distanceKm: 3.2`) | `GROUND_CITY` / `09:00:00Z` | Conf **`100` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Ignores simulated `distanceKm` for `model_based` data; Python `round(76.5) = 76` |
| `test_severely_stale.json` | Severely stale (`age > 360` min) + simulated ground | `GROUND_STALE` / `09:00:00Z` | Conf **`40` (`LOW` pre-fix)** · Risk **`11` (`LOW`)** · **`CAUTION`** | **`40` is now `MODERATE` on `b7bee0a`**; `CAUTION` still enforced by `simulated_test_ground` |
| `test_partial_missing_aq.json` | Partial AQ data (`pm10: null`) | `GROUND_WEST` / `09:00:00Z` | Conf **`90` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Drops to `30 (LOW)` → **`CAUTION`** (`confidence_below_go_threshold`) when `simulateStale=true` |

\* The historical v2 offline run was captured prior to commit `3936279` (when score `40` was labeled `LOW`). On commit `b7bee0a`, score `40` is classified as **`MODERATE`** (`HIGH: 75–100`, `MODERATE: 40–74`, `LOW: 0–39`), and all **157** Lambda #2 unit tests pass.

### Verification Summary (`b7bee0a`)
- **`simulateStale = true` is non-destructive:** Shifts only `airQuality.timestamps.effective.validTime` backward by `360` minutes in memory (`weather.timestamps.*`, `airQuality.timestamps.original`, `analyzedAt`, `winterRisk`, and DynamoDB remain unchanged).
- **Confidence boundary tests (`39` / `40` / `41`):**
  - `39` → `LOW` → `CAUTION` (`confidence_below_go_threshold`)
  - `40` → `MODERATE` → `GO` (when Winter Risk is `LOW` and other deterministic checks pass)
  - `41` → `MODERATE` → normal decision evaluation applies
- **Full backend test suite:** `157/157` passing on deployed commit `b7bee0a`; **`164/164`** passing in the updated local source (adds explicit confidence boundary `76`, integration-level `provisional: true` / raw US AQI passthrough assertions, and bounded Gemini retry / fallback / budget tests — *not yet deployed to AWS*).

---

## Repository Structure

| Path | Description |
| --- | --- |
| `backend/ingest/` | AWS Lambda #1 (`IngestWinterData`) — Open-Meteo ingestion to DynamoDB |
| `backend/analyze/` | AWS Lambda #2 (`AnalyzeActivity`) — normalizer, engines, Gemini client, fallback, and 164 local unit & integration tests (`157` on deployed `b7bee0a`; retry changes not yet deployed) |
| `frontend/` | Frontend workspace placeholder (live Amplify build deploys from `feature/akchithbalaji-frontend`) |
| `docs/` | Project documentation directory |
| `WINTERWISE_ARCHITECTURE.png` | High-resolution (`3200×1800`) production AWS architecture diagram |
| `WINTERWISE_ARCHITECTURE.mmd` | Editable Mermaid architecture diagram source |
| `WINTERWISE_ARCHITECTURE.html` | Self-contained HTML/SVG version with component reference guide |
| `WINTERWISE_PROJECT_CONTEXT.md` | Project context and team module ownership |

> **Source Code Repository:** `https://github.com/mogarash2508/winterwise-ai` (`feature/module-1-context` backend · `feature/akchithbalaji-frontend` Amplify frontend)
