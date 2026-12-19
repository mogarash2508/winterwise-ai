/**
 * Ground locations directly mirroring backend/ingest/lambda_function.py.
 * Coordinates and distanceKm match the DynamoDB WinterWiseData ingest config.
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
