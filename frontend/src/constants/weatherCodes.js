/**
 * WMO Weather interpretation codes used by Open-Meteo (`weatherCode`).
 */
const WEATHER_CODE_MAP = {
  0: { label: 'Clear Sky', condition: 'clear', detail: 'Unobstructed winter sky with steady visibility.' },
  1: { label: 'Mainly Clear', condition: 'clear', detail: 'Mostly clear skies with mild atmospheric haze.' },
  2: { label: 'Partly Cloudy', condition: 'cloudy', detail: 'Scattered high clouds softening ambient glare.' },
  3: { label: 'Overcast', condition: 'overcast', detail: 'Dense cloud cover trapping cool surface air.' },
  45: { label: 'Winter Fog', condition: 'fog', detail: 'Surface fog lowering horizontal visibility significantly.' },
  48: { label: 'Dense Mist', condition: 'fog', detail: 'Persistent mist/rime conditions near open grounds.' },
  51: { label: 'Light Drizzle', condition: 'rain', detail: 'Fine drizzle making paved surfaces damp.' },
  53: { label: 'Moderate Drizzle', condition: 'rain', detail: 'Steady drizzle increasing evaporative chill.' },
  55: { label: 'Dense Drizzle', condition: 'rain', detail: 'Heavy drizzle with reduced stopping visibility.' },
  61: { label: 'Light Rain', condition: 'rain', detail: 'Passing light winter showers.' },
  63: { label: 'Moderate Rain', condition: 'rain', detail: 'Consistent rainfall; outdoor grounds may be slick.' },
  65: { label: 'Heavy Rain', condition: 'rain', detail: 'Heavy rainfall; delay non-essential outdoor activity.' },
  80: { label: 'Rain Showers', condition: 'rain', detail: 'Brief localized winter showers.' },
  81: { label: 'Moderate Showers', condition: 'rain', detail: 'Intermittent moderate showers across open zones.' },
  95: { label: 'Thunderstorm', condition: 'storm', detail: 'Convective storm activity; move indoors promptly.' },
};

export function describeWeatherCode(code) {
  const numeric = Number(code);
  return (
    WEATHER_CODE_MAP[numeric] || {
      label: 'Variable Winter Sky',
      condition: 'cloudy',
      detail: 'Mixed atmospheric conditions observed near this ground.',
    }
  );
}
