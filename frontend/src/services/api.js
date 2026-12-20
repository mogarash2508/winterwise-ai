import { ENV } from '../config/env';
import {
  mockFetchConditions,
  mockAnalyzeActivity,
  mockAskWinterWise,
} from './mockApi';
import {
  adaptLambdaToConditions,
  adaptLambdaToAnalysis,
  adaptLambdaToChatReply,
  toFiniteNumberOrNull,
} from './responseAdapter';

/**
 * Centralized API service layer for WinterWise AI.
 *
 * - Reads base URL from `import.meta.env.VITE_API_URL`.
 * - Controlled cleanly via `VITE_USE_MOCK_API` ("true" | "false").
 * - Live mode uses AWS Lambda #2 POST-only endpoint with exact contract:
 *     { groundId, activity, simulateStale, userQuestion }
 * - STRICT ISOLATION: Never falls back to mock data when live requests fail.
 * - Never coerces `null` scores/metrics into `0`.
 * - No AWS credentials or Gemini API keys live anywhere in frontend code.
 */

const REQUEST_TIMEOUT_MS = 25_000;
export const MAX_USER_QUESTION_LENGTH = 300;
const ALLOWED_DECISION_STATUSES = new Set([
  'GO',
  'CAUTION',
  'DELAY',
  'INSUFFICIENT_DATA',
]);

export class ApiError extends Error {
  constructor(message, { code = 'API_ERROR', status = null, details = null, requestId = null } = {}) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.details = details;
    this.requestId = requestId;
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

function parseErrorPayload(rawText, status) {
  let message = `Request failed with HTTP ${status}.`;
  let code = 'HTTP_ERROR';
  let details = null;
  let requestId = null;

  try {
    const errJson = rawText ? JSON.parse(rawText) : null;
    if (errJson && typeof errJson === 'object') {
      if (typeof errJson.requestId === 'string') {
        requestId = errJson.requestId;
      }
      if (errJson.error && typeof errJson.error === 'object') {
        if (typeof errJson.error.code === 'string' && errJson.error.code.trim()) {
          code = errJson.error.code;
        }
        if (typeof errJson.error.message === 'string' && errJson.error.message.trim()) {
          message = errJson.error.message;
        }
        if (Array.isArray(errJson.error.details) && errJson.error.details.length > 0) {
          details = errJson.error.details;
        }
      } else if (typeof errJson.error === 'string' && errJson.error.trim()) {
        message = errJson.error;
      } else if (typeof errJson.message === 'string' && errJson.message.trim()) {
        message = errJson.message;
      }
    }
  } catch {
    // Non-JSON error body; keep generic HTTP status message
  }

  return new ApiError(message, { code, status, details, requestId });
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
      throw parseErrorPayload(rawText, response.status);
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
      throw new ApiError(
        'Backend returned invalid JSON. Verify Lambda #2 Function URL response format.',
        { code: 'INVALID_JSON', status: response.status }
      );
    }
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err.name === 'AbortError') {
      throw new ApiError(
        `Request timed out after ${REQUEST_TIMEOUT_MS / 1000} seconds. Lambda may be cold-starting or unreachable.`,
        { code: 'TIMEOUT' }
      );
    }
    throw new ApiError(
      'Unable to reach the backend Function URL. Check CORS headers, network connectivity, and VITE_API_URL.',
      { code: 'NETWORK_ERROR', details: err.message }
    );
  } finally {
    clearTimeout(timer);
  }
}

function validateLambdaAnalyzeResponse(data) {
  if (!data || typeof data !== 'object') {
    throw new ApiError('Lambda response must be a JSON object.', {
      code: 'SCHEMA_MISMATCH',
    });
  }
  const status =
    typeof data?.decision?.status === 'string'
      ? data.decision.status.trim().toUpperCase()
      : '';
  if (!ALLOWED_DECISION_STATUSES.has(status)) {
    throw new ApiError(
      'Lambda response is missing a valid decision.status (expected GO, CAUTION, DELAY, or INSUFFICIENT_DATA).',
      {
        code: 'SCHEMA_MISMATCH',
        requestId: typeof data.requestId === 'string' ? data.requestId : null,
      }
    );
  }
  const winterRisk = data?.scores?.winterRisk;
  const confidence = data?.scores?.confidence;
  if (!winterRisk || typeof winterRisk !== 'object' || !confidence || typeof confidence !== 'object') {
    throw new ApiError(
      'Lambda response is missing required scores.winterRisk or scores.confidence objects.',
      {
        code: 'SCHEMA_MISMATCH',
        requestId: typeof data.requestId === 'string' ? data.requestId : null,
      }
    );
  }
  // Allow null values (INSUFFICIENT_DATA / unavailable confidence); reject malformed non-null values.
  if (winterRisk.value !== null && winterRisk.value !== undefined && toFiniteNumberOrNull(winterRisk.value) === null) {
    throw new ApiError('Lambda response has invalid non-numeric scores.winterRisk.value.', {
      code: 'SCHEMA_MISMATCH',
      requestId: typeof data.requestId === 'string' ? data.requestId : null,
    });
  }
  if (confidence.value !== null && confidence.value !== undefined && toFiniteNumberOrNull(confidence.value) === null) {
    throw new ApiError('Lambda response has invalid non-numeric scores.confidence.value.', {
      code: 'SCHEMA_MISMATCH',
      requestId: typeof data.requestId === 'string' ? data.requestId : null,
    });
  }
}

