import { getActivityById } from '../constants/activities';

/**
 * Pure response adapter for AWS Lambda #2 (`AnalyzeActivity`).
 *
 * Translates the confirmed nested Lambda #2 JSON payload into the normalized
 * shape consumed by existing React components without:
 * - inventing missing fields
 * - converting `null` scores/metrics into `0`
 * - hardcoding risk or confidence values
 * - altering backend decision statuses
 */

export function isModelBasedDataSource(dataSourceType) {
  if (typeof dataSourceType !== 'string') return false;
  const normalized = dataSourceType.trim().toLowerCase();
  return normalized === 'gridded-model' || normalized === 'model_based';
}

export function toFiniteNumberOrNull(value) {
  if (value === null || value === undefined || typeof value === 'boolean') {
    return null;
  }
  if (typeof value === 'string' && value.trim() === '') {
    return null;
  }
  const num = Number(value);
  return Number.isFinite(num) ? num : null;
}

export function normalizeConfidenceTier(tier) {
  if (typeof tier !== 'string' || !tier.trim()) {
    return 'UNAVAILABLE';
  }
  const upper = tier.trim().toUpperCase();
  if (['HIGH', 'MODERATE', 'LOW', 'VERY_LOW', 'UNAVAILABLE'].includes(upper)) {
    return upper;
  }
  return upper;
}

export function normalizeRiskLevel(level) {
  if (typeof level !== 'string' || !level.trim()) {
    return 'UNKNOWN';
  }
  return level.trim().toUpperCase();
}

export function normalizeDecisionStatus(status) {
  if (typeof status !== 'string' || !status.trim()) {
    return 'INSUFFICIENT_DATA';
  }
  return status.trim().toUpperCase();
}

export function normalizeStringArray(value) {
  if (!Array.isArray(value)) return [];
  return value.filter((item) => typeof item === 'string' && item.trim().length > 0);
}

/**
 * Converts a live Lambda #2 response into the flat `record` snapshot expected
 * by DashboardView, Header, and ActivityPlannerView.
 *
 * Missing or null fields remain `null` (never coerced to `0`).
 */
export function adaptLambdaToConditions(data) {
  const location = data?.location || {};
  const coords = location.coordinates || {};
  const weather = data?.weather || {};
  const weatherProv = weather.provenance || {};
  const weatherOrigTs = weather.timestamps?.original || {};
  const airQuality = data?.airQuality || {};
  const aqProv = airQuality.provenance || {};
  const aqOrigTs = airQuality.timestamps?.original || {};
  const aqEffTs = airQuality.timestamps?.effective || {};
  const station = airQuality.station || {};
  const aqiObj = airQuality.aqi || {};
  const pollutants = airQuality.pollutants || {};
  const confidence = data?.scores?.confidence || {};

  const visibilityKm = toFiniteNumberOrNull(weather.visibilityKm);
  const visibilityM = visibilityKm !== null ? Math.round(visibilityKm * 1000) : null;

  const confidenceScore = toFiniteNumberOrNull(confidence.value);
  const confidenceTier = normalizeConfidenceTier(confidence.tier);

  const weatherAgeMinutes = toFiniteNumberOrNull(weatherOrigTs.ageMinutes);
  const aqOriginalAgeMinutes = toFiniteNumberOrNull(aqOrigTs.ageMinutes);
  const aqEffectiveAgeMinutes = toFiniteNumberOrNull(aqEffTs.ageMinutes);

  const dataSourceType = aqProv.dataSourceType ?? weatherProv.dataSourceType ?? null;
  const stationAvailable = Boolean(station.available);
  const isModelBased =
    isModelBasedDataSource(dataSourceType) ||
    isModelBasedDataSource(aqProv.dataSourceType) ||
    isModelBasedDataSource(weatherProv.dataSourceType);

  const record = {
    groundId: typeof location.groundId === 'string' ? location.groundId : null,
    groundName: typeof location.groundName === 'string' ? location.groundName : null,
    isSimulatedGround: Boolean(location.isSimulatedGround),
    latitude: toFiniteNumberOrNull(coords.lat),
    longitude: toFiniteNumberOrNull(coords.lon),
    timestamp: data?.analyzedAt ?? null,
    dataSourceType,
    fetchedAt: weatherProv.fetchedAt ?? aqProv.fetchedAt ?? data?.analyzedAt ?? null,
    sourceTimestamp: weatherProv.validTime ?? aqProv.validTime ?? null,
    weatherValidTime: weatherProv.validTime ?? null,
    airQualityValidTime: aqProv.validTime ?? null,
    weatherSource: weatherProv.source ?? null,
    airQualitySource: aqProv.source ?? null,
    // Do not expose a physical station distance for model-based data or when no physical station is available.
    stationAvailable,
    stationName: typeof station.name === 'string' ? station.name : null,
    distanceKm:
      isModelBased || !stationAvailable ? null : toFiniteNumberOrNull(station.distanceKm),
    ageMinutes: aqEffectiveAgeMinutes ?? aqOriginalAgeMinutes ?? weatherAgeMinutes,
    weatherAgeMinutes,
    airQualityOriginalAgeMinutes: aqOriginalAgeMinutes,
    airQualityEffectiveAgeMinutes: aqEffectiveAgeMinutes,
    tempC: toFiniteNumberOrNull(weather.temperatureC),
    humidity: toFiniteNumberOrNull(weather.humidityPct),
    windSpeedKmh: toFiniteNumberOrNull(weather.windSpeedKph),
    weatherCode: toFiniteNumberOrNull(weather.weatherCode),
    precipitationMm: toFiniteNumberOrNull(weather.precipitationMm),
    precipitationIntervalSeconds: toFiniteNumberOrNull(weather.precipitationIntervalSeconds),
    visibilityKm,
    visibilityM,
    pm25: toFiniteNumberOrNull(pollutants.pm25UgM3),
    pm10: toFiniteNumberOrNull(pollutants.pm10UgM3),
    pmUnit: typeof pollutants.unit === 'string' ? pollutants.unit : null,
    aqi: toFiniteNumberOrNull(aqiObj.value),
    aqiScale: typeof aqiObj.standard === 'string' ? aqiObj.standard : null,
    isCpcbNationalAqi:
      typeof aqiObj.isCpcbNationalAqi === 'boolean' ? aqiObj.isCpcbNationalAqi : null,
    aqiNote: typeof aqiObj.note === 'string' ? aqiObj.note : null,
    ingestConfidenceScore: confidenceScore,
    ingestConfidenceLabel: confidenceTier,
    confidenceScope: typeof confidence.scope === 'string' ? confidence.scope : null,
    confidenceWarnings: normalizeStringArray(confidence.warnings),
    confidenceProvisional: Boolean(confidence.provisional),
  };

  return {
    record,
    // Lambda #2 does not return feelsLikeC or hourlyForecast; never fabricate them.
    feelsLikeC: null,
    hourlyForecast: [],
    requestId: typeof data?.requestId === 'string' ? data.requestId : null,
    analyzedAt: typeof data?.analyzedAt === 'string' ? data.analyzedAt : null,
    simulation: data?.simulation || null,
    warnings: normalizeStringArray(data?.warnings),
    isMockPreview: false,
  };
}

