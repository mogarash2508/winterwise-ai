import { ShieldCheck, ShieldAlert, ShieldOff } from 'lucide-react';
import { getConfidenceMeta } from '../../utils/confidence';

export default function ConfidenceBadge({ score, label, compact = false }) {
  const meta = getConfidenceMeta(label);
  const Icon =
    meta.label === 'HIGH' ? ShieldCheck : meta.label === 'MODERATE' ? ShieldAlert : ShieldOff;

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium tracking-wide ${meta.badgeClass}`}
      title={`${meta.text} — Clear Air Confidence score ${score ?? '—'}/100`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      <span className="font-mono tabular-nums">{score ?? '—'}</span>
      {!compact && <span className="text-[11px] opacity-85">· {meta.label}</span>}
    </span>
  );
}
