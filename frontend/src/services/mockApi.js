import { getGroundById } from '../constants/grounds';
import { getActivityById } from '../constants/activities';
import { describeWeatherCode } from '../constants/weatherCodes';
import { computeConfidence } from '../utils/confidence';
import { getTodayInputDate } from '../utils/formatters';

/**
 * MOCK API — FOR LOCAL DEVELOPMENT ONLY.
 * Mirrors the exact DynamoDB `WinterWiseData` schema from `backend/ingest/lambda_function.py`
 * and the proposed (pending confirmation) Lambda #2 response shape documented in API_CONTRACT.md.
 *
 * When VITE_USE_MOCK_API=false, src/services/api.js NEVER calls this module.
 */

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function isoMinutesAgo(minutesAgo) {
  return new Date(Date.now() - minutesAgo * 60_000).toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function buildRecord(groundId) {
  const ground = getGroundById(groundId);

  const presets = {
    GROUND_EAST: {
      ageMinutes: 12,
      tempC: 21.4,
      feelsLikeC: 21.8,
      humidity: 76,
      windSpeedKmh: 10.8,
      weatherCode: 2,
      precipitationMm: 0.0,
      precipitationIntervalSeconds: 900,
      visibilityM: 7600,
      pm25: 17.8,
      pm10: 31.4,
      aqi: 62,
    },
    GROUND_WEST: {
      ageMinutes: 26,
      tempC: 20.6,
      feelsLikeC: 19.9,
      humidity: 84,
      windSpeedKmh: 14.2,
      weatherCode: 45,
      precipitationMm: 0.2,
      precipitationIntervalSeconds: 900,
      visibilityM: 3200,
      pm25: 29.4,
      pm10: 48.2,
      aqi: 88,
    },
    GROUND_CITY: {
      ageMinutes: 42,
      tempC: 22.8,
      feelsLikeC: 23.1,
      humidity: 68,
      windSpeedKmh: 16.5,
      weatherCode: 3,
      precipitationMm: 0.4,
      precipitationIntervalSeconds: 900,
      visibilityM: 5100,
      pm25: 42.6,
      pm10: 71.0,
      aqi: 118,
    },
    // Matches _build_stale_item() in backend/ingest/lambda_function.py
    GROUND_STALE: {
      ageMinutes: 140,
      tempC: 18.5,
      feelsLikeC: 18.1,
      humidity: 62,
      windSpeedKmh: 9.0,
      weatherCode: 3,
      precipitationMm: 0.0,
      precipitationIntervalSeconds: null,
      visibilityM: 8000,
      pm25: 12.4,
      pm10: 21.0,
      aqi: 45,
    },
  };

  const p = presets[ground.groundId] || presets.GROUND_EAST;
  const fetchedAt = isoMinutesAgo(0);
  const sourceTimestamp = isoMinutesAgo(p.ageMinutes);
  // Mock/demo confidence calculation mirrors Lambda #1's ingest heuristic (not live Lambda #2).
  // Live Lambda #2 computes air-quality confidence from freshness, completeness, and provenance
  // without using physical station distance for model-based Open-Meteo data.
  const { score, label } = computeConfidence(p.ageMinutes, ground.distanceKm);

  const record = {
    groundId: ground.groundId,
    timestamp: fetchedAt,
    groundName: ground.groundName,
    latitude: ground.latitude,
    longitude: ground.longitude,
    dataSourceType: 'gridded-model',
    fetchedAt,
    sourceTimestamp,
    weatherValidTime: sourceTimestamp,
    airQualityValidTime: sourceTimestamp,
    weatherSource: 'open-meteo-forecast',
    airQualitySource: 'open-meteo-air-quality',
    stationAvailable: false,
    // Kept for DynamoDB WinterWiseData schema parity in mock mode only; NOT a physical station distance.
    distanceKm: ground.distanceKm,
    ageMinutes: p.ageMinutes,
    tempC: p.tempC,
    humidity: p.humidity,
    windSpeedKmh: p.windSpeedKmh,
    weatherCode: p.weatherCode,
    precipitationMm: p.precipitationMm,
    precipitationIntervalSeconds: p.precipitationIntervalSeconds,
    visibilityM: p.visibilityM,
    pm25: p.pm25,
    pm10: p.pm10,
    aqi: p.aqi,
    aqiScale: 'us_aqi',
    pmUnit: 'ug/m3',
    ingestConfidenceScore: score,
    ingestConfidenceLabel: label,
  };

  return { record, feelsLikeC: p.feelsLikeC };
}

function buildHourlyForecast(record, baseFeelsLike) {
  const now = new Date();
  const points = [];
  const tempOffsets = [0, 0.8, 1.9, 2.7, 3.1, 2.8, 1.9, 0.6, -0.5, -1.4, -2.0, -2.4];
  const windOffsets = [0, 0.8, 1.6, 2.4, 2.9, 2.1, 1.2, 0.2, -0.6, -1.1, -1.4, -1.0];
  const humOffsets = [0, -3, -8, -12, -14, -11, -6, 1, 5, 8, 10, 12];
  const aqiOffsets = [0, -4, -9, -14, -16, -12, -6, 2, 7, 10, 8, 5];

  for (let i = 0; i < 12; i += 1) {
    const t = new Date(now.getTime() + i * 3600_000);
    const tempC = Number((record.tempC + tempOffsets[i]).toFixed(1));
    const feelsLikeC = Number((baseFeelsLike + tempOffsets[i] - windOffsets[i] * 0.18).toFixed(1));
    const humidity = Math.max(32, Math.min(98, Math.round(record.humidity + humOffsets[i])));
    const windSpeedKmh = Math.max(3, Number((record.windSpeedKmh + windOffsets[i]).toFixed(1)));
    const aqi = Math.max(20, Math.min(200, Math.round(record.aqi + aqiOffsets[i])));
    const visibilityM = Math.max(
      1800,
      Math.min(10000, Math.round(record.visibilityM + (i >= 2 && i <= 6 ? 1800 : -450)))
    );
    const precipChance = Math.min(
      85,
      Math.max(5, Math.round((record.precipitationMm > 0 ? 45 : 10) + (humidity - 65) * 0.8))
    );
    const riskScore = Math.max(
      12,
      Math.min(
        92,
        Math.round(
          aqi * 0.34 +
            (visibilityM < 4000 ? 24 : visibilityM < 6500 ? 11 : 4) +
            (windSpeedKmh > 16 ? 14 : 5) +
            (record.precipitationMm > 0 ? 12 : 0)
        )
      )
    );

    points.push({
      time: t.toISOString(),
      hourLabel: t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      tempC,
      feelsLikeC,
      humidity,
      windSpeedKmh,
      precipitationMm: Number(
        Math.max(0, record.precipitationMm + (precipChance > 55 ? 0.2 : -0.1)).toFixed(1)
      ),
      precipChance,
      visibilityM,
      weatherCode: record.weatherCode,
      aqi,
      riskScore,
    });
  }
  return points;
}

function computeActivityRisk(record, activityId, startTime = '06:30') {
  const hour = Number(String(startTime).split(':')[0]) || 6;
  const isEarlyMorning = hour >= 5 && hour <= 7;
  const isMidday = hour >= 10 && hour <= 15;
  const isLateEvening = hour >= 18 || hour <= 4;

  const weights = {
    walking: { aqi: 0.35, vis: 0.25, wind: 0.15, precip: 0.4 },
    cycling: { aqi: 0.55, vis: 0.55, wind: 0.5, precip: 0.55 },
    travelling: { aqi: 0.15, vis: 0.85, wind: 0.25, precip: 0.6 },
    outdoor_sports: { aqi: 0.65, vis: 0.4, wind: 0.35, precip: 0.65 },
    college_commute: { aqi: 0.3, vis: 0.45, wind: 0.25, precip: 0.55 },
    outdoor_events: { aqi: 0.3, vis: 0.3, wind: 0.55, precip: 0.75 },
  };
  const w = weights[activityId] || weights.walking;

  const aqiFactor = Math.min(100, (record.aqi / 150) * 100);
  const visFactor = Math.max(0, Math.min(100, ((9000 - record.visibilityM) / 7000) * 100));
  const windFactor = Math.min(100, (record.windSpeedKmh / 28) * 100);
  const precipFactor = record.precipitationMm > 0 ? 55 + record.precipitationMm * 30 : 8;
  const timePenalty = isEarlyMorning ? 10 : isLateEvening ? 6 : isMidday ? -8 : 0;

  const raw =
    (aqiFactor * w.aqi + visFactor * w.vis + windFactor * w.wind + precipFactor * w.precip) /
      (w.aqi + w.vis + w.wind + w.precip) +
    timePenalty;

  return Math.max(8, Math.min(95, Math.round(raw)));
}

export async function mockFetchConditions(groundId) {
  await delay(420);
  const { record, feelsLikeC } = buildRecord(groundId);
  const hourlyForecast = buildHourlyForecast(record, feelsLikeC);

  return {
    record,
    feelsLikeC,
    hourlyForecast,
    isMockPreview: true,
  };
}

export async function mockAnalyzeActivity(payload) {
  await delay(760);
  const {
    groundId = 'GROUND_EAST',
    activity = 'cycling',
    date = getTodayInputDate(),
    startTime = '06:30',
    durationMinutes = 60,
  } = payload || {};

  const { record } = buildRecord(groundId);
  const act = getActivityById(activity);
  const weatherInfo = describeWeatherCode(record.weatherCode);
  const riskScore = computeActivityRisk(record, act.id, startTime);

  const isLowConfidence = record.ingestConfidenceLabel === 'LOW';
  let riskLevel = 'LOW';
  let recommendationStatus = 'RECOMMENDED';
  if (riskScore > 65) {
    riskLevel = 'HIGH';
    recommendationStatus = 'AVOID';
  } else if (riskScore > 35) {
    riskLevel = 'MODERATE';
    recommendationStatus = 'CAUTION';
  }
  if (isLowConfidence) {
    recommendationStatus = 'LOW_CONFIDENCE';
  }

  const precautionsByActivity = {
    walking: [
      `Carry a lightweight breathable shell — humidity is ${record.humidity}% with ${record.windSpeedKmh} km/h breeze.`,
      record.visibilityM < 5000
        ? 'Stick to lit campus footpaths while mist reduces visibility.'
        : 'Stay hydrated even in cool winter air.',
      record.aqi > 80
        ? 'Reduce brisk pace near road edges due to elevated PM2.5 readings.'
        : 'Comfortable air quality for steady-paced outdoor walking.',
    ],
    cycling: [
      'Use a high-contrast front beam and blinking rear light in hazy conditions.',
      `Expect ${record.windSpeedKmh} km/h gusts across open stretches near ${record.groundName}.`,
      record.aqi > 90
        ? 'Consider a light particulate mask and avoid heavy sprinting intervals.'
        : 'Keep a light windproof layer zipped for the first 15 minutes.',
    ],
    travelling: [
      `Current visibility is ${(record.visibilityM / 1000).toFixed(1)} km — keep low-beam headlights on during early departures.`,
      record.precipitationMm > 0
        ? 'Allow extra braking distance on damp tarmac and highway bends.'
        : 'Check windshield defogger before setting off.',
      'Re-check live ground readings 20 minutes before departure.',
    ],
    outdoor_sports: [
      'Extend your dynamic warm-up by 8–10 minutes in cool morning air.',
      record.aqi > 85
        ? 'Limit high-intensity aerobic drills until AQI dips below 75.'
        : 'Good window for moderate-to-high tempo ground drills.',
      record.precipitationMm > 0
        ? 'Inspect turf or court grip before running sharp cut maneuvers.'
        : 'Pack an extra dry tee for cooldown after the session.',
    ],
    college_commute: [
      'Add a 10-minute buffer if commuting through misty corridors or damp junctions.',
      'Keep electronics inside a water-resistant sleeve during high humidity.',
      'Pair a light jacket with breathable layers for warm midday classrooms.',
    ],
    outdoor_events: [
      `Plan shaded or sheltered edges — humidity sits at ${record.humidity}% with ${weatherInfo.label.toLowerCase()}.`,
      record.precipitationMm > 0
        ? 'Have a covered backup bay ready for audio gear and seating.'
        : 'Set up lighting and wind-anchored signage for evening drop in temperatures.',
      'Share hydration cues and timing updates with attendees.',
    ],
  };

  const betterTimings = [
    {
      window: '09:30 – 11:00',
      riskScore: Math.max(14, riskScore - 18),
      reason: 'Solar warming clears morning mist and stabilizes visibility above 8 km.',
    },
    {
      window: '16:00 – 17:30',
      riskScore: Math.max(18, riskScore - 12),
      reason: 'Balanced ambient temperature with softer wind chill before evening haze builds.',
    },
  ];

  const alternativesByActivity = {
    cycling: [
      {
        activity: 'walking',
        label: 'Brisk Walking',
        reason: 'Lower wind-chill exposure and safer reaction margins in reduced visibility.',
      },
      {
        activity: 'outdoor_sports',
        label: 'Indoor Mobility / Light Warm-Up',
        reason: 'Avoids prolonged exposure to elevated roadside PM2.5.',
      },
    ],
    outdoor_sports: [
      {
        activity: 'walking',
        label: 'Low-Impact Recovery Walk',
        reason: 'Maintains movement with reduced respiratory load.',
      },
      {
        activity: 'college_commute',
        label: 'Short Campus Loop',
        reason: 'Shorter exposure window near cleaner hostel air.',
      },
    ],
    travelling: [
      {
        activity: 'college_commute',
        label: 'Delay Departure by 60–90 min',
        reason: 'Allows winter haze and surface condensation to dissipate.',
      },
    ],
    walking: [
      {
        activity: 'outdoor_events',
        label: 'Mid-Morning Covered Courtyard Session',
        reason: 'Comfortable airflow without early morning dampness.',
      },
    ],
    college_commute: [
      {
        activity: 'travelling',
        label: 'Covered Shuttle / Shared Transit',
        reason: 'Minimizes direct chill and particulate exposure.',
      },
    ],
    outdoor_events: [
      {
        activity: 'walking',
        label: 'Semi-Open Pavilion Format',
        reason: 'Preserves airflow while protecting against drizzle and gusting wind.',
      },
    ],
  };

  return {
    groundId: record.groundId,
    groundName: record.groundName,
    activity: act.id,
    activityLabel: act.label,
    plannedWindow: { date, startTime, durationMinutes: Number(durationMinutes) },
    riskScore,
    riskLevel,
    recommendationStatus,
    confidenceScore: record.ingestConfidenceScore,
    confidenceLabel: record.ingestConfidenceLabel,
    staleWarning: isLowConfidence
      ? `Mock demo reading for ${record.groundName} is simulated as ${record.ageMinutes} min old (Confidence: ${record.ingestConfidenceScore}/100, model-based demo data). Treat this estimate cautiously and switch to a fresher ground.`
      : null,
    summary: isLowConfidence
      ? `Clear Air Confidence is LOW (${record.ingestConfidenceScore}/100). Preliminary estimate for ${act.label.toLowerCase()} suggests ${riskLevel.toLowerCase()} risk, but the source reading is stale.`
      : `${weatherInfo.label} over ${record.groundName} results in a ${riskLevel.toLowerCase()} winter risk score (${riskScore}/100) for ${act.label.toLowerCase()} starting at ${startTime}.`,
    weatherImpact: `Ambient temperature is ${record.tempC.toFixed(1)}°C with ${record.humidity}% humidity, ${record.windSpeedKmh} km/h wind, ${(record.visibilityM / 1000).toFixed(1)} km visibility, and US AQI ${record.aqi} (PM2.5 ${record.pm25} µg/m³). ${weatherInfo.detail}`,
    precautions: precautionsByActivity[act.id] || precautionsByActivity.walking,
    betterTimings,
    alternatives: alternativesByActivity[act.id] || alternativesByActivity.walking,
    metrics: record,
    analyzedAt: new Date().toISOString(),
    model: 'mock-gemini-preview',
    isMockPreview: true,
  };
}

export async function mockAskWinterWise(payload) {
  await delay(680);
  const { groundId = 'GROUND_EAST', message = '', context = {} } = payload || {};
  const { record } = buildRecord(groundId);
  const lower = message.toLowerCase();
  const act = getActivityById(context.selectedActivity || 'cycling');

  let reply = '';
  if (lower.includes('compare') || lower.includes('ground') || lower.includes('west') || lower.includes('city')) {
    const east = buildRecord('GROUND_EAST').record;
    const west = buildRecord('GROUND_WEST').record;
    const city = buildRecord('GROUND_CITY').record;
    reply =
      `Comparing Madurai grounds right now:\n` +
      `• **${east.groundName}** — ${east.tempC.toFixed(1)}°C, AQI ${east.aqi}, Visibility ${(east.visibilityM / 1000).toFixed(1)} km, Confidence **${east.ingestConfidenceScore}/100 (${east.ingestConfidenceLabel})** *(best pick)*\n` +
      `• **${west.groundName}** — ${west.tempC.toFixed(1)}°C, AQI ${west.aqi}, Visibility ${(west.visibilityM / 1000).toFixed(1)} km, Confidence **${west.ingestConfidenceScore}/100 (${west.ingestConfidenceLabel})** *(mist advisory)*\n` +
      `• **${city.groundName}** — ${city.tempC.toFixed(1)}°C, AQI ${city.aqi}, Visibility ${(city.visibilityM / 1000).toFixed(1)} km, Confidence **${city.ingestConfidenceScore}/100 (${city.ingestConfidenceLabel})** *(elevated PM2.5)*\n\n` +
      `For cleaner air and fresher data, **${east.groundName}** is your strongest option.`;
  } else if (lower.includes('stale') || lower.includes('confidence') || lower.includes('trust') || lower.includes('fresh')) {
    reply =
      `**Mock Mode Note:** This local preview uses a demo freshness heuristic (\`${record.ageMinutes} min\` simulated age) and configured ingest offsets — it does **not** represent a distance to a physical weather station.\n\n` +
      `In **Live Mode**, AWS Lambda #2 scores Clear Air Confidence from air-quality **freshness, completeness, and provenance** only. Because Open-Meteo data is **model-based** (\`model_based\`), there is no physical monitoring station distance.\n\n` +
      `Currently in mock preview, **${record.groundName}** is **${record.ageMinutes} min old** with confidence **${record.ingestConfidenceScore}/100 (${record.ingestConfidenceLabel})**.` +
      (record.ingestConfidenceLabel === 'LOW'
        ? ` Because this falls below 40, WinterWise flags it as stale and recommends avoiding confident outdoor decisions until a fresh reading arrives.`
        : ` This meets our freshness standard for mock preview planning.`);
  } else if (lower.includes('best time') || lower.includes('when') || lower.includes('timing')) {
    reply =
      `At **${record.groundName}** (Confidence ${record.ingestConfidenceScore}/100 · ${record.ingestConfidenceLabel}), the cleanest window today is **09:30 – 11:00**. ` +
      `Morning mist lifts above 8 km visibility and AQI eases down from **${record.aqi}** as light mixing increases. ` +
      `A secondary balanced slot is **16:00 – 17:30** before evening humidity rises again.`;
  } else if (lower.includes('pack') || lower.includes('wear') || lower.includes('gear') || lower.includes('precaution')) {
    reply =
      `For **${act.label}** at **${record.groundName}** (${record.tempC.toFixed(1)}°C, ${record.humidity}% humidity, ${record.windSpeedKmh} km/h wind):\n` +
      `1. **Layering:** Breathable base + light wind-resistant outer layer.\n` +
      `2. **Visibility:** Reflective strip or compact light if moving before 07:30.\n` +
      `3. **Air Quality:** US AQI is **${record.aqi}** (PM2.5 ${record.pm25} µg/m³)` +
      (record.aqi > 90 ? ' — keep a particulate mask handy.' : ' — comfortable for regular breathing.');
  } else {
    reply =
      `Based on the latest snapshot for **${record.groundName}** (Clear Air Confidence **${record.ingestConfidenceScore}/100 · ${record.ingestConfidenceLabel}**): ` +
      `It is currently **${record.tempC.toFixed(1)}°C** with **${record.humidity}%** humidity, **${record.windSpeedKmh} km/h** wind, **${(record.visibilityM / 1000).toFixed(1)} km** visibility, and **US AQI ${record.aqi}**.\n\n` +
      `For **${act.label}**, risk is moderate during damp early-morning hours. Shifting slightly later into mid-morning improves both visibility and air dispersion.`;
  }

  return {
    reply,
    confidenceScore: record.ingestConfidenceScore,
    confidenceLabel: record.ingestConfidenceLabel,
    groundId: record.groundId,
    referencedMetrics: {
      tempC: record.tempC,
      humidity: record.humidity,
      windSpeedKmh: record.windSpeedKmh,
      visibilityM: record.visibilityM,
      aqi: record.aqi,
      pm25: record.pm25,
    },
    followUpSuggestions: [
      'What is the best time window today?',
      'Compare with West Sports Complex',
      'How reliable is this data reading?',
    ],
    answeredAt: new Date().toISOString(),
    isMockPreview: true,
  };
}

export const INITIAL_MOCK_SCHEDULE = [
  {
    id: 'sched-1',
    activity: 'cycling',
    activityLabel: 'Cycling',
    groundId: 'GROUND_EAST',
    groundName: 'East Hostel Ground',
    date: getTodayInputDate(),
    startTime: '06:30',
    durationMinutes: 60,
    riskScore: 34,
    recommendationStatus: 'RECOMMENDED',
    confidenceScore: 91,
    confidenceLabel: 'HIGH',
    weatherNote: 'Cool 21.4°C, light breeze, steady visibility (7.6 km).',
    weatherChanged: false,
    updatedAt: isoMinutesAgo(12),
  },
  {
    id: 'sched-2',
    activity: 'outdoor_sports',
    activityLabel: 'Outdoor Sports',
    groundId: 'GROUND_WEST',
    groundName: 'West Sports Complex',
    date: getTodayInputDate(),
    startTime: '07:30',
    durationMinutes: 90,
    riskScore: 61,
    recommendationStatus: 'CAUTION',
    confidenceScore: 78,
    confidenceLabel: 'HIGH',
    weatherNote: 'Visibility dropped to 3.2 km due to dense winter mist; AQI rose to 88.',
    weatherChanged: true,
    changeSummary: 'Fog advisory triggered — consider shifting start to 09:30.',
    updatedAt: isoMinutesAgo(26),
  },
  {
    id: 'sched-3',
    activity: 'college_commute',
    activityLabel: 'College Commute',
    groundId: 'GROUND_EAST',
    groundName: 'East Hostel Ground',
    date: getTodayInputDate(),
    startTime: '08:45',
    durationMinutes: 30,
    riskScore: 26,
    recommendationStatus: 'RECOMMENDED',
    confidenceScore: 91,
    confidenceLabel: 'HIGH',
    weatherNote: 'Mist clearing ahead of morning lectures; comfortable airflow.',
    weatherChanged: false,
    updatedAt: isoMinutesAgo(18),
  },
];
