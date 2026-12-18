# WinterWise AI (powered by Clear Air Confidence)

> **Don't just forecast winter. Plan smarter for it.**

## Overview

WinterWise AI combines an activity-specific **Winter Risk Score** and **Google Gemini API** recommendations with **Clear Air Window**, a **0–100 Confidence Score** calculated from reading age and station distance to flag stale or distant environmental data. Together, they help users make safer, better-informed winter activity decisions.

## Architecture (AWS + Gemini)

```text
EventBridge Scheduler
   │
   ▼
Lambda #1: IngestWinterData
   │
   ▼
DynamoDB: WinterWiseData
   │
   ▼
Lambda #2: AnalyzeActivity + Function URL ◄──► Google Gemini API
   │
   ▼
AWS Amplify Hosting (Frontend)
```

> **Security Note:** The Gemini API key is stored safely in Lambda #2 environment variables as `GEMINI_API_KEY` and is never committed to GitHub.

## Team PRAKCHITH — Folder Ownership

| Folder | Owner | Role |
| --- | --- | --- |
| `backend/ingest/` | Mohanraja S. | Leader, Cloud Architecture & Data Pipeline |
| `backend/analyze/` | Karthikeyan S. | AI Backend, API & Amplify Hosting |
| `frontend/` | Akchithbalaji K. | React + Tailwind Dashboard |
| `docs/` | Pranesh S. | Test Data, Diagram, Docs & Demo Video |