/**
 * Converts a live Lambda #2 response into the normalized analysis object
 * expected by RecommendationsView and ScheduleView.
 */
export function adaptLambdaToAnalysis(data, requestedPlan = {}) {
  const { record, requestId, analyzedAt, simulation, warnings } = adaptLambdaToConditions(data);
  const decision = data?.decision || {};
  const winterRisk = data?.scores?.winterRisk || {};
  const confidence = data?.scores?.confidence || {};
  const ai = data?.ai || {};

  const activityId =
    typeof data?.activity === 'string' && data.activity.trim()
      ? data.activity.trim()
      : requestedPlan.activity || null;
  const activityMeta = activityId ? getActivityById(activityId) : null;
  const activityLabel =
    activityMeta && activityMeta.id === activityId ? activityMeta.label : activityId || 'Activity';

  const status = normalizeDecisionStatus(decision.status);
  const riskScore = toFiniteNumberOrNull(winterRisk.value);
  const riskLevel = normalizeRiskLevel(winterRisk.level);
  const confidenceScore = toFiniteNumberOrNull(confidence.value);
  const confidenceLabel = normalizeConfidenceTier(confidence.tier);

  const aiFallbackUsed = Boolean(ai.fallbackUsed);
  const aiProvider = typeof ai.provider === 'string' ? ai.provider : null;
  const aiStatus = typeof ai.status === 'string' ? ai.status : null;

  const simNote =
    simulation && typeof simulation.note === 'string' && simulation.note.trim()
      ? simulation.note.trim()
      : null;

  const isLowOrUnavailableConfidence =
    confidenceScore === null ||
    confidenceLabel === 'LOW' ||
    confidenceLabel === 'VERY_LOW' ||
    confidenceLabel === 'UNAVAILABLE';

  const staleWarning = simNote
    ? simNote
    : isLowOrUnavailableConfidence
      ? record.confidenceWarnings[0] ||
        `Air-quality confidence is ${confidenceLabel}${confidenceScore !== null ? ` (${confidenceScore}/100)` : ''}. Verify local conditions before strenuous outdoor activity.`
      : null;

  return {
    requestId,
    groundId: record.groundId,
    groundName: record.groundName || record.groundId || 'Selected Ground',
    isSimulatedGround: record.isSimulatedGround,
    activity: activityId,
    activityLabel,
    plannedWindow:
      requestedPlan.date || requestedPlan.startTime || requestedPlan.durationMinutes
        ? {
            date: requestedPlan.date ?? null,
            startTime: requestedPlan.startTime ?? null,
            durationMinutes: toFiniteNumberOrNull(requestedPlan.durationMinutes),
          }
        : null,
    riskScore,
    riskLevel,
    riskProfileUsed:
      typeof winterRisk.profileUsed === 'string' ? winterRisk.profileUsed : null,
    riskIsPartialData: Boolean(winterRisk.isPartialData),
    riskProvisional: Boolean(winterRisk.provisional),
    riskOverrideReasons: normalizeStringArray(winterRisk.overrideReasons),
    riskWarnings: normalizeStringArray(winterRisk.warnings),
    recommendationStatus: status,
    decisionLabel: typeof decision.label === 'string' ? decision.label : null,
    decisionDeterminedBy:
      typeof decision.determinedBy === 'string' ? decision.determinedBy : 'deterministic_engine',
    decisionReasons: normalizeStringArray(decision.reasons),
    confidenceScore,
    confidenceLabel,
    confidenceScope: record.confidenceScope,
    confidenceWarnings: record.confidenceWarnings,
    confidenceProvisional: record.confidenceProvisional,
    staleWarning,
    simulation: simulation
      ? {
          simulateStale: Boolean(simulation.simulateStale),
          simulatedAgeOffsetMinutes: toFiniteNumberOrNull(simulation.simulatedAgeOffsetMinutes),
          agedDomains: normalizeStringArray(simulation.agedDomains),
          note: simNote,
        }
      : null,
    summary:
      (typeof decision.summary === 'string' && decision.summary.trim()) ||
      (typeof ai.summary === 'string' && ai.summary.trim()) ||
      '',
    weatherImpact:
      (typeof ai.activityImpact === 'string' && ai.activityImpact.trim()) ||
      (typeof ai.explanation === 'string' && ai.explanation.trim()) ||
      '',
    recommendations: normalizeStringArray(data?.recommendations),
    precautions: normalizeStringArray(data?.precautions),
    // Backend returns deterministic recommendations[] & ai.timingAdvice (no synthetic betterTimings/alternatives arrays)
    betterTimings: [],
    alternatives: [],
    warnings,
    metrics: record,
    analyzedAt,
    model: typeof ai.model === 'string' ? ai.model : null,
    ai: {
      status: aiStatus,
      provider: aiProvider,
      model: typeof ai.model === 'string' ? ai.model : null,
      summary: typeof ai.summary === 'string' ? ai.summary : null,
      activityImpact: typeof ai.activityImpact === 'string' ? ai.activityImpact : null,
      precautions: normalizeStringArray(ai.precautions),
      timingAdvice: typeof ai.timingAdvice === 'string' ? ai.timingAdvice : null,
      explanation: typeof ai.explanation === 'string' ? ai.explanation : null,
      answer: typeof ai.answer === 'string' ? ai.answer : null,
      fallbackUsed: aiFallbackUsed,
      canOverrideDecision: Boolean(ai.canOverrideDecision),
      errorCode: typeof ai.errorCode === 'string' ? ai.errorCode : null,
      errorMessage: typeof ai.errorMessage === 'string' ? ai.errorMessage : null,
    },
    isMockPreview: false,
  };
}

