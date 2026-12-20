import { useState, useEffect, useCallback } from 'react';
import { CheckCircle2 } from 'lucide-react';
import Sidebar from './components/layout/Sidebar';
import Header from './components/layout/Header';
import MobileNav from './components/layout/MobileNav';
import ErrorBanner from './components/common/ErrorBanner';
import DashboardView from './components/views/DashboardView';
import ActivityPlannerView from './components/views/ActivityPlannerView';
import RecommendationsView from './components/views/RecommendationsView';
import AskWinterWiseView from './components/views/AskWinterWiseView';
import ScheduleView from './components/views/ScheduleView';
import { DEFAULT_GROUND_ID } from './constants/grounds';
import { getPathForTab, getTabFromPathname } from './constants/routes';
import {
  fetchLatestConditions,
  analyzeActivity,
  askWinterWise,
} from './services/api';
import { INITIAL_MOCK_SCHEDULE } from './services/mockApi';
import { ENV } from './config/env';
import { useLocalStorage } from './hooks/useLocalStorage';
import { getTodayInputDate } from './utils/formatters';

export default function App() {
  const [activeTab, setActiveTab] = useState(() =>
    typeof window !== 'undefined' ? getTabFromPathname(window.location.pathname) : 'dashboard'
  );
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navigateToTab = useCallback((tabId, { replace = false } = {}) => {
    setActiveTab(tabId);
    if (typeof window === 'undefined') return;
    const targetPath = getPathForTab(tabId);
    if (window.location.pathname !== targetPath) {
      if (replace) {
        window.history.replaceState({ tab: tabId }, '', targetPath);
      } else {
        window.history.pushState({ tab: tabId }, '', targetPath);
      }
    }
  }, []);

  useEffect(() => {
    const handlePopState = () => {
      setActiveTab(getTabFromPathname(window.location.pathname));
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const [selectedGroundId, setSelectedGroundId] = useState(DEFAULT_GROUND_ID);
  const [conditions, setConditions] = useState(null);
  const [conditionsLoading, setConditionsLoading] = useState(true);
  const [conditionsError, setConditionsError] = useState(null);

  const [plan, setPlan] = useState({
    activity: 'walking',
    date: getTodayInputDate(),
    startTime: '06:30',
    durationMinutes: 45,
  });
  const [simulateStale, setSimulateStale] = useState(false);

  const [analysis, setAnalysis] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);

  const [messages, setMessages] = useState([]);
  const [chatSending, setChatSending] = useState(false);
  const [chatError, setChatError] = useState(null);

  const scheduleStorageKey = ENV.useMockApi
    ? 'winterwise_schedule_mock_v1'
    : 'winterwise_schedule_live_v1';

  const [schedule, setSchedule] = useLocalStorage(
    scheduleStorageKey,
    ENV.useMockApi ? INITIAL_MOCK_SCHEDULE : []
  );
  const [refreshingScheduleId, setRefreshingScheduleId] = useState(null);
  const [toast, setToast] = useState(null);

  const showToast = useCallback((text) => {
    setToast(text);
    setTimeout(() => {
      setToast((prev) => (prev === text ? null : prev));
    }, 3200);
  }, []);

  const loadConditions = useCallback(
    async (groundId, opts = {}) => {
      setConditionsLoading(true);
      setConditionsError(null);
      try {
        const result = await fetchLatestConditions(groundId, {
          activity: opts.activity || plan.activity,
          simulateStale: opts.simulateStale ?? simulateStale,
          plannedWindow: plan,
        });
        setConditions(result);
        // Reuse the live Lambda #2 analysis response to avoid redundant Gemini calls
        if (result.analysis) {
          setAnalysis(result.analysis);
        }
      } catch (err) {
        setConditionsError(err);
      } finally {
        setConditionsLoading(false);
      }
    },
    [plan, simulateStale]
  );

  useEffect(() => {
    loadConditions(selectedGroundId);
    // Intentionally fetch on ground or simulateStale change only (not every planner keystroke)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedGroundId, simulateStale]);

  const handleGroundChange = (newGroundId) => {
    setSelectedGroundId(newGroundId);
  };

  const runAnalysis = useCallback(
    async (override = {}) => {
      const payload = {
        groundId: override.groundId || selectedGroundId,
        activity: override.activity || plan.activity,
        simulateStale: override.simulateStale ?? simulateStale,
        date: override.date || plan.date,
        startTime: override.startTime || plan.startTime,
        durationMinutes: Number(override.durationMinutes || plan.durationMinutes),
      };

      setAnalyzing(true);
      setAnalysisError(null);
      navigateToTab('recommendations');

      try {
        const result = await analyzeActivity(payload);
        setAnalysis(result);
        if (!result.isMockPreview && result.metrics) {
          setConditions((prev) => ({
            ...(prev || {}),
            record: result.metrics,
            feelsLikeC: null,
            hourlyForecast: [],
            simulation: result.simulation || null,
            requestId: result.requestId || null,
            analyzedAt: result.analyzedAt || null,
            warnings: result.warnings || [],
            isMockPreview: false,
          }));
        }
      } catch (err) {
        setAnalysisError(err);
      } finally {
        setAnalyzing(false);
      }
    },
    [selectedGroundId, plan, simulateStale, navigateToTab]
  );

  const handleAddAnalysisToSchedule = () => {
    if (!analysis) return;
    const key = `${analysis.groundId}-${analysis.activity}-${analysis.plannedWindow?.date}-${analysis.plannedWindow?.startTime}`;
    const exists = schedule.some(
      (item) => `${item.groundId}-${item.activity}-${item.date}-${item.startTime}` === key
    );
    if (exists) {
      showToast('This activity window is already in your schedule.');
      return;
    }

    const newItem = {
      id: `sched-${Date.now()}`,
      activity: analysis.activity,
      activityLabel: analysis.activityLabel,
      groundId: analysis.groundId,
      groundName: analysis.groundName,
      date: analysis.plannedWindow?.date,
      startTime: analysis.plannedWindow?.startTime,
      durationMinutes: analysis.plannedWindow?.durationMinutes,
      riskScore: analysis.riskScore,
      recommendationStatus: analysis.recommendationStatus,
      confidenceScore: analysis.confidenceScore,
      confidenceLabel: analysis.confidenceLabel,
      weatherNote: analysis.summary,
      weatherChanged: false,
      updatedAt: analysis.analyzedAt || new Date().toISOString(),
    };
    setSchedule((prev) => [newItem, ...prev]);
    showToast(`${analysis.activityLabel} saved to My Schedule`);
  };

  const isCurrentAnalysisScheduled = analysis
    ? schedule.some(
        (item) =>
          item.groundId === analysis.groundId &&
          item.activity === analysis.activity &&
          item.date === analysis.plannedWindow?.date &&
          item.startTime === analysis.plannedWindow?.startTime
      )
    : false;

  const handleRefreshScheduleItem = async (item) => {
    setRefreshingScheduleId(item.id);
    try {
      const latest = await analyzeActivity({
        groundId: item.groundId,
        activity: item.activity,
        simulateStale: false,
        date: item.date,
        startTime: item.startTime,
        durationMinutes: item.durationMinutes,
      });

      const hasBothScores =
        typeof latest.riskScore === 'number' && typeof item.riskScore === 'number';
      const riskDelta = hasBothScores ? latest.riskScore - item.riskScore : 0;
      const statusChanged = latest.recommendationStatus !== item.recommendationStatus;
      const shifted = Math.abs(riskDelta) >= 8 || statusChanged;

      setSchedule((prev) =>
        prev.map((entry) =>
          entry.id === item.id
            ? {
                ...entry,
                riskScore: latest.riskScore,
                recommendationStatus: latest.recommendationStatus,
                confidenceScore: latest.confidenceScore,
                confidenceLabel: latest.confidenceLabel,
                weatherNote: latest.summary,
                weatherChanged: shifted,
                changeSummary: shifted
                  ? `Status is now ${latest.recommendationStatus}${latest.riskScore !== null && latest.riskScore !== undefined ? ` (risk ${latest.riskScore}/100)` : ''}.`
                  : undefined,
                updatedAt: latest.analyzedAt || new Date().toISOString(),
              }
            : entry
        )
      );
      showToast(`Refreshed ${item.activityLabel}`);
    } catch (err) {
      setAnalysisError(err);
      showToast('Failed to refresh schedule item');
    } finally {
      setRefreshingScheduleId(null);
    }
  };

  const handleRemoveScheduleItem = (id) => {
    setSchedule((prev) => prev.filter((item) => item.id !== id));
    showToast('Activity removed from schedule');
  };

  const handleSendChat = async (text) => {
    const userMsg = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    };
    const nextHistory = [...messages, userMsg];
    setMessages(nextHistory);
    setChatSending(true);
    setChatError(null);

    try {
      const response = await askWinterWise({
        groundId: selectedGroundId,
        activity: plan.activity,
        simulateStale,
        userQuestion: text,
        message: text,
        context: {
          selectedActivity: plan.activity,
          history: nextHistory.slice(-8).map((m) => ({
            role: m.role,
            content: m.content,
          })),
        },
      });

      const assistantMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        content: response.reply,
        ai: response.ai || null,
        confidenceScore: response.confidenceScore,
        confidenceLabel: response.confidenceLabel,
        referencedMetrics: response.referencedMetrics,
        followUpSuggestions: response.followUpSuggestions || [],
        timestamp: response.answeredAt || new Date().toISOString(),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      setChatError(err);
    } finally {
      setChatSending(false);
    }
  };

  const handlePlanBetterTiming = (newStartTime) => {
    const cleaned = /^\d{2}:\d{2}$/.test(newStartTime) ? newStartTime : plan.startTime;
    setPlan((prev) => ({ ...prev, startTime: cleaned }));
    runAnalysis({ startTime: cleaned });
  };

  const handleTryAlternative = (altActivityId) => {
    setPlan((prev) => ({ ...prev, activity: altActivityId }));
    runAnalysis({ activity: altActivityId });
  };

  const handleAskFollowUp = () => {
    navigateToTab('chat');
    if (analysis) {
      handleSendChat(
        `Give me more details about my ${analysis.activityLabel} plan at ${analysis.groundName} (${analysis.plannedWindow?.startTime}, risk score ${analysis.riskScore}/100).`
      );
    }
  };

  return (
    <div className="winter-canvas min-h-screen text-slate-100">
      <div className="frost-grid min-h-screen">
        <Sidebar
          activeTab={activeTab}
          onSelectTab={navigateToTab}
          scheduleCount={schedule.length}
          hasAnalysis={Boolean(analysis)}
          mobileOpen={mobileMenuOpen}
          onCloseMobile={() => setMobileMenuOpen(false)}
        />

        <div className="flex min-h-screen flex-col lg:pl-64">
          <Header
            activeTab={activeTab}
            selectedGroundId={selectedGroundId}
            onGroundChange={handleGroundChange}
            conditions={conditions}
            loading={conditionsLoading}
            onRefresh={() => loadConditions(selectedGroundId)}
            onOpenMobileMenu={() => setMobileMenuOpen(true)}
          />

          <main className="mx-auto w-full max-w-7xl flex-1 px-4 pb-24 pt-6 sm:px-6 lg:px-8 lg:pb-10">
            {/* Global Conditions Fetch Error */}
            {conditionsError && (
              <div className="mb-5">
                <ErrorBanner
                  title="Could not load ground conditions"
                  message={conditionsError.message}
                  code={conditionsError.code}
                  onRetry={() => loadConditions(selectedGroundId)}
                />
              </div>
            )}

            {/* Global Analysis Error (shown on Planner / Recommendations) */}
            {analysisError &&
              (activeTab === 'planner' || activeTab === 'recommendations') && (
                <div className="mb-5">
                  <ErrorBanner
                    title="Activity analysis failed"
                    message={analysisError.message}
                    code={analysisError.code}
                    onRetry={() => runAnalysis()}
                  />
                </div>
              )}

            {activeTab === 'dashboard' && (
              <DashboardView
                conditions={conditions}
                loading={conditionsLoading}
                onNavigate={navigateToTab}
              />
            )}

            {activeTab === 'planner' && (
              <ActivityPlannerView
                plan={plan}
                onChangePlan={setPlan}
                selectedGroundId={selectedGroundId}
                onGroundChange={handleGroundChange}
                simulateStale={simulateStale}
                onChangeSimulateStale={setSimulateStale}
                conditions={conditions}
                onAnalyze={() => runAnalysis()}
                analyzing={analyzing}
              />
            )}

            {activeTab === 'recommendations' && (
              <RecommendationsView
                analysis={analysis}
                analyzing={analyzing}
                onRerun={() => runAnalysis()}
                onAddToSchedule={handleAddAnalysisToSchedule}
                isAddedToSchedule={isCurrentAnalysisScheduled}
                onAskFollowUp={handleAskFollowUp}
                onPlanTiming={handlePlanBetterTiming}
                onTryAlternative={handleTryAlternative}
                onGoToPlanner={() => navigateToTab('planner')}
              />
            )}

            {activeTab === 'chat' && (
              <AskWinterWiseView
                messages={messages}
                sending={chatSending}
                error={chatError}
                onSendMessage={handleSendChat}
                onClearChat={() => {
                  setMessages([]);
                  setChatError(null);
                }}
                conditions={conditions}
              />
            )}

            {activeTab === 'schedule' && (
              <ScheduleView
                items={schedule}
                onRemove={handleRemoveScheduleItem}
                onRefreshItem={handleRefreshScheduleItem}
                refreshingId={refreshingScheduleId}
                onAddNew={() => navigateToTab('planner')}
              />
            )}
          </main>
        </div>

        <MobileNav activeTab={activeTab} onSelectTab={navigateToTab} />

        {/* Subtle toast */}
        {toast && (
          <div
            role="status"
            className="fixed bottom-20 right-4 z-40 flex items-center gap-2 rounded-xl border border-aurora-cyan/35 bg-navy-900/95 px-4 py-2.5 text-xs font-medium text-white shadow-2xl backdrop-blur-xl lg:bottom-6 lg:right-6"
          >
            <CheckCircle2 className="h-4 w-4 text-aurora-cyan" />
            <span>{toast}</span>
          </div>
        )}
      </div>
    </div>
  );
}
