import { Menu, MapPin, RefreshCw, ChevronDown } from 'lucide-react';
import { GROUNDS } from '../../constants/grounds';
import ConfidenceBadge from '../common/ConfidenceBadge';
import { formatUtcToLocalTime } from '../../utils/formatters';

const TAB_TITLES = {
  dashboard: { title: 'Weather Intelligence', subtitle: 'Live Madurai ground conditions & hourly outlook' },
  planner: { title: 'Activity Planner', subtitle: 'Evaluate risk for your next outdoor window' },
  recommendations: { title: 'AI Recommendations', subtitle: 'Activity-specific risk analysis & safer timing' },
  chat: { title: 'Ask WinterWise', subtitle: 'Conversational guidance powered by ground metrics' },
  schedule: { title: 'My Schedule', subtitle: 'Planned activities, advisories & weather shifts' },
};

export default function Header({
  activeTab,
  selectedGroundId,
  onGroundChange,
  conditions,
  loading,
  onRefresh,
  onOpenMobileMenu,
}) {
  const meta = TAB_TITLES[activeTab] || TAB_TITLES.dashboard;
  const record = conditions?.record;

  return (
    <header className="sticky top-0 z-20 border-b border-sky-200/10 bg-navy-950/72 px-4 py-3.5 backdrop-blur-2xl sm:px-6 lg:px-8">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            aria-label="Open menu"
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-sky-200/15 bg-navy-900/70 text-slate-300 hover:border-aurora-cyan/40 hover:text-white lg:hidden"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="min-w-0">
            <h1 className="truncate font-display text-lg font-bold tracking-tight text-white sm:text-xl">
              {meta.title}
            </h1>
            <p className="hidden truncate text-xs text-slate-400 sm:block">{meta.subtitle}</p>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          {/* Ground Switcher */}
          <div className="relative flex items-center">
            <MapPin className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-aurora-cyan" />
            <select
              aria-label="Select ground location"
              value={selectedGroundId}
              onChange={(e) => onGroundChange(e.target.value)}
              className="appearance-none rounded-xl border border-sky-200/15 bg-navy-900/80 py-2 pl-8 pr-8 text-xs font-medium text-slate-100 transition hover:border-aurora-cyan/40 focus:border-aurora-cyan/60 focus:outline-none focus:ring-2 focus:ring-aurora-cyan/20 sm:text-sm"
            >
              {GROUNDS.map((g) => (
                <option key={g.groundId} value={g.groundId} className="bg-navy-900 text-slate-100">
                  {g.groundName}
                  {g.isStaleDemo ? ' (Stale Demo)' : ''}
                </option>
              ))}
            </select>
            <ChevronDown className="pointer-events-none absolute right-2.5 h-3.5 w-3.5 text-slate-400" />
          </div>

          {/* Confidence indicator */}
          {record && (
            <div className="hidden md:flex items-center gap-2">
              <ConfidenceBadge
                score={record.ingestConfidenceScore}
                label={record.ingestConfidenceLabel}
              />
              <span className="hidden xl:inline font-mono text-[11px] text-slate-500">
                {formatUtcToLocalTime(record.fetchedAt)}
              </span>
            </div>
          )}

          {/* Refresh */}
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            aria-label="Refresh conditions"
            className="flex h-9 w-9 items-center justify-center rounded-xl border border-sky-200/15 bg-navy-900/75 text-slate-300 transition hover:border-aurora-cyan/40 hover:text-aurora-cyan disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin text-aurora-cyan' : ''}`} />
          </button>
        </div>
      </div>
    </header>
  );
}
