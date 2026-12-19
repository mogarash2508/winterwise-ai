export function formatTemp(value, unit = '°C') {
  if (value === null || value === undefined || value === '' || typeof value === 'boolean') {
    return '—';
  }
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return `${num.toFixed(1)}${unit}`;
}

export function formatVisibilityKm(visibilityM) {
  if (
    visibilityM === null ||
    visibilityM === undefined ||
    visibilityM === '' ||
    typeof visibilityM === 'boolean'
  ) {
    return '—';
  }
  const num = Number(visibilityM);
  if (!Number.isFinite(num)) return '—';
  return `${(num / 1000).toFixed(1)} km`;
}

export function formatUtcToLocalTime(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export function formatShortDate(dateStr) {
  if (!dateStr) return '—';
  const parsed = new Date(`${dateStr}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return parsed.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
}

export function getTodayInputDate() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, '0');
  const d = String(now.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function getAqiCategory(aqi) {
  if (aqi === null || aqi === undefined || aqi === '' || typeof aqi === 'boolean') {
    return { label: 'Unknown', color: 'text-slate-400' };
  }
  const val = Number(aqi);
  if (!Number.isFinite(val)) return { label: 'Unknown', color: 'text-slate-400' };
  if (val <= 50) return { label: 'Good', color: 'text-emerald-300' };
  if (val <= 100) return { label: 'Moderate', color: 'text-amber-300' };
  if (val <= 150) return { label: 'Sensitive', color: 'text-orange-300' };
  return { label: 'Unhealthy', color: 'text-rose-300' };
}

export function getRiskMeta(score) {
  if (score === null || score === undefined || score === '' || typeof score === 'boolean') {
    return { level: 'UNKNOWN', color: '#64748b', textClass: 'text-slate-400' };
  }
  const s = Number(score);
  if (!Number.isFinite(s)) {
    return { level: 'UNKNOWN', color: '#64748b', textClass: 'text-slate-400' };
  }
  if (s <= 35) return { level: 'LOW', color: '#34d399', textClass: 'text-emerald-300' };
  if (s <= 65) return { level: 'MODERATE', color: '#fbbf24', textClass: 'text-amber-300' };
  return { level: 'HIGH', color: '#fb7185', textClass: 'text-rose-300' };
}

export function getStatusBadgeStyle(status, labelOverride = null) {
  switch (String(status || '').toUpperCase()) {
    case 'GO':
      return {
        label: labelOverride || 'Safe to Proceed',
        className: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
        dot: 'bg-emerald-400',
      };
    case 'RECOMMENDED':
      return {
        label: labelOverride || 'Recommended',
        className: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
        dot: 'bg-emerald-400',
      };
    case 'CAUTION':
      return {
        label: labelOverride || 'Proceed with Caution',
        className: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
        dot: 'bg-amber-400',
      };
    case 'DELAY':
      return {
        label: labelOverride || 'Delay Outdoor Activity',
        className: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
        dot: 'bg-rose-400',
      };
    case 'AVOID':
      return {
        label: labelOverride || 'Avoid Window',
        className: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
        dot: 'bg-rose-400',
      };
    case 'INSUFFICIENT_DATA':
      return {
        label: labelOverride || 'Insufficient Data',
        className: 'bg-slate-500/15 text-slate-200 border-slate-400/35',
        dot: 'bg-slate-300',
      };
    case 'LOW_CONFIDENCE':
      return {
        label: labelOverride || 'Low Data Confidence',
        className: 'bg-orange-500/15 text-orange-300 border-orange-400/30',
        dot: 'bg-orange-400',
      };
    default:
      return {
        label: labelOverride || status || 'Pending',
        className: 'bg-slate-500/15 text-slate-300 border-slate-400/30',
        dot: 'bg-slate-400',
      };
  }
}
