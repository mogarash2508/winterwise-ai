/**
 * Canonical client-side route mapping for WinterWise AI.
 *
 * Keeping active view state synchronized with `window.location.pathname`
 * ensures browser refresh (F5), direct links, and Back/Forward history
 * preserve the current page instead of resetting to Dashboard.
 */
export const TAB_PATHS = {
  dashboard: '/',
  planner: '/planner',
  recommendations: '/insights',
  chat: '/ask',
  schedule: '/schedule',
};

const PATH_ALIASES = {
  '/': 'dashboard',
  '/dashboard': 'dashboard',
  '/planner': 'planner',
  '/insights': 'recommendations',
  '/recommendations': 'recommendations',
  '/ask': 'chat',
  '/chat': 'chat',
  '/schedule': 'schedule',
};

function normalizePathname(pathname) {
  if (typeof pathname !== 'string' || !pathname.trim()) return '/';
  const cleaned = pathname.trim().toLowerCase().replace(/\/+$/, '');
  return cleaned || '/';
}

export function getTabFromPathname(pathname) {
  const normalized = normalizePathname(pathname);
  return PATH_ALIASES[normalized] || 'dashboard';
}

export function getPathForTab(tabId) {
  return TAB_PATHS[tabId] || '/';
}
