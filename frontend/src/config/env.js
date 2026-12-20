/**
 * Safe frontend environment configuration.
 * Never place Gemini API keys or AWS secret credentials in frontend env vars.
 */

const rawUseMock = String(import.meta.env.VITE_USE_MOCK_API ?? 'true')
  .trim()
  .toLowerCase();

const rawApiUrl = String(import.meta.env.VITE_API_URL ?? '')
  .trim()
  .replace(/\/+$/, '');

export const ENV = {
  /** True when explicitly enabled (default: true for local development). */
  useMockApi: rawUseMock !== 'false',
  /** AWS Lambda #2 Function URL without trailing slash. */
  apiUrl: rawApiUrl,
  /** True if live backend URL is configured. */
  hasApiUrl: rawApiUrl.length > 0,
};
