import { useState } from 'react';
import {
  CalendarCheck2,
  MapPin,
  Clock,
  AlertTriangle,
  RefreshCw,
  Trash2,
  Plus,
} from 'lucide-react';
import StatusBadge from '../common/StatusBadge';
import ConfidenceBadge from '../common/ConfidenceBadge';
import EmptyState from '../common/EmptyState';
import { formatShortDate, formatUtcToLocalTime, getRiskMeta } from '../../utils/formatters';

export default function ScheduleView({
  items,
  onRemove,
  onRefreshItem,
  refreshingId,
  onAddNew,
}) {
  const [filter, setFilter] = useState('all');

  const filtered = items.filter((item) => {
    if (filter === 'changes') return item.weatherChanged;
    if (filter === 'advisory') {
      return ['CAUTION', 'DELAY', 'INSUFFICIENT_DATA', 'AVOID', 'LOW_CONFIDENCE'].includes(
        String(item.recommendationStatus).toUpperCase()
      );
    }
    return true;
  });

  const recommendedCount = items.filter((i) =>
    ['GO', 'RECOMMENDED'].includes(String(i.recommendationStatus).toUpperCase())
  ).length;
  const changesCount = items.filter((i) => i.weatherChanged).length;

  return (
    <div className="space-y-6 animate-fade-up">
      {/* Top KPI Summary */}
      <div className="grid grid-cols-3 gap-3 sm:gap-4">
        <div className="glass-panel rounded-2xl p-4 sm:p-5">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Planned</p>
          <p className="mt-1 font-mono text-2xl font-bold text-white tabular-nums sm:text-3xl">
            {items.length}
          </p>
        </div>
        <div className="glass-panel rounded-2xl p-4 sm:p-5">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Recommended</p>
          <p className="mt-1 font-mono text-2xl font-bold text-emerald-300 tabular-nums sm:text-3xl">
            {recommendedCount}
          </p>
        </div>
        <div className="glass-panel rounded-2xl p-4 sm:p-5">
          <p className="text-[11px] uppercase tracking-wider text-slate-400">Weather Shifts</p>
          <p className="mt-1 font-mono text-2xl font-bold text-amber-300 tabular-nums sm:text-3xl">
            {changesCount}
          </p>
        </div>
      </div>

      {/* Filters & Action */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-sky-200/10 bg-navy-950/60 p-1">
          {[
            { id: 'all', label: `All (${items.length})` },
            { id: 'changes', label: `Shifts (${changesCount})` },
            { id: 'advisory', label: 'Advisories' },
          ].map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                filter === f.id
                  ? 'bg-aurora-cyan/20 text-aurora-cyan ring-1 ring-aurora-cyan/30'
                  : 'text-slate-400 hover:text-slate-200'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>

        <button type="button" onClick={onAddNew} className="btn-primary text-xs sm:text-sm">
          <Plus className="h-4 w-4" />
          Plan Activity
        </button>
      </div>

      {/* List */}
      {filtered.length === 0 ? (
        <EmptyState
          icon={CalendarCheck2}
          title={items.length === 0 ? 'Your schedule is clear' : 'No activities match this filter'}
          description={
            items.length === 0
              ? 'Analyze an activity in the Activity Planner and save it here to track latest recommendations and weather-related changes.'
              : 'Switch back to All to inspect every planned winter activity.'
          }
          action={
            items.length === 0 ? (
              <button type="button" onClick={onAddNew} className="btn-primary">
                <Plus className="h-4 w-4" />
                Plan your first activity
              </button>
            ) : (
              <button type="button" onClick={() => setFilter('all')} className="btn-ghost">
                Show all activities
              </button>
            )
          }
        />
      ) : (
        <div className="space-y-4">
          {filtered.map((item) => {
            const riskMeta = getRiskMeta(item.riskScore);
            const isRefreshing = refreshingId === item.id;
            return (
              <article
                key={item.id}
                className={`glass-panel glass-panel-hover rounded-2xl p-5 ${
                  item.weatherChanged ? 'border-amber-400/35' : ''
                }`}
              >
                {item.weatherChanged && (
                  <div className="mb-4 flex items-start gap-2 rounded-xl border border-amber-400/30 bg-amber-500/12 px-3.5 py-2.5 text-xs text-amber-100">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" />
                    <div>
                      <span className="font-semibold text-amber-200">Weather shift detected: </span>
                      {item.changeSummary || 'Latest environmental reading changed risk conditions.'}
                    </div>
                  </div>
                )}

                <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                  <div className="min-w-0 flex-1 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-display text-lg font-semibold text-white">
                        {item.activityLabel}
                      </h3>
                      <StatusBadge status={item.recommendationStatus} size="sm" />
                      <ConfidenceBadge
                        score={item.confidenceScore}
                        label={item.confidenceLabel}
                        compact
                      />
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
                      <span className="inline-flex items-center gap-1">
                        <MapPin className="h-3.5 w-3.5 text-aurora-cyan" />
                        {item.groundName}
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono">
                        <Clock className="h-3.5 w-3.5 text-sky-300" />
                        {formatShortDate(item.date)} · {item.startTime} ({item.durationMinutes} min)
                      </span>
                    </div>

                    <p className="text-xs leading-relaxed text-slate-300">{item.weatherNote}</p>
                  </div>

                  <div className="flex flex-wrap items-center gap-4 border-t border-white/[0.08] pt-3 lg:border-t-0 lg:pt-0">
                    <div className="min-w-[88px] text-left lg:text-right">
                      <p className="text-[10px] uppercase tracking-wider text-slate-500">
                        Risk Score
                      </p>
                      <p className={`font-mono text-2xl font-bold tabular-nums ${riskMeta.textClass}`}>
                        {item.riskScore !== null && item.riskScore !== undefined
                          ? item.riskScore
                          : '—'}
                        {item.riskScore !== null && item.riskScore !== undefined && (
                          <span className="text-xs font-normal text-slate-500">/100</span>
                        )}
                      </p>
                      <p className="font-mono text-[10px] text-slate-500">
                        Updated {formatUtcToLocalTime(item.updatedAt)}
                      </p>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => onRefreshItem(item)}
                        disabled={isRefreshing}
                        title="Re-analyze with latest ground conditions"
                        className="btn-ghost px-3 py-2 text-xs"
                      >
                        <RefreshCw className={`h-3.5 w-3.5 ${isRefreshing ? 'animate-spin' : ''}`} />
                        Refresh
                      </button>
                      <button
                        type="button"
                        onClick={() => onRemove(item.id)}
                        aria-label={`Remove ${item.activityLabel} from schedule`}
                        className="flex h-9 w-9 items-center justify-center rounded-xl border border-white/10 text-slate-400 transition hover:border-rose-400/35 hover:bg-rose-500/10 hover:text-rose-300"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
