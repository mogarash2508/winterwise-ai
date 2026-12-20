/**
 * Ground locations mirroring backend/ingest/lambda_function.py.
 * Coordinates match the DynamoDB WinterWiseData ingest configuration.
 *
 * NOTE: Configured `distanceKm` values are ingest/demo parameters only — they are
 * NOT verified physical weather-station or air-quality station distances.
 * Open-Meteo data is model-based ("gridded-model" in Lambda #1 / "model_based" in Lambda #2).
 */
export const GROUNDS = [
  {
    groundId: 'GROUND_EAST',
    groundName: 'East Hostel Ground',
    region: 'Madurai, TN',
    latitude: 9.8821,
    longitude: 78.0815,
    distanceKm: 0.6,
    isStaleDemo: false,
  },
  {
    groundId: 'GROUND_WEST',
    groundName: 'West Sports Complex',
    region: 'Madurai, TN',
    latitude: 9.895,
    longitude: 78.065,
    distanceKm: 1.8,
    isStaleDemo: false,
  },
  {
    groundId: 'GROUND_CITY',
    groundName: 'City Public Ground',
    region: 'Madurai, TN',
    latitude: 9.9252,
    longitude: 78.1198,
    distanceKm: 3.2,
    isStaleDemo: false,
  },
  {
    groundId: 'GROUND_STALE',
    groundName: 'Simulated Stale Ground',
    region: 'Madurai, TN',
    latitude: 9.94,
    longitude: 78.14,
    distanceKm: 6.2,
    isStaleDemo: true,
  },
];

export const DEFAULT_GROUND_ID = 'GROUND_EAST';

export function getGroundById(groundId) {
  return GROUNDS.find((g) => g.groundId === groundId) || GROUNDS[0];
}
