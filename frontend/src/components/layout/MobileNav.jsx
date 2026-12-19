import {
  LayoutDashboard,
  Compass,
  Sparkles,
  MessageSquareText,
  CalendarCheck2,
} from 'lucide-react';

const ITEMS = [
  { id: 'dashboard', label: 'Home', icon: LayoutDashboard },
  { id: 'planner', label: 'Plan', icon: Compass },
  { id: 'recommendations', label: 'Insights', icon: Sparkles },
  { id: 'chat', label: 'Ask AI', icon: MessageSquareText },
  { id: 'schedule', label: 'Schedule', icon: CalendarCheck2 },
];

export default function MobileNav({ activeTab, onSelectTab }) {
  return (
    <nav
      aria-label="Mobile quick navigation"
      className="fixed bottom-0 inset-x-0 z-30 border-t border-sky-200/10 bg-navy-950/90 px-2 pb-[env(safe-area-inset-bottom)] backdrop-blur-2xl lg:hidden"
    >
      <div className="grid grid-cols-5">
        {ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTab(item.id)}
              className={`flex flex-col items-center gap-1 py-2.5 text-[10px] font-medium transition-colors ${
                active ? 'text-aurora-cyan' : 'text-slate-500 hover:text-slate-300'
              }`}
            >
              <Icon className="h-[18px] w-[18px]" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