/**
 * Converts a live Lambda #2 response into the chat reply shape expected by AskWinterWiseView.
 */
export function adaptLambdaToChatReply(data) {
  const analysis = adaptLambdaToAnalysis(data);
  const ai = analysis.ai;
  const replyText =
    (ai.answer && ai.answer.trim()) ||
    (ai.explanation && ai.explanation.trim()) ||
    (ai.summary && ai.summary.trim()) ||
    '';

  return {
    requestId: analysis.requestId,
    reply: replyText,
    answer: ai.answer,
    explanation: ai.explanation,
    ai,
    decisionStatus: analysis.recommendationStatus,
    decisionLabel: analysis.decisionLabel,
    riskScore: analysis.riskScore,
    riskLevel: analysis.riskLevel,
    confidenceScore: analysis.confidenceScore,
    confidenceLabel: analysis.confidenceLabel,
    groundId: analysis.groundId,
    referencedMetrics: {
      tempC: analysis.metrics.tempC,
      humidity: analysis.metrics.humidity,
      windSpeedKmh: analysis.metrics.windSpeedKmh,
      visibilityM: analysis.metrics.visibilityM,
      visibilityKm: analysis.metrics.visibilityKm,
      aqi: analysis.metrics.aqi,
      pm25: analysis.metrics.pm25,
    },
    // Backend does not return followUpSuggestions[]; do not invent them in live mode.
    followUpSuggestions: [],
    answeredAt: analysis.analyzedAt,
    isMockPreview: false,
  };
}
