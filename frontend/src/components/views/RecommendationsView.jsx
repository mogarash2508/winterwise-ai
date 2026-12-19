import {
  Sparkles,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ArrowRightLeft,
  CalendarPlus,
  MessageSquareText,
  RefreshCw,
  Check,
  Compass,
} from 'lucide-react';
import RiskGauge from '../common/RiskGauge';
import StatusBadge from '../common/StatusBadge';
import ConfidenceBadge from '../common/ConfidenceBadge';
import EmptyState from '../common/EmptyState';
import SkeletonLoader from '../common/SkeletonLoader';
import { formatShortDate, formatTemp, formatVisibilityKm, getRiskMeta } from '../../utils/formatters';

export default function RecommendationsView({
  analysis,
  analyzing,
  onRerun,
  onAddToSchedule,
  isAddedToSchedule,
  onAskFollowUp,
  onPlanTiming,
  onTryAlternative,
  onGoToPlanner,
}) {
  if (analyzing) {
    return <SkeletonLoader variant="analysis" />;
  }

  if (!analysis) {
    return (
      <div className="animate-fade-up">
        <EmptyState
          icon={Sparkles}
          title="No AI analysis yet"
          description="Pick an activity, date, and start time in the Activity Planner to generate a tailored Winter Risk Score, precautions, and safer timing suggestions."
          action={
            <div className="flex flex-wrap justify-center gap-3">
              <button type="button" onClick={onGoToPlanner} className="btn-primary">
                <Compass className="h-4 w-4" />
                Open Activity Planner
              </button>
              <button type="button" onClick={onRerun} className="btn-ghost">
                Quick Analyze Current Ground
              </button>
            </div>
          }
        />
      </div>
    );
  }

  const metrics = analysis.metrics || {};

  return (
    <div className="space-y-6 animate-fade-up">
      {/* Stale Data Warning */}
      {analysis.staleWarning && (
        <div
          role="alert"
          className="flex items-start gap-3 rounded-2xl border border-rose-400/35 bg-rose-500/12 p-4 text-rose-100"
        >
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
          <div>
            <p className="text-sm font-semibold text-white">Stale Data Confidence Advisory</p>
            <p className="mt-0.5 text-xs leading-relaxed text-rose-100/90">
              {analysis.staleWarning}
            </p>
          </div>
        </div>
      )}

      {/* Hero Recommendation Panel */}
      <section className="glass-panel relative overflow-hidden rounded-3xl p-6 sm:p-8">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 -top-24 h-64 w-64 rounded-full bg-aurora-cyan/12 blur-3xl"
        />
        <div className="relative flex flex-col gap-7 lg:flex-row lg:items-center">
          <div className="flex justify-center lg:justify-start">
            <RiskGauge score={analysis.riskScore} label="Winter Risk Score" size={172} />
          </div>

          <div className="flex-1 min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <StatusBadge status={analysis.recommendationStatus} />
              <ConfidenceBadge
                score={analysis.confidenceScore}
                label={analysis.confidenceLabel}
              />
              {analysis.isMockPreview && (
                <span className="rounded-full border border-indigo-400/25 bg-indigo-500/10 px-2.5 py-1 text-[11px] font-medium text-indigo-200">
                  Mock Preview · Pending Lambda #2
                </span>
              )}
            </div>

            <h2 className="mt-4 font-display text-2xl font-bold tracking-tight text-white sm:text-3xl">
              {analysis.activityLabel} at {analysis.groundName}
            </h2>

            <p className="mt-1 font-mono text-xs text-sky-300">
              {formatShortDate(analysis.plannedWindow?.date)} · {analysis.plannedWindow?.startTime} ·{' '}
              {analysis.plannedWindow?.durationMinutes} min
            </p>

            <p className="mt-4 max-w-2xl text-sm leading-relaxed text-slate-200">
              {analysis.summary}
            </p>

            <div className="mt-6 flex flex-wrap gap-3">
              <button
                type="button"
                onClick={onAddToSchedule}
                disabled={isAddedToSchedule}
                className={`btn-primary ${
                  isAddedToSchedule ? 'opacity-80 cursor-default' : ''
                }`}
              >
                {isAddedToSchedule ? (
                  <>
                    <Check className="h-4 w-4" />
                    Saved to Schedule
                  </>
                ) : (
                  <>
                    <CalendarPlus className="h-4 w-4" />
                    Add to My Schedule
                  </>
                )}
              </button>
              <button type="button" onClick={onAskFollowUp} className="btn-ghost">
                <MessageSquareText className="h-4 w-4 text-aurora-cyan" />
                Ask Follow-up
              </button>
              <button type="button" onClick={onRerun} className="btn-ghost">
                <RefreshCw className="h-4 w-4" />
                Re-analyze
              </button>
            </div>
          </div>
        </div>
      </section>

      {/* Impact Explanation + Snapshot Metrics */}
      <section className="grid gap-5 lg:grid-cols-12">
        <div className="glass-panel rounded-2xl p-6 lg:col-span-7">
          <h3 className="font-display text-base font-semibold text-white">
            Weather Impact Explanation
          </h3>
          <p className="mt-3 text-sm leading-relaxed text-slate-300">
            {analysis.weatherImpact}
          </p>

          <div className="mt-5 grid grid-cols-2 gap-3 border-t border-white/[0.08] pt-4 sm:grid-cols-4">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Temp</p>
              <p className="mt-0.5 font-mono text-base font-semibold text-white">
                {formatTemp(metrics.tempC)}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Visibility</p>
              <p className="mt-0.5 font-mono text-base font-semibold text-white">
                {formatVisibilityKm(metrics.visibilityM)}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">Wind</p>
              <p className="mt-0.5 font-mono text-base font-semibold text-white">
                {metrics.windSpeedKmh !== undefined ? `${metrics.windSpeedKmh} km/h` : '—'}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">US AQI</p>
              <p className="mt-0.5 font-mono text-base font-semibold text-white">
                {metrics.aqi ?? '—'}
              </p>
            </div>
          </div>
        </div>

        {/* Precautions */}
        <div className="glass-panel rounded-2xl p-6 lg:col-span-5">
          <h3 className="font-display text-base font-semibold text-white">
            Recommended Precautions
          </h3>
          <ul className="mt-4 space-y-3">
            {(analysis.precautions || []).map((item, idx) => (
              <li key={idx} className="flex items-start gap-2.5 text-sm text-slate-300">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-aurora-cyan" />
                <span className="leading-relaxed">{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* Better Timings & Alternatives */}
      <section className="grid gap-5 lg:grid-cols-2">
        <div className="glass-panel rounded-2xl p-6">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-aurora-cyan" />
            <h3 className="font-display text-base font-semibold text-white">
              Better Activity Timings
            </h3>
          </div>
          <div className="mt-4 space-y-3">
            {(analysis.betterTimings || []).map((slot, idx) => {
              const riskMeta = getRiskMeta(slot.riskScore);
              return (
                <div
                  key={idx}
                  className="rounded-xl border border-white/[0.08] bg-navy-950/50 p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-sm font-semibold text-white">
                      {slot.window}
                    </span>
                    <span className={`font-mono text-xs font-semibold ${riskMeta.textClass}`}>
                      Risk {slot.riskScore}/100
                    </span>
                  </div>
                  <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/[0.08]">
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${slot.riskScore}%`, backgroundColor: riskMeta.color }}
                    />
                  </div>
                  <p className="mt-2.5 text-xs leading-relaxed text-slate-400">{slot.reason}</p>
                  <button
                    type="button"
                    onClick={() => onPlanTiming(slot.window.split('–')[0].trim())}
                    className="mt-3 text-xs font-semibold text-aurora-cyan hover:text-sky-200 transition"
                  >
                    Switch plan to this window →
                  </button>
                </div>
              );
            })}
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-6">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="h-4 w-4 text-indigo-300" />
            <h3 className="font-display text-base font-semibold text-white">
              Alternative Suggestions
            </h3>
          </div>
          <div className="mt-4 space-y-3">
            {(analysis.alternatives || []).map((alt, idx) => (
              <div
                key={idx}
                className="rounded-xl border border-white/[0.08] bg-navy-950/50 p-4"
              >
                <p className="font-display text-sm font-semibold text-white">{alt.label}</p>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{alt.reason}</p>
                <button
                  type="button"
                  onClick={() => onTryAlternative(alt.activity)}
                  className="mt-3 text-xs font-semibold text-indigo-300 hover:text-indigo-200 transition"
                >
                  Analyze this alternative →
                </button>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}
