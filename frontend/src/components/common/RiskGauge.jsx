import { getRiskMeta } from '../../utils/formatters';

/**
 * Clean radial SVG gauge for Activity-Specific Winter Risk Score (0–100).
 */
export default function RiskGauge({ score = 0, label = 'Winter Risk', size = 164 }) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0));
  const meta = getRiskMeta(clamped);
  const stroke = 12;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const arcFraction = 0.75; // 270 deg sweep
  const arcLength = circumference * arcFraction;
  const dashOffset = arcLength - (clamped / 100) * arcLength;

  return (
    <div className="relative inline-flex items-center justify-center" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="rotate-[135deg]"
        aria-label={`${label}: ${clamped} out of 100`}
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
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center pt-1 text-center">
        <span className="font-mono text-4xl font-bold tracking-tight text-white tabular-nums">
          {clamped}
        </span>
        <span className={`mt-0.5 text-[11px] font-semibold uppercase tracking-[0.14em] ${meta.textClass}`}>
          {meta.level} RISK
        </span>
        <span className="mt-1 text-[10px] text-slate-400">{label}</span>
      </div>
    </div>
  );
}
