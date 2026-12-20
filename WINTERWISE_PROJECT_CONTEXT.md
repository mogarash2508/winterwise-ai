# WinterWise AI × Clear Air Window — Project Context

> **Status:** Draft (Module 1 — Initial Context & Documentation)
> **Owner of this document:** Karthikeyan S. (AI Backend, API & Live Deployment Lead)
> **Last Updated:** 2026-12-19

> **Important:** This document captures the current project vision, architecture, and constraints based on the initial repository scaffold (`README.md`). Unconfirmed implementation details, schemas, formulas, and teammate-owned contracts are explicitly marked **TBD**.

---

## 1. Project Vision

> *"Don't just forecast winter. Plan smarter for it."*

**WinterWise AI × Clear Air Window** is an integrated decision-support application for winter outdoor activity planning. Instead of presenting raw weather numbers or raw air-quality values in isolation, it combines:

1. **Activity-Specific Winter Risk Assessment (WinterWise AI):** Evaluates weather and environmental conditions for a specific user activity and produces a deterministic **Winter Risk Score** and action-oriented decision.
2. **Data Reliability Assessment (Clear Air Window):** Computes a deterministic **0–100 Confidence Score** reflecting how fresh, proximate, and trustworthy the underlying environmental data is (distinguishing physical monitoring-station readings from model-based estimates).
3. **AI-Assisted Explanations (Google Gemini API):** Translates deterministic scores, conditions, and precautions into concise, human-friendly recommendations and answers optional user questions — **without** calculating or overriding any scores or safety decisions.

---

## 2. Problem Statement

Winter conditions change rapidly and vary significantly by location and activity. Existing weather and air-quality apps commonly leave users with two gaps:

1. **No activity-specific decision framing:** A temperature or AQI number alone does not immediately answer *"Is it safe for me to go running or cycling right now, and what precautions should I take?"*
2. **Hidden data quality limits:** Users are rarely told when an air-quality reading is stale, comes from a distant physical station, or is a model-based estimate rather than a direct station measurement. Treating low-confidence or outdated data as authoritative can lead to poor outdoor safety decisions.

WinterWise AI × Clear Air Window addresses both gaps by pairing deterministic risk assessment with explicit data-confidence scoring and grounded natural-language explanations.

---

## 3. Core Conceptual Distinctions

To prevent misleading outputs, the project strictly separates three distinct metrics:

| Metric | Purpose | What It Is **Not** |
| --- | --- | --- |
| **AQI (Air Quality Index)** | Standardized summary of ambient air pollution (when source and methodology are valid). | Not a measure of winter weather risk and not a data-reliability score. Model-based air-quality data must **not** be labeled as **CPCB National AQI** unless required pollutant inputs and a valid CPCB calculation are present. |
| **Winter Risk Score** | Deterministic, activity-specific score estimating how hazardous current winter + air conditions are for a chosen activity. | Not raw AQI and not a measure of data freshness or station distance. |
| **Confidence Score (0–100)** | Deterministic **Clear Air Window** score reflecting how reliable and representative the underlying environmental observation is (source type, freshness/age, spatial proximity/distance when station metadata exists). | Not an air-quality or weather-safety score. High confidence can coexist with high risk (e.g., fresh, nearby station confirming hazardous air). |

Additionally, the system must explicitly distinguish:
- **Physical monitoring-station readings** (direct sensor observations with station metadata such as station ID, coordinates, distance, and observation timestamp)
- **Model-based air-quality data** (gridded forecast/reanalysis outputs without a physical station ID or station distance). Station-age or station-distance formulas must **not** be applied when actual station metadata is unavailable.

---

## 4. High-Level Architecture (AWS + Google Gemini)

From the repository `README.md` and confirmed `backend/ingest/lambda_function.py`:

```text
EventBridge Scheduler (cadence: TBD)
        │
        ▼
Lambda #1: IngestWinterData          (Owner: Mohanraja S. — backend/ingest/lambda_function.py)
        │  Open-Meteo Forecast + Air Quality (gridded-model)
        ▼
DynamoDB: WinterWiseData             (Region: ap-south-1 | PK: groundId (S), SK: timestamp (S = fetchedAt))
        │
        ▼
Lambda #2: AnalyzeActivity           (Owner: Karthikeyan S. — backend/analyze/)
  + Lambda Function URL              ◄──► Google Gemini API (REST via urllib.request)
        │
        ▼
AWS Amplify Hosting (Frontend)       (Owner: Akchithbalaji K. / Hosting: Karthikeyan S.)
```

### Data Flow

1. **Scheduled Ingestion (`backend/ingest/lambda_function.py` — implemented):** Fetches weather and air-quality data from Open-Meteo (`gridded-model`) for hardcoded Madurai grounds (`GROUND_EAST`, `GROUND_WEST`, `GROUND_CITY`, plus optional demo record `GROUND_STALE` when `seed_stale=true`) and appends items to `WinterWiseData` (`ap-south-1`) with `timestamp = fetchedAt`.
2. **User Request (`frontend/` → Function URL):** The React + Tailwind dashboard sends an HTTP `POST` request with `groundId` (proposed; pending frontend confirmation), `activity`, optional `simulateStale` flag, and optional `userQuestion` to the `AnalyzeActivity` Lambda Function URL.
3. **Deterministic Analysis (`backend/analyze/`):**
   - Validates request inputs and maps user input explicitly to a supported `groundId`.
   - Reads the latest record for `groundId` from `WinterWiseData` via `Query` (descending sort order, `Limit=1`, **read-only**; `simulateStale` never mutates persisted data).
   - Normalizes actual DynamoDB attributes (`gridded-model` → `model_based`, `visibilityM` → `visibility_km`, `Decimal` → `float`/`int`), ignoring untrusted ingest-time snapshots (`ageMinutes`, `ingestConfidenceScore`, `ingestConfidenceLabel`) and hardcoded proxy `distanceKm`.
   - Computes the authoritative **Confidence Score** deterministically (recommended scope: air-quality reliability using `airQualityValidTime`; no station-distance penalty for model-based data).
   - Computes the activity-specific **Winter Risk Score** deterministically.
   - Determines the overall **Decision** deterministically from risk, confidence (distinguishing `null`/`UNAVAILABLE` from calculated `0`), and data completeness.
4. **AI Explanation & Fallback (`backend/analyze/`):**
   - Calls Google Gemini REST API using `GEMINI_API_KEY` from Lambda environment variables to generate concise explanations, tailored recommendations, and answers to `userQuestion`.
   - If Gemini is unavailable, unconfigured, times out, or returns invalid output, the Lambda falls back cleanly to a deterministic explanation without altering scores or failing the request.
5. **Response (`backend/analyze/` → `frontend/`):** Returns a structured JSON payload containing the decision, scores, separate weather and air-quality provenance/timestamp metadata, recommendations, precautions, and AI status.

---

## 5. Planned & Confirmed Technology Stack

| Layer | Technology | Status |
| --- | --- | --- |
| Scheduling | Amazon EventBridge Scheduler | Planned (`README.md`); cadence TBD |
| Ingestion Compute | AWS Lambda #1 (`IngestWinterData`, Python, Open-Meteo APIs via `urllib.request`) | Implemented in `backend/ingest/lambda_function.py` |
| Storage | Amazon DynamoDB (`WinterWiseData`, `ap-south-1`, PK: `groundId`, SK: `timestamp`) | Schema inferred from `lambda_function.py`; table DDL not in repo |
| Analysis API Compute | AWS Lambda #2 (`AnalyzeActivity`) + Function URL | Planned; Python 3.12 (stdlib + `boto3`), role `WinterWiseAnalyzeLambdaRole` (actual AWS IAM policy unverified) |
| AI Explanation Layer | Google Gemini API (REST via `urllib.request`) | Planned; model ID TBD |
| Frontend Dashboard | React + Tailwind CSS | Planned; details TBD by frontend owner |
| Frontend Hosting | AWS Amplify Hosting | Planned; setup deferred until frontend is ready |
| Documentation & Testing | Markdown docs, Python `unittest` (for `backend/analyze/`), sample datasets in `docs/` | Docs updated to match actual ingest implementation |

