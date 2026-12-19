import { getStatusBadgeStyle } from '../../utils/formatters';

export default function StatusBadge({ status, label, size = 'md' }) {
  const style = getStatusBadgeStyle(status, label);
  const sizeClass =
    size === 'sm' ? 'px-2 py-0.5 text-[11px]' : 'px-3 py-1 text-xs';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border font-semibold ${sizeClass} ${style.className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
      {style.label}
    </span>
  );
}
