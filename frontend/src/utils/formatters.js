export function formatTemp(value, unit = '°C') {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return `${Number(value).toFixed(1)}${unit}`;
}

export function formatVisibilityKm(visibilityM) {
  if (visibilityM === null || visibilityM === undefined || Number.isNaN(Number(visibilityM))) {
    return '—';
  }
  return `${(Number(visibilityM) / 1000).toFixed(1)} km`;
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
  const val = Number(aqi);
  if (!Number.isFinite(val)) return { label: 'Unknown', color: 'text-slate-400' };
  if (val <= 50) return { label: 'Good', color: 'text-emerald-300' };
  if (val <= 100) return { label: 'Moderate', color: 'text-amber-300' };
  if (val <= 150) return { label: 'Sensitive', color: 'text-orange-300' };
  return { label: 'Unhealthy', color: 'text-rose-300' };
}

export function getRiskMeta(score) {
  const s = Number(score);
  if (!Number.isFinite(s)) {
    return { level: 'UNKNOWN', color: '#94a3b8', textClass: 'text-slate-300' };
  }
  if (s <= 35) return { level: 'LOW', color: '#34d399', textClass: 'text-emerald-300' };
  if (s <= 65) return { level: 'MODERATE', color: '#fbbf24', textClass: 'text-amber-300' };
  return { level: 'HIGH', color: '#fb7185', textClass: 'text-rose-300' };
}

export function getStatusBadgeStyle(status) {
  switch (String(status || '').toUpperCase()) {
    case 'RECOMMENDED':
      return {
        label: 'Recommended',
        className: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
        dot: 'bg-emerald-400',
      };
    case 'CAUTION':
      return {
        label: 'Proceed with Caution',
        className: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
        dot: 'bg-amber-400',
      };
    case 'AVOID':
      return {
        label: 'Avoid Window',
        className: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
        dot: 'bg-rose-400',
      };
    case 'LOW_CONFIDENCE':
      return {
        label: 'Low Data Confidence',
        className: 'bg-orange-500/15 text-orange-300 border-orange-400/30',
        dot: 'bg-orange-400',
      };
    default:
      return {
        label: status || 'Pending',
        className: 'bg-slate-500/15 text-slate-300 border-slate-400/30',
        dot: 'bg-slate-400',
      };
  }
}