---

## 6. Team Responsibilities & Folder Ownership

Per `README.md` (Team PRAKCHITH):

| Folder | Owner | Role | Scope Notes |
| --- | --- | --- | --- |
| `backend/ingest/` | Mohanraja S. | Leader, Cloud Architecture & Data Pipeline | `IngestWinterData` Lambda, EventBridge Scheduler, DynamoDB schema & write path |
| `backend/analyze/` | Karthikeyan S. | AI Backend, API & Amplify Hosting | `AnalyzeActivity` Lambda, Function URL, deterministic scoring, Gemini integration, unit tests, API/data/scoring contracts; Amplify Hosting later when frontend is ready |
| `frontend/` | Akchithbalaji K. | React + Tailwind Dashboard | Dashboard UI, user inputs, score/decision display, API client integration |
| `docs/` | Pranesh S. | Test Data, Diagram, Docs & Demo Video | Shared test datasets, architecture diagrams, demo video, project docs |

---

## 7. Project Restrictions & Security Rules

- **Strict folder boundaries:** Work for Module 1 and `AnalyzeActivity` stays strictly inside `backend/analyze/` (with this root context doc approved by the user). Do not modify `backend/ingest/`, `frontend/`, `docs/`, or `README.md` without explicit permission.
- **No secrets in source control:** Never hardcode, commit, log, or request API keys, tokens, or AWS credentials. `GEMINI_API_KEY` is provided strictly via Lambda environment variables at runtime.
- **Function URL exposure & CORS:** If the Lambda Function URL uses `AuthType: NONE`, the endpoint is **publicly invokable**. **CORS is not authentication** — Function URL CORS configuration is the single owner of browser cross-origin headers and preflight handling, and does not restrict non-browser callers. Enforce input validation, request-size limits, bounded Gemini requests, explicit timeouts, safe logging, and usage/concurrency safeguards (**exact limits TBD**).
- **Non-destructive testing:** `simulateStale` is an in-memory simulation flag only. `analyzedAt` always records the real request time, original observation timestamps are preserved, and DynamoDB records are **never** modified.
- **Deterministic authority:** Scores and safety decisions are produced strictly by deterministic Python logic. Gemini must **never** calculate or override scores, thresholds, or decisions.
- **Graceful degradation:** Gemini errors, timeouts, or missing API keys must **never** prevent a valid deterministic API response.
- **No unapproved actions:** Do not install packages, create/deploy AWS resources, or commit/push changes without explicit approval.

---

## 8. Naming Clarification (TBD)

`README.md` currently uses both **"Clear Air Confidence"** (title) and **"Clear Air Window"** (overview). This documentation uses **Clear Air Window** for the product feature/module name and **Confidence Score** for the 0–100 numeric metric until the team confirms a single canonical label.

---

## 9. Related Documentation in `backend/analyze/`

- [`backend/analyze/AGENTS.md`](backend/analyze/AGENTS.md) — Persistent engineering rules for `backend/analyze/`
- [`backend/analyze/README.md`](backend/analyze/README.md) — Module overview and quick-reference index
- [`backend/analyze/ARCHITECTURE.md`](backend/analyze/ARCHITECTURE.md) — Detailed `AnalyzeActivity` Lambda architecture
- [`backend/analyze/contracts/API_CONTRACT_DRAFT.md`](backend/analyze/contracts/API_CONTRACT_DRAFT.md) — Draft HTTP `POST` request/response contract
- [`backend/analyze/contracts/DATA_CONTRACT_DRAFT.md`](backend/analyze/contracts/DATA_CONTRACT_DRAFT.md) — Draft DynamoDB data contract (TBD items marked)
- [`backend/analyze/contracts/SCORING_SPEC_DRAFT.md`](backend/analyze/contracts/SCORING_SPEC_DRAFT.md) — Draft Winter Risk Score & Confidence Score specifications
