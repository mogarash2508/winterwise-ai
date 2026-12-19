import { useState, useRef, useEffect } from 'react';
import {
  Send,
  Sparkles,
  User,
  Trash2,
  Loader2,
  MapPin,
} from 'lucide-react';
import ConfidenceBadge from '../common/ConfidenceBadge';
import AiProvenanceBadge from '../common/AiProvenanceBadge';
import ErrorBanner from '../common/ErrorBanner';
import { MAX_USER_QUESTION_LENGTH, getApiMode } from '../../services/api';
import { formatTemp, formatUtcToLocalTime, formatVisibilityKm } from '../../utils/formatters';

const SUGGESTED_QUESTIONS = [
  'What is the best time window today?',
  'Compare East Hostel, West Sports, and City grounds',
  'What should I wear or pack right now?',
  'How reliable is this data reading?',
];

/**
 * Lightweight, safe inline markdown renderer (bold **text**, inline `code`, newlines).
 * Never uses dangerouslySetInnerHTML.
 */
function FormattedMessage({ text }) {
  const lines = String(text || '').split('\n');

  const renderInline = (line, lineIdx) => {
    const tokens = line.split(/(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
    return tokens.map((token, i) => {
      if (token.startsWith('**') && token.endsWith('**')) {
        return (
          <strong key={`${lineIdx}-${i}`} className="font-semibold text-white">
            {token.slice(2, -2)}
          </strong>
        );
      }
      if (token.startsWith('`') && token.endsWith('`')) {
        return (
          <code
            key={`${lineIdx}-${i}`}
            className="rounded bg-navy-950/80 px-1.5 py-0.5 font-mono text-[11px] text-aurora-cyan"
          >
            {token.slice(1, -1)}
          </code>
        );
      }
      if (token.startsWith('*') && token.endsWith('*') && token.length > 2) {
        return (
          <em key={`${lineIdx}-${i}`} className="italic text-sky-200">
            {token.slice(1, -1)}
          </em>
        );
      }
      return <span key={`${lineIdx}-${i}`}>{token}</span>;
    });
  };

  return (
    <div className="space-y-1.5 text-sm leading-relaxed">
      {lines.map((line, idx) =>
        line.trim() === '' ? (
          <div key={idx} className="h-1" />
        ) : (
          <p key={idx}>{renderInline(line, idx)}</p>
        )
      )}
    </div>
  );
}

export default function AskWinterWiseView({
  messages,
  sending,
  error,
  onSendMessage,
  onClearChat,
  conditions,
}) {
  const [input, setInput] = useState('');
  const endRef = useRef(null);
  const record = conditions?.record;
  const apiMode = getApiMode();
  const isLiveMode = apiMode.mode === 'LIVE';
  const charCount = input.trim().length;
  const overLimit = isLiveMode && charCount > MAX_USER_QUESTION_LENGTH;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || sending || (isLiveMode && trimmed.length > MAX_USER_QUESTION_LENGTH)) return;
    onSendMessage(trimmed);
    setInput('');
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit(e);
    }
  };

  return (
    <div className="glass-panel flex h-[calc(100vh-11.5rem)] min-h-[540px] flex-col overflow-hidden rounded-3xl animate-fade-up lg:h-[calc(100vh-8.5rem)]">
      {/* Chat Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-sky-200/10 bg-navy-950/45 px-5 py-3.5">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-aurora-cyan/25 to-aurora-indigo/25 ring-1 ring-aurora-cyan/35">
            <Sparkles className="h-4 w-4 text-aurora-cyan" />
          </div>
          <div>
            <p className="font-display text-sm font-semibold text-white">WinterWise Assistant</p>
            <div className="flex items-center gap-2 text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1">
                <MapPin className="h-3 w-3 text-aurora-cyan" />
                {record?.groundName || 'Selected Ground'}
              </span>
              {record && (
                <ConfidenceBadge
                  score={record.ingestConfidenceScore}
                  label={record.ingestConfidenceLabel}
                  compact
                />
              )}
            </div>
          </div>
        </div>

        {messages.length > 0 && (
          <button
            type="button"
            onClick={onClearChat}
            className="inline-flex items-center gap-1.5 rounded-lg border border-white/10 px-2.5 py-1.5 text-xs text-slate-400 transition hover:border-rose-400/30 hover:text-rose-200"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </button>
        )}
      </div>

      {/* Messages Stream */}
      <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl border border-aurora-cyan/30 bg-aurora-cyan/10 text-aurora-cyan shadow-cyanGlow">
              <Sparkles className="h-7 w-7" />
            </div>
            <h2 className="font-display text-xl font-bold text-white">
              Ask anything about today’s winter window
            </h2>
            <p className="mt-2 max-w-md text-xs leading-relaxed text-slate-400 sm:text-sm">
              Responses are grounded in real ground metrics, Clear Air Confidence scores, and your selected activity context.
            </p>

            <div className="mt-7 grid w-full max-w-2xl gap-2.5 sm:grid-cols-2">
              {SUGGESTED_QUESTIONS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => onSendMessage(q)}
                  className="rounded-xl border border-sky-200/12 bg-navy-950/55 px-4 py-3 text-left text-xs font-medium text-slate-200 transition hover:border-aurora-cyan/45 hover:bg-navy-900/75 hover:text-white"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.map((msg) => {
              const isUser = msg.role === 'user';
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
                >
                  {!isUser && (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-aurora-cyan/30 bg-aurora-cyan/12 text-aurora-cyan">
                      <Sparkles className="h-4 w-4" />
                    </div>
                  )}

                  <div className={`max-w-[85%] space-y-2 ${isUser ? 'items-end' : 'items-start'}`}>
                    <div
                      className={`rounded-2xl px-4 py-3 ${
                        isUser
                          ? 'bg-gradient-to-br from-aurora-cyan/25 to-ice-500/20 text-white border border-aurora-cyan/35'
                          : 'bg-navy-950/65 text-slate-200 border border-white/[0.09]'
                      }`}
                    >
                      <FormattedMessage text={msg.content} />
                    </div>

                    {/* Referenced metrics & AI provenance chips */}
                    {!isUser && (msg.referencedMetrics || msg.ai) && (
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono text-slate-400">
                        {msg.ai && <AiProvenanceBadge ai={msg.ai} compact />}
                        {msg.referencedMetrics?.tempC !== null &&
                          msg.referencedMetrics?.tempC !== undefined && (
                            <span className="rounded-md bg-white/[0.05] px-2 py-0.5">
                              {formatTemp(msg.referencedMetrics.tempC)}
                            </span>
                          )}
                        {msg.referencedMetrics?.aqi !== null &&
                          msg.referencedMetrics?.aqi !== undefined && (
                            <span className="rounded-md bg-white/[0.05] px-2 py-0.5">
                              AQI {msg.referencedMetrics.aqi}
                            </span>
                          )}
                        {msg.referencedMetrics?.visibilityM !== null &&
                          msg.referencedMetrics?.visibilityM !== undefined && (
                            <span className="rounded-md bg-white/[0.05] px-2 py-0.5">
                              Vis {formatVisibilityKm(msg.referencedMetrics.visibilityM)}
                            </span>
                          )}
                        {msg.confidenceLabel && (
                          <span className="rounded-md bg-aurora-cyan/10 px-2 py-0.5 text-aurora-cyan">
                            Conf {msg.confidenceScore ?? '—'} · {msg.confidenceLabel}
                          </span>
                        )}
                      </div>
                    )}

                    {/* Follow-up suggestions */}
                    {!isUser && msg.followUpSuggestions?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {msg.followUpSuggestions.map((s) => (
                          <button
                            key={s}
                            type="button"
                            onClick={() => onSendMessage(s)}
                            disabled={sending}
                            className="rounded-full border border-sky-200/15 bg-navy-900/60 px-2.5 py-1 text-[11px] text-sky-200 transition hover:border-aurora-cyan/45 hover:text-white disabled:opacity-50"
                          >
                            {s}
                          </button>
                        ))}
                      </div>
                    )}

                    <p className={`text-[10px] text-slate-500 ${isUser ? 'text-right' : ''}`}>
                      {formatUtcToLocalTime(msg.timestamp)}
                    </p>
                  </div>

                  {isUser && (
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-white/15 bg-white/10 text-slate-200">
                      <User className="h-4 w-4" />
                    </div>
                  )}
                </div>
              );
            })}

            {sending && (
              <div className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl border border-aurora-cyan/30 bg-aurora-cyan/12 text-aurora-cyan">
                  <Loader2 className="h-4 w-4 animate-spin" />
                </div>
                <div className="rounded-2xl border border-white/[0.08] bg-navy-950/65 px-4 py-3 text-xs text-slate-400">
                  Analyzing ground conditions & crafting response...
                </div>
              </div>
            )}

            {error && (
              <ErrorBanner
                title="Assistant response failed"
                message={error.message}
                code={error.code}
                onRetry={
                  messages.length > 0
                    ? () => {
                        const lastUser = [...messages].reverse().find((m) => m.role === 'user');
                        if (lastUser) onSendMessage(lastUser.content);
                      }
                    : undefined
                }
              />
            )}

            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* Input Bar */}
      <form
        onSubmit={handleSubmit}
        className="border-t border-sky-200/10 bg-navy-950/60 p-3 sm:p-4"
      >
        <div className="mx-auto flex max-w-3xl items-end gap-2.5">
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about fog, AQI, safest ground, or timing..."
            disabled={sending}
            className="input-frost max-h-28 resize-none py-3 text-sm"
          />
          <button
            type="submit"
            disabled={!input.trim() || sending || overLimit}
            aria-label="Send message"
            className="btn-primary h-11 w-11 shrink-0 rounded-xl p-0"
          >
            {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
          </button>
        </div>
        <div className="mx-auto mt-2 flex max-w-3xl items-center justify-between gap-2 text-[10px] text-slate-500">
          <p>
            {isLiveMode
              ? 'Connected to Lambda #2 POST endpoint via userQuestion (single-turn grounded response). No Gemini API keys in browser.'
              : 'Mock mode active. Switch VITE_USE_MOCK_API=false to call AWS Lambda #2 via userQuestion.'}
          </p>
          {isLiveMode && (
            <span className={`font-mono ${overLimit ? 'text-rose-400' : 'text-slate-500'}`}>
              {charCount}/{MAX_USER_QUESTION_LENGTH}
            </span>
          )}
        </div>
      </form>
    </div>
  );
}
