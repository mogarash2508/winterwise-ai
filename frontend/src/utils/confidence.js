function toOptionalFiniteNumber(value) {
  if (value === null || value === undefined || typeof value === 'boolean') {
    return null;
  }
  if (typeof value === 'string' && value.trim() === '') {
    return null;
  }
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
}

/**
 * Demo/mock-only helper mirroring Lambda #1's ingest heuristic:
 * score = max(0, min(100, round(100 - (0.5 * age_minutes) - (5 * distance_km))))
 *
 * Note: Live Lambda #2 does NOT use this formula or any physical station distance;
 * it calculates Clear Air Confidence from air-quality freshness, completeness, and provenance.
 * When `distanceKm` is unavailable (`null`/`undefined`), no distance penalty is applied.
 */
export function computeConfidence(ageMinutes, distanceKm) {
  const age = toOptionalFiniteNumber(ageMinutes);
  const dist = toOptionalFiniteNumber(distanceKm);
  const agePenalty = age !== null ? 0.5 * age : 0;
  const distancePenalty = dist !== null ? 5 * dist : 0;
  const score = Math.max(0, Math.min(100, Math.round(100 - agePenalty - distancePenalty)));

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