function buildLambdaRequestBody({
  groundId,
  activity,
  simulateStale = false,
  userQuestion = null,
}) {
  const normalizedQuestion =
    typeof userQuestion === 'string' && userQuestion.trim().length > 0
      ? userQuestion.trim()
      : null;

  if (normalizedQuestion && normalizedQuestion.length > MAX_USER_QUESTION_LENGTH) {
    throw new ApiError(
      `Question must be ${MAX_USER_QUESTION_LENGTH} characters or fewer.`,
      { code: 'INVALID_REQUEST' }
    );
  }

  return {
    groundId,
    activity,
    simulateStale: Boolean(simulateStale),
    userQuestion: normalizedQuestion,
  };
}

async function invokeLambdaAnalyze(requestParams) {
  const baseUrl = assertLiveEndpoint();
  const body = buildLambdaRequestBody(requestParams);
  const data = await requestJson(baseUrl, {
    method: 'POST',
    body: JSON.stringify(body),
  });
  validateLambdaAnalyzeResponse(data);
  return data;
}

/**
 * Fetches latest environmental snapshot from AWS Lambda #2.
 * In live mode, Lambda #2 is POST-only and requires `groundId` + `activity`,
 * so this also returns the normalized `analysis` to avoid redundant Gemini calls.
 */
export async function fetchLatestConditions(
  groundId,
  { activity = 'walking', simulateStale = false, plannedWindow = null } = {}
) {
  if (ENV.useMockApi) {
    return mockFetchConditions(groundId);
  }
  const data = await invokeLambdaAnalyze({
    groundId,
    activity,
    simulateStale,
    userQuestion: null,
  });
  const conditions = adaptLambdaToConditions(data);
  const analysis = adaptLambdaToAnalysis(data, plannedWindow || { activity });
  return {
    ...conditions,
    analysis,
  };
}

/**
 * Requests deterministic risk scoring + AI explanation from Lambda #2 (`AnalyzeActivity`).
 * Extra planner metadata (date, startTime, durationMinutes) is kept client-side only
 * and NOT sent to Lambda #2 because the confirmed contract accepts only
 * { groundId, activity, simulateStale, userQuestion }.
 */
export async function analyzeActivity(payload) {
  if (ENV.useMockApi) {
    return mockAnalyzeActivity(payload);
  }
  const data = await invokeLambdaAnalyze({
    groundId: payload?.groundId,
    activity: payload?.activity,
    simulateStale: payload?.simulateStale,
    userQuestion: payload?.userQuestion ?? null,
  });
  return adaptLambdaToAnalysis(data, {
    activity: payload?.activity,
    date: payload?.date,
    startTime: payload?.startTime,
    durationMinutes: payload?.durationMinutes,
  });
}

/**
 * Sends a single-turn grounded question to Lambda #2 via `userQuestion`.
 * Chat uses the exact same POST endpoint and response adapter.
 */
export async function askWinterWise(payload) {
  if (ENV.useMockApi) {
    return mockAskWinterWise(payload);
  }
  const data = await invokeLambdaAnalyze({
    groundId: payload?.groundId,
    activity: payload?.context?.selectedActivity || payload?.activity || 'walking',
    simulateStale: payload?.simulateStale,
    userQuestion: payload?.userQuestion ?? payload?.message ?? null,
  });
  const chatReply = adaptLambdaToChatReply(data);
  if (!chatReply.reply) {
    throw new ApiError(
      'Lambda response did not include ai.answer or ai.explanation text.',
      { code: 'SCHEMA_MISMATCH', requestId: chatReply.requestId }
    );
  }
  return chatReply;
}
