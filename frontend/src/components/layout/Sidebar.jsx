import {
  CloudSnow,
  Compass,
  LayoutDashboard,
  Sparkles,
  MessageSquareText,
  CalendarCheck2,
  X,
  Radio,
  AlertCircle,
} from 'lucide-react';
import { getApiMode } from '../../services/api';

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard, caption: 'Live conditions' },
  { id: 'planner', label: 'Activity Planner', icon: Compass, caption: 'Plan a window' },
  { id: 'recommendations', label: 'AI Insights', icon: Sparkles, caption: 'Risk & advice' },
  { id: 'chat', label: 'Ask WinterWise', icon: MessageSquareText, caption: 'Conversational AI' },
  { id: 'schedule', label: 'My Schedule', icon: CalendarCheck2, caption: 'Tracked plans' },
];

export default function Sidebar({
  activeTab,
  onSelectTab,
  scheduleCount,
  hasAnalysis,
  mobileOpen,
  onCloseMobile,
}) {
  const apiMode = getApiMode();

  const content = (
    <div className="flex h-full flex-col justify-between px-4 py-6">
      <div>
        {/* Brand */}
        <div className="mb-8 flex items-center justify-between px-2">
          <div className="flex items-center gap-3">
            <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-aurora-cyan/30 via-ice-500/20 to-aurora-indigo/30 ring-1 ring-aurora-cyan/40 shadow-cyanGlow">
              <CloudSnow className="h-5 w-5 text-aurora-cyan" />
            </div>
            <div>
              <p className="font-display text-base font-bold tracking-tight text-white">
                WinterWise <span className="text-aurora-cyan">AI</span>
              </p>
              <p className="text-[10px] font-medium uppercase tracking-[0.16em] text-slate-400">
                Clear Air Confidence
              </p>
            </div>
          </div>
          {mobileOpen && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-white/5 hover:text-white lg:hidden"
            >
              <X className="h-5 w-5" />
            </button>
          )}
        </div>

        {/* Navigation */}
        <nav aria-label="Main navigation" className="space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id);
                  if (mobileOpen) onCloseMobile();
                }}
                className={`group relative flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-all duration-200 ${
                  active
                    ? 'bg-gradient-to-r from-aurora-cyan/18 to-ice-500/5 text-white ring-1 ring-aurora-cyan/30'
                    : 'text-slate-400 hover:bg-white/[0.04] hover:text-slate-100'
                }`}
              >
                {active && (
                  <span className="absolute left-0 top-2.5 bottom-2.5 w-1 rounded-r-full bg-aurora-cyan shadow-cyanGlow" />
                )}
                <Icon
                  className={`h-[18px] w-[18px] shrink-0 transition-colors ${
                    active ? 'text-aurora-cyan' : 'text-slate-500 group-hover:text-sky-300'
                  }`}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium">{item.label}</span>
                    {item.id === 'schedule' && scheduleCount > 0 && (
                      <span className="rounded-full bg-aurora-cyan/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-aurora-cyan tabular-nums">
                        {scheduleCount}
                      </span>
                    )}
                    {item.id === 'recommendations' && hasAnalysis && (
                      <span className="h-2 w-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
                    )}
                  </div>
                  <p className="truncate text-[11px] text-slate-500">{item.caption}</p>
                </div>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Backend Status Card */}
      <div className="min-w-0 space-y-3 pt-6">
        <div className="min-w-0 overflow-hidden rounded-2xl border border-sky-200/10 bg-navy-900/65 p-3.5">
          <div className="flex min-w-0 items-center gap-2">
            {apiMode.mode === 'UNCONFIGURED' ? (
              <AlertCircle className="h-4 w-4 shrink-0 text-rose-400" />
            ) : (
              <Radio
                className={`h-4 w-4 shrink-0 ${
                  apiMode.mode === 'LIVE' ? 'text-emerald-400' : 'text-aurora-cyan'
                }`}
              />
            )}
            <span className="truncate text-xs font-semibold text-slate-200">
              {apiMode.label}
            </span>
          </div>
          <p
            className={`mt-1.5 leading-relaxed text-slate-400 ${
              apiMode.mode === 'LIVE'
                ? 'break-all font-mono text-[10px]'
                : 'break-words text-[11px]'
            }`}
            title={apiMode.mode === 'MOCK' ? undefined : apiMode.description}
          >
            {apiMode.mode === 'MOCK'
              ? 'Simulated WinterWiseData records. Set VITE_USE_MOCK_API=false to connect Lambda #2.'
              : apiMode.description}
          </p>
        </div>

        <p className="px-2 text-[11px] italic text-slate-500">
          “Don’t just forecast winter. Plan smarter for it.”
        </p>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop fixed rail */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:flex lg:w-64 lg:flex-col lg:border-r lg:border-sky-200/10 lg:bg-navy-950/80 lg:backdrop-blur-2xl">
        {content}
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div
            className="absolute inset-0 bg-navy-950/75 backdrop-blur-sm"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative flex h-full w-72 max-w-[82vw] flex-col border-r border-sky-200/15 bg-navy-900 shadow-2xl">
            {content}
          </aside>
        </div>
      )}
    </>
  );
}
