/**
 * Mirrors backend/ingest/lambda_function.py -> _compute_confidence()
 * score = max(0, min(100, round(100 - (0.5 * age_minutes) - (5 * distance_km))))
 */
export function computeConfidence(ageMinutes, distanceKm) {
  const age = Number.isFinite(Number(ageMinutes)) ? Number(ageMinutes) : 0;
  const dist = Number.isFinite(Number(distanceKm)) ? Number(distanceKm) : 0;
  const score = Math.max(0, Math.min(100, Math.round(100 - 0.5 * age - 5 * dist)));

  let label = 'LOW';
  if (score >= 75) {
    label = 'HIGH';
  } else if (score >= 40) {
    label = 'MODERATE';
  }
  return { score, label };
}

export function getConfidenceMeta(label) {
  switch (String(label || '').toUpperCase()) {
    case 'HIGH':
      return {
        label: 'HIGH',
        text: 'High air-quality data reliability',
        badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
        dotClass: 'bg-emerald-400',
        barClass: 'bg-emerald-400',
      };
    case 'MODERATE':
      return {
        label: 'MODERATE',
        text: 'Moderate data reliability',
        badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
        dotClass: 'bg-amber-400',
        barClass: 'bg-amber-400',
      };
    case 'LOW':
    case 'VERY_LOW':
      return {
        label: String(label).toUpperCase() === 'VERY_LOW' ? 'VERY LOW' : 'LOW',
        text: 'Stale or low-reliability reading',
        badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-400/30',
        dotClass: 'bg-rose-400',
        barClass: 'bg-rose-400',
      };
    case 'UNAVAILABLE':
    case '':
      return {
        label: 'UNAVAILABLE',
        text: 'Confidence score unavailable',
        badgeClass: 'bg-slate-500/15 text-slate-300 border-slate-400/30',
        dotClass: 'bg-slate-400',
        barClass: 'bg-slate-500',
      };
    default:
      return {
        label: String(label).toUpperCase(),
        text: 'Data reliability status',
        badgeClass: 'bg-slate-500/15 text-slate-300 border-slate-400/30',
        dotClass: 'bg-slate-400',
        barClass: 'bg-slate-500',
      };
  }
}
