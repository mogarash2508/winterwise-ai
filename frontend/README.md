# WinterWise AI — Frontend (`frontend/`)

> **Don't just forecast winter. Plan smarter for it.**

React + Vite + Tailwind CSS dashboard built inside `frontend/` for **WinterWise AI (powered by Clear Air Confidence)**.

## Quick Start (Mock Mode)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. By default, `VITE_USE_MOCK_API` is `true`, so all views work locally using mock data that mirrors the real DynamoDB `WinterWiseData` schema from `backend/ingest/lambda_function.py`.

## Connecting to AWS Lambda #2 Function URL

1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Update values (no trailing slash on `VITE_API_URL`):
   ```env
   VITE_USE_MOCK_API=false
   VITE_API_URL=https://<your-id>.lambda-url.ap-south-1.on.aws
   ```
3. Restart `npm run dev` (or rebuild for AWS Amplify Hosting).

**Security:** Never put `GEMINI_API_KEY` or AWS secret credentials in frontend environment variables. Those belong strictly inside AWS Lambda #2 environment variables.

## Backend API Contract

See [API_CONTRACT.md](./API_CONTRACT.md) for:
- Confirmed DynamoDB `WinterWiseData` schema (from `backend/ingest/lambda_function.py`)
- Confirmed Clear Air Confidence formula and ground IDs
- Proposed Lambda #2 Function URL request/response shapes (**pending confirmation** with `backend/analyze/` owner)
