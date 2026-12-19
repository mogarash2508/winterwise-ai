import { getRiskMeta } from '../../utils/formatters';

/**
 * Clean radial SVG gauge for Activity-Specific Winter Risk Score (0–100).
 * Never coerces `null` or `undefined` scores to `0`.
 */
export default function RiskGauge({
  score = null,
  levelOverride = null,
  label = 'Winter Risk',
  size = 164,
}) {
  const isAvailable =
    score !== null &&
    score !== undefined &&
    score !== '' &&
    typeof score !== 'boolean' &&
    Number.isFinite(Number(score));

  const clamped = isAvailable ? Math.max(0, Math.min(100, Number(score))) : null;
  const meta = getRiskMeta(clamped);
  const displayLevel = levelOverride || meta.level;
  const stroke = 12;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const arcFraction = 0.75; // 270 deg sweep
  const arcLength = circumference * arcFraction;
  const dashOffset =
    clamped !== null ? arcLength - (clamped / 100) * arcLength : arcLength;

  return (
    <div
      className="relative inline-flex items-center justify-center"
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="rotate-[135deg]"
        aria-label={
          clamped !== null
            ? `${label}: ${clamped} out of 100 (${displayLevel})`
            : `${label}: unavailable`
        }
      >
        <defs>
          <linearGradient id={`riskGrad-${size}`} x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" stopColor={meta.color} stopOpacity="0.65" />
            <stop offset="100%" stopColor={meta.color} stopOpacity="1" />
          </linearGradient>
        </defs>
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(148, 163, 184, 0.14)"
          strokeWidth={stroke}
          strokeDasharray={`${arcLength} ${circumference}`}
          strokeLinecap="round"
        />
        {clamped !== null && (
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke={`url(#riskGrad-${size})`}
            strokeWidth={stroke}
            strokeDasharray={`${arcLength} ${circumference}`}
            strokeDashoffset={dashOffset}
            strokeLinecap="round"
            style={{ transition: 'stroke-dashoffset 0.75s cubic-bezier(0.16, 1, 0.3, 1)' }}
          />
        )}
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center pt-1 text-center">
        <span className="font-mono text-4xl font-bold tracking-tight text-white tabular-nums">
          {clamped !== null ? clamped : '—'}
        </span>
        <span
          className={`mt-0.5 text-[11px] font-semibold uppercase tracking-[0.14em] ${meta.textClass}`}
        >
          {clamped !== null ? `${displayLevel} RISK` : 'NO SCORE'}
        </span>
        <span className="mt-1 text-[10px] text-slate-400">{label}</span>
      </div>
    </div>
  );
}
