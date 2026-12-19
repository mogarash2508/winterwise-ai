export default function SkeletonLoader({ variant = 'dashboard' }) {
  if (variant === 'analysis') {
    return (
      <div className="space-y-5 animate-fade-up">
        <div className="glass-panel rounded-3xl p-6 sm:p-8">
          <div className="flex flex-col gap-6 md:flex-row md:items-center">
            <div className="h-40 w-40 shrink-0 rounded-full skeleton-shimmer" />
            <div className="flex-1 space-y-3">
              <div className="h-5 w-40 rounded-full skeleton-shimmer" />
              <div className="h-8 w-3/4 rounded-lg skeleton-shimmer" />
              <div className="h-4 w-full rounded-lg skeleton-shimmer" />
              <div className="h-4 w-2/3 rounded-lg skeleton-shimmer" />
            </div>
          </div>
        </div>
        <div className="grid gap-5 md:grid-cols-2">
          <div className="h-48 rounded-2xl skeleton-shimmer" />
          <div className="h-48 rounded-2xl skeleton-shimmer" />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-up">
      <div className="h-64 rounded-3xl skeleton-shimmer" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="h-28 rounded-2xl skeleton-shimmer" />
        <div className="h-28 rounded-2xl skeleton-shimmer" />
        <div className="h-28 rounded-2xl skeleton-shimmer" />
        <div className="h-28 rounded-2xl skeleton-shimmer" />
      </div>
      <div className="h-72 rounded-3xl skeleton-shimmer" />
    </div>
  );
}
