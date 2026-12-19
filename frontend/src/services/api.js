import { ENV } from '../config/env';
import {
  mockFetchConditions,
  mockAnalyzeActivity,
  mockAskWinterWise,
} from './mockApi';

/**
 * Centralized API service layer for WinterWise AI.
 *
 * - Reads base URL from `import.meta.env.VITE_API_URL`.
 * - Controlled cleanly via `VITE_USE_MOCK_API` ("true" | "false").
 * - STRICT ISOLATION: Never mixes mock data with real API responses.
 * - No AWS credentials or Gemini API keys live anywhere in frontend code.
 *
 * See `frontend/API_CONTRACT.md` for confirmed DynamoDB fields vs.
 * PROPOSED Lambda #2 Function URL actions pending backend confirmation.
 */

const REQUEST_TIMEOUT_MS = 20_000;

export class ApiError extends Error {
  constructor(message, { code = 'API_ERROR', status = null, details = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
  }
}

export function getApiMode() {
  if (ENV.useMockApi) {
    return {
      mode: 'MOCK',
      label: 'Mock Mode',
      description: 'Using local preview data mirroring DynamoDB WinterWiseData schema.',
      configured: true,
    };
  }
  if (!ENV.hasApiUrl) {
    return {
      mode: 'UNCONFIGURED',
      label: 'Missing API URL',
      description: 'VITE_USE_MOCK_API is false, but VITE_API_URL is empty.',
      configured: false,
    };
  }
  return {
    mode: 'LIVE',
    label: 'Live Lambda URL',
    description: ENV.apiUrl,
    configured: true,
  };
}

function assertLiveEndpoint() {
  if (!ENV.hasApiUrl) {
    throw new ApiError(
      'Live backend mode is enabled (VITE_USE_MOCK_API=false), but VITE_API_URL is not configured. Set VITE_API_URL to your AWS Lambda #2 Function URL in .env.',
      { code: 'CONFIGURATION_ERROR' }
    );
  }
  return ENV.apiUrl;
}

async function requestJson(url, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  const method = String(options.method || 'GET').toUpperCase();
  const hasBody = options.body !== undefined && options.body !== null;
  const headers = {
    ...(hasBody && method !== 'GET' && method !== 'HEAD'
      ? { 'Content-Type': 'application/json' }
      : {}),
    ...(options.headers || {}),
  };

  try {
    const response = await fetch(url, {
      mode: 'cors',
      ...options,
      method,
      headers,
      signal: controller.signal,
    });

    const rawText = await response.text();

    if (!response.ok) {
      let serverMessage = `Request failed with HTTP ${response.status}.`;
      try {
        const errJson = rawText ? JSON.parse(rawText) : null;
        if (errJson?.error) serverMessage = String(errJson.error);
        else if (errJson?.message) serverMessage = String(errJson.message);
      } catch {
        // Non-JSON error body; keep generic HTTP status message
      }
      throw new ApiError(serverMessage, {
        code: 'HTTP_ERROR',
        status: response.status,
      });
    }

    if (!rawText || !rawText.trim()) {
      throw new ApiError('Backend returned an empty response body.', {
        code: 'EMPTY_RESPONSE',
        status: response.status,
      });
    }

    try {
      return JSON.parse(rawText);
    } catch {
      throw new ApiError('Backend returned invalid JSON. Verify Lambda #2 Function URL response format.', {
        code: 'INVALID_JSON',
        status: response.status,
      });
    }
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err.name === 'AbortError') {
      throw new ApiError('Request timed out after 20 seconds. Lambda may be cold-starting or unreachable.', {
        code: 'TIMEOUT',
      });
    }
    throw new ApiError(
      'Unable to reach the backend Function URL. Check CORS headers, network connectivity, and VITE_API_URL.',
      { code: 'NETWORK_ERROR', details: err.message }
    );
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Fetches latest environmental snapshot from DynamoDB `WinterWiseData`
 * (via Lambda #2 Function URL when live, or mockApi when VITE_USE_MOCK_API=true).
 */
export async function fetchLatestConditions(groundId) {
  if (ENV.useMockApi) {
    return mockFetchConditions(groundId);
  }
  const baseUrl = assertLiveEndpoint();
  // PROPOSED route — confirm with backend/analyze/ owner (GET query vs POST action).
  const url = `${baseUrl}?groundId=${encodeURIComponent(groundId)}`;
  const data = await requestJson(url, { method: 'GET' });
  const record = data.record || data;
  if (!record || !record.groundId) {
    throw new ApiError('Response is missing required DynamoDB ground record fields.', {
      code: 'SCHEMA_MISMATCH',
    });
  }
  return {
    record,
    feelsLikeC: data.feelsLikeC ?? null,
    hourlyForecast: Array.isArray(data.hourlyForecast) ? data.hourlyForecast : [],
    isMockPreview: false,
  };
}

/**
 * Requests AI activity risk analysis from Lambda #2 (`AnalyzeActivity` + Gemini).
 * Payload and response follow the PROPOSED contract in frontend/API_CONTRACT.md.
 */
export async function analyzeActivity(payload) {
  if (ENV.useMockApi) {
    return mockAnalyzeActivity(payload);
  }
  const baseUrl = assertLiveEndpoint();
  const data = await requestJson(baseUrl, {
    method: 'POST',
    body: JSON.stringify({
      action: 'analyze',
      ...payload,
    }),
  });
  const parsedRiskScore =
    data && data.riskScore !== null && data.riskScore !== undefined
      ? Number(data.riskScore)
      : NaN;
  const hasValidStatus =
    typeof data?.recommendationStatus === 'string' &&
    data.recommendationStatus.trim().length > 0;
  if (!data || typeof data !== 'object' || !Number.isFinite(parsedRiskScore) || !hasValidStatus) {
    throw new ApiError(
      'Analysis response is missing required numeric "riskScore" or string "recommendationStatus" fields.',
      { code: 'SCHEMA_MISMATCH' }
    );
  }
  return { ...data, riskScore: parsedRiskScore, isMockPreview: false };
}

/**
 * Sends a conversational query to Ask WinterWise (Lambda #2 + Gemini).
 * Marked pending confirmation in frontend/API_CONTRACT.md.
 */
export async function askWinterWise(payload) {
  if (ENV.useMockApi) {
    return mockAskWinterWise(payload);
  }
  const baseUrl = assertLiveEndpoint();
  const data = await requestJson(baseUrl, {
    method: 'POST',
    body: JSON.stringify({
      action: 'chat',
      ...payload,
    }),
  });
  if (!data || typeof data.reply !== 'string') {
    throw new ApiError('Chat response is missing expected "reply" string.', {
      code: 'SCHEMA_MISMATCH',
    });
  }
  return { ...data, isMockPreview: false };
}
