import { AlertTriangle, RefreshCw } from 'lucide-react';

export default function ErrorBanner({ title = 'Unable to load data', message, onRetry, code }) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-2xl border border-rose-400/30 bg-rose-500/10 p-4 text-rose-100 sm:flex-row sm:items-center sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-semibold text-white">{title}</p>
            {code && (
              <span className="rounded-md bg-rose-500/20 px-1.5 py-0.5 font-mono text-[10px] text-rose-200">
                {code}
              </span>
            )}
          </div>
          <p className="mt-0.5 text-xs leading-relaxed text-rose-200/90">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl border border-rose-300/30 bg-rose-500/15 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-rose-500/25"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Retry
        </button>
      )}
    </div>
  );
}
