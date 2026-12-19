import {
  Footprints,
  Bike,
  Car,
  Trophy,
  GraduationCap,
  CalendarDays,
  Sparkles,
  Loader2,
  MapPin,
  Clock,
  Calendar,
  ShieldCheck,
  AlertTriangle,
} from 'lucide-react';
import { ACTIVITIES, DURATION_OPTIONS } from '../../constants/activities';
import { GROUNDS } from '../../constants/grounds';
import { formatTemp, formatVisibilityKm } from '../../utils/formatters';
import ConfidenceBadge from '../common/ConfidenceBadge';

const ICON_MAP = {
  Footprints,
  Bike,
  Car,
  Trophy,
  GraduationCap,
  CalendarDays,
};

export default function ActivityPlannerView({
  plan,
  onChangePlan,
  selectedGroundId,
  onGroundChange,
  simulateStale,
  onChangeSimulateStale,
  conditions,
  onAnalyze,
  analyzing,
}) {
  const record = conditions?.record;
  const isStale =
    record?.ingestConfidenceLabel === 'LOW' ||
    record?.ingestConfidenceLabel === 'VERY_LOW' ||
    Boolean(simulateStale);

  const handleSelectActivity = (act) => {
    onChangePlan({
      ...plan,
      activity: act.id,
      durationMinutes: act.defaultDuration,
    });
  };

  return (
    <div className="grid gap-6 lg:grid-cols-12 animate-fade-up">
      {/* Left: Activity Selection & Timing Form */}
      <div className="space-y-6 lg:col-span-8">
        <section className="glass-panel rounded-3xl p-5 sm:p-7">
          <div className="mb-5">
            <h2 className="font-display text-lg font-semibold text-white">
              1. Choose your activity
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              WinterWise weights visibility, wind chill, precipitation, and PM2.5 differently per activity.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {ACTIVITIES.map((act) => {
              const Icon = ICON_MAP[act.icon] || Footprints;
              const selected = plan.activity === act.id;
              return (
                <button
                  key={act.id}
                  type="button"
                  onClick={() => handleSelectActivity(act)}
                  className={`group flex flex-col items-start rounded-2xl border p-4 text-left transition-all duration-200 ${
                    selected
                      ? 'border-aurora-cyan/60 bg-gradient-to-br from-aurora-cyan/16 to-ice-500/5 shadow-cyanGlow'
                      : 'border-white/[0.08] bg-navy-950/45 hover:border-sky-300/30 hover:bg-navy-900/60'
                  }`}
                >
                  <div
                    className={`flex h-10 w-10 items-center justify-center rounded-xl transition ${
                      selected
                        ? 'bg-aurora-cyan text-navy-950'
                        : 'bg-white/[0.06] text-sky-300 group-hover:bg-aurora-cyan/15'
                    }`}
                  >
                    <Icon className="h-5 w-5" />
                  </div>
                  <p className="mt-3 font-display text-sm font-semibold text-white">
                    {act.label}
                  </p>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">
                    {act.description}
                  </p>
                  <span className="mt-2.5 text-[10px] font-medium uppercase tracking-wider text-sky-300/80">
                    {act.sensitivity}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        {/* Window & Ground Details */}
        <section className="glass-panel rounded-3xl p-5 sm:p-7">
          <div className="mb-5">
            <h2 className="font-display text-lg font-semibold text-white">
              2. Set your window & location
            </h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Select when and where you plan to head out.
            </p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label
                htmlFor="planner-ground"
                className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-300"
              >
                <MapPin className="h-3.5 w-3.5 text-aurora-cyan" />
                Ground Location
              </label>
              <select
                id="planner-ground"
                value={selectedGroundId}
                onChange={(e) => onGroundChange(e.target.value)}
                className="input-frost"
              >
                {GROUNDS.map((g) => (
                  <option key={g.groundId} value={g.groundId} className="bg-navy-900">
                    {g.groundName} ({g.distanceKm} km){g.isStaleDemo ? ' — Simulated Stale Demo' : ''}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="planner-date"
                className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-300"
              >
                <Calendar className="h-3.5 w-3.5 text-aurora-cyan" />
                Date
              </label>
              <input
                id="planner-date"
                type="date"
                value={plan.date}
                onChange={(e) => onChangePlan({ ...plan, date: e.target.value })}
                className="input-frost font-mono"
              />
            </div>

            <div>
              <label
                htmlFor="planner-time"
                className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-slate-300"
              >
                <Clock className="h-3.5 w-3.5 text-aurora-cyan" />
                Start Time
              </label>
              <input
                id="planner-time"
                type="time"
                value={plan.startTime}
                onChange={(e) => onChangePlan({ ...plan, startTime: e.target.value })}
                className="input-frost font-mono"
              />
            </div>

            <div className="sm:col-span-2">
              <p className="mb-2 text-xs font-medium text-slate-300">Duration</p>
              <div className="flex flex-wrap gap-2">
                {DURATION_OPTIONS.map((mins) => {
                  const active = Number(plan.durationMinutes) === mins;
                  return (
                    <button
                      key={mins}
                      type="button"
                      onClick={() => onChangePlan({ ...plan, durationMinutes: mins })}
                      className={`rounded-xl border px-3.5 py-2 font-mono text-xs font-medium transition ${
                        active
                          ? 'border-aurora-cyan bg-aurora-cyan/20 text-white ring-1 ring-aurora-cyan/30'
                          : 'border-white/[0.1] bg-navy-950/50 text-slate-400 hover:border-sky-300/30 hover:text-slate-100'
                      }`}
                    >
                      {mins >= 60 ? `${mins / 60}h${mins % 60 ? ` ${mins % 60}m` : ''}` : `${mins} min`}
                    </button>
                  );
                })}
              </div>
              <p className="mt-2 text-[11px] text-slate-500">
                Date, time, and duration are saved locally in My Schedule. Lambda #2 analyzes the latest reading for the selected ground and activity.
              </p>
            </div>

            <div className="sm:col-span-2">
              <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-white/[0.08] bg-navy-950/45 px-4 py-3 text-xs transition hover:border-aurora-cyan/35">
                <div>
                  <p className="font-semibold text-slate-200">Simulate Stale Air-Quality Reading</p>
                  <p className="mt-0.5 text-[11px] text-slate-400">
                    Sends <span className="font-mono text-sky-300">simulateStale: true</span> to test Clear Air Confidence downgrade without altering DynamoDB.
                  </p>
                </div>
                <input
                  type="checkbox"
                  checked={Boolean(simulateStale)}
                  onChange={(e) => onChangeSimulateStale(e.target.checked)}
                  className="h-4 w-4 accent-cyan-400"
                />
              </label>
            </div>
          </div>

          <div className="mt-7 flex flex-col gap-3 border-t border-white/[0.08] pt-5 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-slate-400">
              Computes Winter Risk Score, precautions, and safer alternatives.
            </p>
            <button
              type="button"
              onClick={onAnalyze}
              disabled={analyzing}
              className="btn-primary w-full sm:w-auto sm:min-w-[220px]"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Analyzing Conditions...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Analyze Activity
                </>
              )}
            </button>
          </div>
        </section>
      </div>

      {/* Right: Live Snapshot Summary */}
      <aside className="space-y-4 lg:col-span-4">
        <div className="glass-panel rounded-3xl p-5 sm:p-6">
          <div className="flex items-center justify-between gap-2">
            <h3 className="font-display text-sm font-semibold text-white">
              Live Ground Snapshot
            </h3>
            {record && (
              <ConfidenceBadge
                score={record.ingestConfidenceScore}
                label={record.ingestConfidenceLabel}
                compact
              />
            )}
          </div>

          {record ? (
            <>
              <p className="mt-1 text-xs text-slate-400">{record.groundName}</p>
              <div className="mt-5 space-y-3 border-t border-white/[0.08] pt-4 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Temperature</span>
                  <span className="font-mono font-semibold text-white">
                    {formatTemp(record.tempC)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Humidity</span>
                  <span className="font-mono text-slate-200">
                    {record.humidity !== null && record.humidity !== undefined ? `${record.humidity}%` : '—'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Wind Speed</span>
                  <span className="font-mono text-slate-200">
                    {record.windSpeedKmh !== null && record.windSpeedKmh !== undefined
                      ? `${record.windSpeedKmh} km/h`
                      : '—'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Visibility</span>
                  <span className="font-mono text-slate-200">
                    {formatVisibilityKm(record.visibilityM)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">
                    {record.aqiScale === 'us_aqi' ? 'US AQI' : 'AQI'} / PM2.5
                  </span>
                  <span className="font-mono text-slate-200">
                    {record.aqi !== null && record.aqi !== undefined ? record.aqi : '—'} ·{' '}
                    {record.pm25 !== null && record.pm25 !== undefined
                      ? `${record.pm25} ${record.pmUnit || 'ug/m3'}`
                      : '—'}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Reading Age</span>
                  <span className="font-mono text-slate-200">
                    {record.ageMinutes !== null && record.ageMinutes !== undefined
                      ? `${record.ageMinutes} min`
                      : '—'}
                  </span>
                </div>
              </div>

              {isStale ? (
                <div className="mt-5 flex items-start gap-2 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
                  <span>
                    Stale data demo active. Analyzing this ground triggers a Low Confidence warning.
                  </span>
                </div>
              ) : (
                <div className="mt-5 flex items-start gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/10 p-3 text-xs text-emerald-200">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-emerald-300" />
                  <span>
                    Clear Air Confidence is {record.ingestConfidenceLabel} ({record.ingestConfidenceScore}/100) — ready for analysis.
                  </span>
                </div>
              )}
            </>
          ) : (
            <p className="mt-4 text-xs text-slate-400">Loading ground metrics...</p>
          )}
        </div>

        <div className="glass-subtle rounded-2xl p-4 text-xs leading-relaxed text-slate-400">
          <p className="font-semibold text-slate-200">Lambda #2 Request Payload</p>
          <p className="mt-1">
            Matches confirmed POST contract (<span className="font-mono text-sky-300">AnalyzeActivity</span>).
          </p>
          <pre className="mt-3 overflow-x-auto rounded-xl bg-navy-950/70 p-3 font-mono text-[11px] text-sky-200">
{JSON.stringify(
  {
    groundId: selectedGroundId,
    activity: plan.activity,
    simulateStale: Boolean(simulateStale),
    userQuestion: null,
  },
  null,
  2
)}
          </pre>
        </div>
      </aside>
    </div>
  );
}
