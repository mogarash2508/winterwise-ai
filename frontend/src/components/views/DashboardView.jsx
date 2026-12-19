import { useState } from 'react';
import {
  Thermometer,
  Droplets,
  Wind,
  Eye,
  CloudRain,
  Sun,
  Cloud,
  CloudFog,
  CloudLightning,
  Sparkles,
  Compass,
  ArrowRight,
  AlertTriangle,
  MapPin,
  Clock,
  Activity,
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { describeWeatherCode } from '../../constants/weatherCodes';
import { getConfidenceMeta } from '../../utils/confidence';
import { isModelBasedDataSource } from '../../services/responseAdapter';
import {
  formatTemp,
  formatVisibilityKm,
  getAqiCategory,
  formatUtcToLocalTime,
} from '../../utils/formatters';
import ConfidenceBadge from '../common/ConfidenceBadge';
import SkeletonLoader from '../common/SkeletonLoader';

function WeatherHeroIcon({ condition }) {
  const cls = 'h-12 w-12 text-aurora-cyan drop-shadow-[0_0_20px_rgba(34,211,238,0.45)]';
  switch (condition) {
    case 'clear':
      return <Sun className={cls} />;
    case 'fog':
      return <CloudFog className={cls} />;
    case 'rain':
      return <CloudRain className={cls} />;
    case 'storm':
      return <CloudLightning className={cls} />;
    default:
      return <Cloud className={cls} />;
  }
}

function ForecastTooltip({ active, payload, label, mode }) {
  if (!active || !payload || !payload.length) return null;
  const p = payload[0].payload;
  return (
    <div className="rounded-xl border border-aurora-cyan/30 bg-navy-950/95 px-3.5 py-2.5 text-xs shadow-2xl backdrop-blur-xl">
      <p className="mb-1 font-mono font-semibold text-aurora-cyan">{label}</p>
      {mode === 'temp' && (
        <div className="space-y-0.5 text-slate-200">
          <p>
            Temp: <span className="font-mono font-semibold text-white">{p.tempC}°C</span>
          </p>
          <p>
            Feels like: <span className="font-mono text-sky-300">{p.feelsLikeC}°C</span>
          </p>
          <p>
            Wind: <span className="font-mono text-slate-300">{p.windSpeedKmh} km/h</span>
          </p>
        </div>
      )}
      {mode === 'aqi' && (
        <div className="space-y-0.5 text-slate-200">
          <p>
            US AQI: <span className="font-mono font-semibold text-white">{p.aqi}</span>
          </p>
          <p>
            Est. Risk: <span className="font-mono text-amber-300">{p.riskScore}/100</span>
          </p>
          <p>
            Visibility:{' '}
            <span className="font-mono text-slate-300">{(p.visibilityM / 1000).toFixed(1)} km</span>
          </p>
        </div>
      )}
      {mode === 'humidity' && (
        <div className="space-y-0.5 text-slate-200">
          <p>
            Humidity: <span className="font-mono font-semibold text-white">{p.humidity}%</span>
          </p>
          <p>
            Precip Chance: <span className="font-mono text-sky-300">{p.precipChance}%</span>
          </p>
        </div>
      )}
    </div>
  );
}

export default function DashboardView({
  conditions,
  loading,
  onNavigate,
}) {
  const [chartMode, setChartMode] = useState('temp');

  if (loading && !conditions) {
    return <SkeletonLoader variant="dashboard" />;
  }

  const record = conditions?.record;
  if (!record) return null;

  const weather = describeWeatherCode(record.weatherCode);
  const confidenceMeta = getConfidenceMeta(record.ingestConfidenceLabel);
  const aqiMeta = getAqiCategory(record.aqi);
  const hourly = (conditions.hourlyForecast || []).map((slot) => ({
    ...slot,
    hourLabel: slot.hourLabel || formatUtcToLocalTime(slot.time),
  }));
  const isStale =
    record.ingestConfidenceLabel === 'LOW' ||
    record.ingestConfidenceLabel === 'VERY_LOW' ||
    Boolean(conditions?.simulation?.simulateStale);
  const isModelBased = isModelBasedDataSource(record.dataSourceType);
  const hasPhysicalStationDistance =
    !isModelBased &&
    record.stationAvailable !== false &&
    record.distanceKm !== null &&
    record.distanceKm !== undefined &&
    Number.isFinite(Number(record.distanceKm));
  const dataSourceDisplay = isModelBased
    ? 'Model-based'
    : hasPhysicalStationDistance
      ? `${Number(record.distanceKm)} km`
      : 'No station';
  const latNum =
    record.latitude !== null && record.latitude !== undefined ? Number(record.latitude) : NaN;
  const lonNum =
    record.longitude !== null && record.longitude !== undefined ? Number(record.longitude) : NaN;
  const tempNum =
    record.tempC !== null && record.tempC !== undefined ? Number(record.tempC) : NaN;
  const hasConfidenceScore =
    record.ingestConfidenceScore !== null &&
    record.ingestConfidenceScore !== undefined &&
    Number.isFinite(Number(record.ingestConfidenceScore));
  const formattedCoords =
    Number.isFinite(latNum) && Number.isFinite(lonNum)
      ? `${latNum.toFixed(4)}°N, ${lonNum.toFixed(4)}°E`
      : 'Coordinates unavailable';

  const metrics = [
    {
      label: 'Humidity',
      value: record.humidity !== null && record.humidity !== undefined ? `${record.humidity}%` : '—',
      note:
        record.humidity === null || record.humidity === undefined
          ? 'Not reported'
          : record.humidity >= 75
            ? 'Damp winter air'
            : 'Comfortable moisture',
      icon: Droplets,
      accent: 'text-sky-300',
    },
    {
      label: 'Wind Speed',
      value:
        record.windSpeedKmh !== null && record.windSpeedKmh !== undefined
          ? `${record.windSpeedKmh} km/h`
          : '—',
      note:
        record.windSpeedKmh === null || record.windSpeedKmh === undefined
          ? 'Not reported'
          : record.windSpeedKmh >= 15
            ? 'Noticeable chill breeze'
            : 'Light ambient flow',
      icon: Wind,
      accent: 'text-cyan-300',
    },
    {
      label: 'Visibility',
      value: formatVisibilityKm(record.visibilityM),
      note:
        record.visibilityM === null || record.visibilityM === undefined
          ? 'Not reported'
          : record.visibilityM < 4000
            ? 'Mist reducing range'
            : 'Clear horizon',
      icon: Eye,
      accent: 'text-indigo-300',
    },
    {
      label: 'Precipitation',
      value:
        record.precipitationMm !== null && record.precipitationMm !== undefined
          ? `${Number(record.precipitationMm).toFixed(1)} mm`
          : '—',
      note:
        record.precipitationMm === null || record.precipitationMm === undefined
          ? 'Not reported'
          : Number(record.precipitationMm) > 0
            ? 'Active surface moisture'
            : 'Dry ground reading',
      icon: CloudRain,
      accent: 'text-teal-300',
    },
  ];

  const chartConfig = {
    temp: {
      dataKey: 'tempC',
      stroke: '#22d3ee',
      fillId: 'tempGradient',
      unit: '°',
      domain: ['dataMin - 2', 'dataMax + 2'],
    },
    aqi: {
      dataKey: 'aqi',
      stroke: '#818cf8',
      fillId: 'aqiGradient',
      unit: '',
      domain: [0, 'dataMax + 20'],
    },
    humidity: {
      dataKey: 'humidity',
      stroke: '#38bdf8',
      fillId: 'humGradient',
      unit: '%',
      domain: [20, 100],
    },
  }[chartMode];

  return (
    <div className="space-y-6 animate-fade-up">
      {/* Stale Data Banner (showcases Clear Air Window signature feature) */}
      {isStale && (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-2xl border border-rose-400/35 bg-gradient-to-r from-rose-500/15 to-amber-500/10 p-4 sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-rose-300" />
            <div>
              <p className="text-sm font-semibold text-white">
                {conditions?.simulation?.simulateStale
                  ? `Stale Simulation Active (Confidence ${hasConfidenceScore ? `${record.ingestConfidenceScore}/100` : 'Unavailable'})`
                  : `Low Clear Air Confidence Detected (${hasConfidenceScore ? `${record.ingestConfidenceScore}/100` : 'Unavailable'})`}
              </p>
              <p className="mt-0.5 text-xs leading-relaxed text-rose-100/90">
                {conditions?.simulation?.note ? (
                  conditions.simulation.note
                ) : (
                  <>
                    This reading for <span className="font-semibold">{record.groundName || record.groundId}</span>{' '}
                    {record.ageMinutes !== null && record.ageMinutes !== undefined && (
                      <>
                        is <span className="font-mono">{record.ageMinutes} min</span> old
                      </>
                    )}
                    {hasPhysicalStationDistance && (
                      <>
                        {' '}and <span className="font-mono">{record.distanceKm} km</span> away
                      </>
                    )}
                    {isModelBased && ' (model-based forecast data)'}
                    . Outdoor decisions based on stale data may be unreliable.
                  </>
                )}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('chat')}
            className="btn-ghost shrink-0 border-rose-300/30 text-xs"
          >
            Ask Why
          </button>
        </div>
      )}

      {/* Hero Atmospheric Overview */}
      <section className="glass-panel relative overflow-hidden rounded-3xl p-6 sm:p-8">
        {/* Subtle decorative frost orbs */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-aurora-cyan/15 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 left-1/3 h-56 w-56 rounded-full bg-aurora-indigo/12 blur-3xl"
        />

        <div className="relative grid gap-8 lg:grid-cols-12 lg:items-center">
          {/* Left: Temperature & Weather Identity */}
          <div className="lg:col-span-7">
            <div className="flex flex-wrap items-center gap-2 text-xs text-slate-300">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-aurora-cyan/25 bg-aurora-cyan/10 px-3 py-1 font-medium text-sky-100">
                <MapPin className="h-3.5 w-3.5 text-aurora-cyan" />
                {record.groundName} · Madurai, TN
              </span>
              <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1 font-mono text-[11px] text-slate-400">
                {formattedCoords}
              </span>
              {conditions.isMockPreview && (
                <span className="rounded-full border border-indigo-400/25 bg-indigo-500/10 px-2.5 py-1 text-[11px] font-medium text-indigo-200">
                  Mock Preview
                </span>
              )}
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-5 sm:gap-7">
              <WeatherHeroIcon condition={weather.condition} />
              <div>
                <div className="flex items-baseline gap-2">
                  <span className="font-display text-6xl font-bold tracking-tight text-white sm:text-7xl tabular-nums">
                    {Number.isFinite(tempNum) ? tempNum.toFixed(1) : '—'}
                  </span>
                  <span className="font-display text-2xl font-medium text-sky-300">°C</span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 text-sm text-slate-300">
                  <span className="font-semibold text-white">{weather.label}</span>
                  <span className="h-1 w-1 rounded-full bg-slate-500" />
                  <span className="inline-flex items-center gap-1 text-sky-200">
                    <Thermometer className="h-3.5 w-3.5 text-aurora-cyan" />
                    Feels like{' '}
                    <span className="font-mono font-medium">
                      {conditions.feelsLikeC !== null
                        ? formatTemp(conditions.feelsLikeC)
                        : '—'}
                    </span>
                  </span>
                </div>
              </div>
            </div>

            <p className="mt-4 max-w-xl text-sm leading-relaxed text-slate-300/90">
              {weather.detail} Air quality is currently{' '}
              <span className={`font-semibold ${aqiMeta.color}`}>
                {record.aqi !== null && record.aqi !== undefined
                  ? `${aqiMeta.label} (${record.aqiScale === 'us_aqi' ? 'US AQI' : record.aqiScale || 'AQI'} ${record.aqi})`
                  : 'unavailable'}
              </span>
              {record.pm25 !== null && record.pm25 !== undefined && (
                <>
                  {' '}with PM2.5 at{' '}
                  <span className="font-mono text-slate-100">
                    {record.pm25} {record.pmUnit || 'ug/m3'}
                  </span>
                </>
              )}
              .
            </p>

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={() => onNavigate('planner')}
                className="btn-primary"
              >
                <Compass className="h-4 w-4" />
                Plan an Activity
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onNavigate('chat')}
                className="btn-ghost"
              >
                <Sparkles className="h-4 w-4 text-aurora-cyan" />
                Ask WinterWise
              </button>
            </div>
          </div>

          {/* Right: Clear Air Confidence Panel */}
          <div className="lg:col-span-5">
            <div className="rounded-2xl border border-sky-200/15 bg-navy-950/55 p-5 backdrop-blur-md">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-sky-300">
                    Clear Air Confidence
                  </p>
                  <p className="mt-0.5 text-xs text-slate-400">{confidenceMeta.text}</p>
                </div>
                <ConfidenceBadge
                  score={record.ingestConfidenceScore}
                  label={record.ingestConfidenceLabel}
                  compact
                />
              </div>

              <div className="mt-4 flex items-baseline gap-2">
                <span className="font-mono text-4xl font-bold text-white tabular-nums">
                  {hasConfidenceScore ? record.ingestConfidenceScore : '—'}
                </span>
                <span className="font-mono text-sm text-slate-500">/ 100</span>
                <span className="ml-auto font-mono text-xs font-semibold tracking-wider text-slate-300">
                  {confidenceMeta.label}
                </span>
              </div>

              <div className="mt-3 h-2 w-full overflow-hidden rounded-full bg-white/[0.08]">
                {hasConfidenceScore && (
                  <div
                    className={`h-full rounded-full transition-all duration-700 ${confidenceMeta.barClass}`}
                    style={{ width: `${Math.max(4, Math.min(100, Number(record.ingestConfidenceScore)))}%` }}
                  />
                )}
              </div>

              <div className="mt-5 grid grid-cols-3 gap-3 border-t border-white/[0.08] pt-4 text-xs">
                <div>
                  <p className="text-slate-500">Reading Age</p>
                  <p className="mt-0.5 font-mono font-semibold text-slate-100">
                    {record.ageMinutes !== null && record.ageMinutes !== undefined
                      ? `${record.ageMinutes} min`
                      : '—'}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Data Source</p>
                  <p className="mt-0.5 font-mono font-semibold text-slate-100">
                    {dataSourceDisplay}
                  </p>
                </div>
                <div>
                  <p className="text-slate-500">Updated</p>
                  <p className="mt-0.5 font-mono font-semibold text-slate-100">
                    {formatUtcToLocalTime(record.fetchedAt)}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Primary Weather Metrics Strip */}
      <section className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        {metrics.map((m) => {
          const Icon = m.icon;
          return (
            <div
              key={m.label}
              className="glass-panel glass-panel-hover rounded-2xl p-5"
            >
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  {m.label}
                </span>
                <Icon className={`h-4 w-4 ${m.accent}`} />
              </div>
              <p className="mt-3 font-mono text-2xl font-bold text-white tabular-nums sm:text-3xl">
                {m.value}
              </p>
              <p className="mt-1 text-xs text-slate-400">{m.note}</p>
            </div>
          );
        })}
      </section>

      {/* Air Quality Intelligence Bar */}
      <section className="glass-panel rounded-2xl p-5">
        <div className="flex flex-col gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-indigo-400/25 bg-indigo-500/10 text-indigo-300">
              <Activity className="h-5 w-5" />
            </div>
            <div>
              <h2 className="font-display text-base font-semibold text-white">
                Air Quality Telemetry
              </h2>
              <p className="text-xs text-slate-400">
                Source: <span className="font-mono text-slate-300">{record.airQualitySource}</span>
                {isModelBased && (
                  <>
                    {' '}· <span className="text-sky-300">Model-based</span>
                  </>
                )}
                {' '}· Scale: <span className="font-mono text-slate-300">{record.aqiScale}</span>
              </p>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-6 sm:gap-10">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">
                {record.aqiScale === 'us_aqi' ? 'US AQI' : record.aqiScale || 'AQI'}
              </p>
              <div className="mt-0.5 flex items-baseline gap-2">
                <span className="font-mono text-2xl font-bold text-white tabular-nums">
                  {record.aqi !== null && record.aqi !== undefined ? record.aqi : '—'}
                </span>
                {record.aqi !== null && record.aqi !== undefined && (
                  <span className={`text-xs font-semibold ${aqiMeta.color}`}>{aqiMeta.label}</span>
                )}
              </div>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">PM2.5</p>
              <p className="mt-0.5 font-mono text-2xl font-bold text-white tabular-nums">
                {record.pm25 !== null && record.pm25 !== undefined ? record.pm25 : '—'}{' '}
                <span className="text-xs font-normal text-slate-400">
                  {record.pmUnit || 'ug/m3'}
                </span>
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-slate-500">PM10</p>
              <p className="mt-0.5 font-mono text-2xl font-bold text-white tabular-nums">
                {record.pm10 !== null && record.pm10 !== undefined ? record.pm10 : '—'}{' '}
                <span className="text-xs font-normal text-slate-400">
                  {record.pmUnit || 'ug/m3'}
                </span>
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Hourly Forecast Chart & Timeline */}
      <section className="glass-panel rounded-3xl p-5 sm:p-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-aurora-cyan" />
              <h2 className="font-display text-lg font-semibold text-white">
                12-Hour Outlook
              </h2>
            </div>
            <p className="mt-0.5 text-xs text-slate-400">
              {conditions.isMockPreview
                ? 'Simulated hourly trend preview (Lambda #1 stores current snapshot).'
                : 'Hourly forecast returned by Lambda #2.'}
            </p>
          </div>

          <div className="inline-flex rounded-xl border border-sky-200/10 bg-navy-950/60 p-1">
            {[
              { id: 'temp', label: 'Temperature' },
              { id: 'aqi', label: 'US AQI' },
              { id: 'humidity', label: 'Humidity' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setChartMode(tab.id)}
                className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                  chartMode === tab.id
                    ? 'bg-aurora-cyan/20 text-aurora-cyan ring-1 ring-aurora-cyan/30'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {hourly.length > 0 ? (
          <>
            <div className="mt-6 h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={hourly} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="tempGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.42} />
                      <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="aqiGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#818cf8" stopOpacity={0.42} />
                      <stop offset="95%" stopColor="#818cf8" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="humGradient" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.42} />
                      <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    stroke="rgba(148, 163, 184, 0.08)"
                    strokeDasharray="4 4"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="hourLabel"
                    tick={{ fill: '#94a3b8', fontSize: 11, fontFamily: 'JetBrains Mono' }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    domain={chartConfig.domain}
                    tick={{ fill: '#64748b', fontSize: 11, fontFamily: 'JetBrains Mono' }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(v) => `${v}${chartConfig.unit}`}
                  />
                  <Tooltip content={<ForecastTooltip mode={chartMode} />} />
                  <Area
                    type="monotone"
                    dataKey={chartConfig.dataKey}
                    stroke={chartConfig.stroke}
                    strokeWidth={2.5}
                    fillOpacity={1}
                    fill={`url(#${chartConfig.fillId})`}
                    activeDot={{ r: 5, fill: '#fff', stroke: chartConfig.stroke, strokeWidth: 2 }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            {/* Compact hourly pills */}
            <div className="mt-5 flex gap-2.5 overflow-x-auto pb-2">
              {hourly.slice(0, 8).map((slot, idx) => (
                <div
                  key={slot.time}
                  className={`min-w-[92px] shrink-0 rounded-xl border px-3 py-2.5 text-center transition ${
                    idx === 0
                      ? 'border-aurora-cyan/35 bg-aurora-cyan/10'
                      : 'border-white/[0.08] bg-navy-950/45'
                  }`}
                >
                  <p className="font-mono text-[11px] text-slate-400">
                    {idx === 0 ? 'Now' : slot.hourLabel}
                  </p>
                  <p className="mt-1 font-mono text-base font-bold text-white tabular-nums">
                    {slot.tempC}°
                  </p>
                  <p className="mt-0.5 font-mono text-[10px] text-sky-300">
                    AQI {slot.aqi}
                  </p>
                </div>
              ))}
            </div>
          </>
        ) : (
          <div className="mt-6 rounded-2xl border border-dashed border-sky-200/15 bg-navy-950/40 px-4 py-10 text-center text-sm text-slate-400">
            Hourly forecast is not yet supplied by the live backend response. Current ground snapshot is active above.
          </div>
        )}
      </section>
    </div>
  );
}
