# WinterWise AI × Clear Air Window

**WinterWise AI × Clear Air Window** is an AWS serverless outdoor activity decision-support system that evaluates weather conditions, air-quality readings (`US AQI`), **data reliability (Confidence Score)**, and **activity-specific hazard (Winter Risk Score)** before recommending whether to proceed (`GO`, `CAUTION`, `DELAY`, or `INSUFFICIENT_DATA`).

All scores and final decisions are computed deterministically in Python. Google Gemini provides natural-language explanations and Q&A only and can never override deterministic decisions (`canOverrideDecision: false`).

---

## Architecture Diagram

![WinterWise AI AWS Architecture](WINTERWISE_ARCHITECTURE.png)

- Editable Mermaid source: [`WINTERWISE_ARCHITECTURE.mmd`](WINTERWISE_ARCHITECTURE.mmd)
- Standalone interactive HTML diagram: [`WINTERWISE_ARCHITECTURE.html`](WINTERWISE_ARCHITECTURE.html)

---

## Confirmed AWS Infrastructure (`ap-south-1`)

The table below reflects confirmed live deployment status alongside items still pending completion. No unconfirmed URLs or domains are invented.

| Component | Resource / Name | Status | Details |
| --- | --- | :---: | --- |
| **AWS Region** | `ap-south-1` | **Confirmed** | Primary deployment region for ingestion, storage, and analysis |
| **Amazon EventBridge** | `WinterWise30MinIngest` | **LIVE** | Scheduled rule triggering `IngestWinterData` every **30 minutes** |
| **AWS Lambda #1** | `IngestWinterData` | **LIVE** | Fetches Open-Meteo Weather & Air Quality APIs (`UTC`), normalizes units, computes ingest snapshot (`ingestConfidenceScore`), writes 28-attribute items to DynamoDB (`GROUND_STALE` seeded when `seed_stale=true`) |
| **Amazon DynamoDB** | `WinterWiseData` | **LIVE** | Shared store keyed by `groundId` (PK) and `timestamp` (SK = `fetchedAt`). Supports `GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, and `GROUND_STALE` *(demo/test record)* |
| **IAM Role (Lambda #2)** | `WinterWiseAnalyzeLambdaRole` | **LIVE** | Least-privilege role: **CloudWatch Logs** + read-only **`Query` / `GetItem`** access on `WinterWiseData` |
| **AWS Lambda #2** | `AnalyzeActivity` | **LIVE*** | Backend implementation confirmed deployed/working by backend team (`backend/analyze/`). Computes Confidence (`60+30+10`), Winter Risk (`0–100`), decision, and supports in-memory `simulateStale` (`−360` min AQ only) |
| **Google Gemini API** | `v1beta` REST | **LIVE*** | Integration confirmed working by backend team for explanation-only JSON + deterministic Python fallback |
| **Lambda Function URL** | *TBD* | **PENDING** | Final Function URL not yet finalized / confirmed |
| **CORS & `OPTIONS` Preflight** | Function URL CORS | **PENDING** | Configuration and live browser verification still pending |
| **Frontend API Integration** | React → Function URL | **PENDING** | Live React frontend-to-backend integration still pending |
| **AWS Amplify Hosting** | *TBD* | **PENDING** | Production Amplify deployment domain not yet confirmed |

\* Confirmed deployed/working by backend team; end-to-end public Function URL + frontend browser verification remains pending.

---

## Frontend Application Overview

Built with **React, Vite, and Tailwind CSS** (hosting on AWS Amplify pending production domain):
- **Dashboard** — Current weather, `US AQI` (distinct from CPCB National AQI), Confidence, Winter Risk, and decision status
- **Activity Planner** — Activity-specific risk & guidance selection
- **AI Insights** — Grounded Gemini explanation (or deterministic fallback summary)
- **Ask WinterWise** — Optional Q&A grounded in deterministic readings (`userQuestion`)
- **My Schedule** — Outdoor session planning view

---

## V2 Test Dataset & Edge-Case Scenarios (`winterwise_test_cases_v2/`)

All five synthetic fixtures follow the exact **28-attribute** schema written by `IngestWinterData`, have unique `(groundId, timestamp)` keys (no DynamoDB collisions), use Python's actual `round()` (round-half-to-even) for `ingestConfidenceScore`, and include illustrative `precipitationIntervalSeconds: 900` *(pending live Open-Meteo interval confirmation)*.

The original v1 fixtures (`winterwise_test_cases/`) remain preserved and unmodified.

| Fixture | Scenario | `groundId` / `timestamp` | Offline Result (`@ 2026-12-19T09:00:00Z`, `walking`) | Key Behaviour Verified |
| --- | --- | --- | --- | --- |
| `test_normal.json` | Fresh normal reading | `GROUND_EAST` / `09:00:00Z` | Conf **`100` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Complete baseline path; `100%` risk weight; `simulateStale` baseline |
| `test_moderately_stale.json` | Moderately stale reading | `GROUND_EAST` / `08:30:00Z` | Conf **`70` (`MODERATE`)*** · Risk **`11` (`LOW`)** · **`GO`** | Linear freshness decay (`60 < age ≤ 180` min) without collision on `GROUND_EAST` |
| `test_distant.json` | Distant model-based reading (`distanceKm: 3.2`) | `GROUND_CITY` / `09:00:00Z` | Conf **`100` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Ignores simulated `distanceKm` for `model_based` data; fixes Python `round(76.5) = 76` |
| `test_severely_stale.json` | Severely stale (`age > 360` min) + simulated ground | `GROUND_STALE` / `09:00:00Z` | Conf **`40` (`LOW`)** · Risk **`11` (`LOW`)** · **`CAUTION`** | `freshness = 0` + stale warning + `simulated_test_ground` safeguard |
| `test_partial_missing_aq.json` | Partial AQ data (`pm10: null`) | `GROUND_WEST` / `09:00:00Z` | Conf **`90` (`HIGH`)** · Risk **`11` (`LOW`)** · **`GO`** | Safe `NULL` handling (`completeness: 20/30`); drops to `30 (LOW)` → **`CAUTION`** (`confidence_below_go_threshold`) when `simulateStale=true` |

\* At its own `fetchedAt` (`2026-12-19T08:30:00Z`), age is `150` min → Confidence **`78` (`MODERATE`)**.

### Additional Key Findings from V2 Validation
- **`simulateStale = true` is non-destructive:** Shifts only `airQuality.timestamps.effective.validTime` backward by `360` minutes in memory (`weather.timestamps.*`, `airQuality.timestamps.original`, `analyzedAt`, `winterRisk`, and DynamoDB remain unchanged).
- **`confidence == 40` permits `GO`:** On complete records from recognized sources (`completeness 30 + provenance 10 = 40`), even `freshness = 0` yields `40`, which is not `< MIN_CONFIDENCE_FOR_GO (40)`.
- **Full documentation:** See [`winterwise_test_cases_v2/TEST_RESULTS.md`](winterwise_test_cases_v2/TEST_RESULTS.md) and [`WINTERWISE_TEST_DOCUMENTATION.md`](WINTERWISE_TEST_DOCUMENTATION.md).

---

## Offline Validation vs. Pending Live AWS Testing

| Area | Offline Validation Completed (`winterwise_test_cases_v2/`) | Live AWS Testing Still Pending |
| --- | --- | --- |
| **Data Store** | Strict read-only `ReadOnlyMockTable` (verified `query()` only, `0` write calls, record unchanged) | Direct query verification against live `WinterWiseData` items (confirm real `precipitationIntervalSeconds` & `GROUND_STALE` seeding) |
| **Lambda #2 Handler** | Executed directly in Python with deterministic UTC clocks (`2026-12-19T09:00:00Z` / `08:30:00Z`) | End-to-end HTTP `POST` invocation through final Lambda Function URL |
| **AI Explanation** | Deterministic fallback verified (`GEMINI_API_KEY` unset → `skipped_no_key`, `HTTP 200`) | Live Gemini output schema/length validation & real-time latency check via public endpoint |
| **CORS & Security** | Verified Lambda emits zero `Access-Control-*` headers | Live browser `OPTIONS` preflight, `AllowOrigins`, and `Content-Type` header verification on Function URL |
| **Frontend Integration** | Not yet run against live endpoint | Connecting React UI (`Dashboard`, `Activity Planner`, `AI Insights`, `Ask WinterWise`, `My Schedule`) to final Function URL & verifying Amplify production deployment |

---

## Repository / Workspace Files

| Path | Description |
| --- | --- |
| `WINTERWISE_ARCHITECTURE.png` | High-resolution (`3200×1800`) AWS architecture diagram showing live vs. pending status |
| `WINTERWISE_ARCHITECTURE.mmd` | Editable Mermaid architecture diagram source |
| `WINTERWISE_ARCHITECTURE.html` | Self-contained HTML/SVG version with component guide |
| `WINTERWISE_TEST_DOCUMENTATION.md` | Full v2 dataset and validation documentation |
| `winterwise_test_cases_v2/` | 5 v2 JSON fixtures, `README.md`, `TEST_RESULTS.md`, and `WINTERWISE_TEST_DOCUMENTATION.md` |
| `winterwise_test_cases/` | Original v1 test fixtures (preserved unmodified) |

> **Source Code Repository:** `https://github.com/mogarash2508/winterwise-ai` (branch `feature/module-1-context`)
