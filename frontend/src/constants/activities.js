/**
 * Activity definitions supported by the Activity Planner and proposed
 * Lambda #2 request payload (`activity` field — pending confirmation).
 */
export const ACTIVITIES = [
  {
    id: 'walking',
    label: 'Walking',
    icon: 'Footprints',
    description: 'Morning walks, evening strolls, and light outdoor movement.',
    defaultDuration: 45,
    sensitivity: 'Moderate fog & AQI sensitivity',
  },
  {
    id: 'cycling',
    label: 'Cycling',
    icon: 'Bike',
    description: 'Road cycling, fitness rides, and campus bike trips.',
    defaultDuration: 60,
    sensitivity: 'High wind, visibility & AQI sensitivity',
  },
  {
    id: 'travelling',
    label: 'Travelling',
    icon: 'Car',
    description: 'Intercity drives, highway transit, and early-morning trips.',
    defaultDuration: 90,
    sensitivity: 'High visibility & precipitation sensitivity',
  },
  {
    id: 'outdoor_sports',
    label: 'Outdoor Sports',
    icon: 'Trophy',
    description: 'Ground sessions, running drills, football, cricket, or athletics.',
    defaultDuration: 90,
    sensitivity: 'High AQI, chill & surface grip sensitivity',
  },
  {
    id: 'college_commute',
    label: 'College Commute',
    icon: 'GraduationCap',
    description: 'Daily transit between hostel, bus stops, and lecture blocks.',
    defaultDuration: 30,
    sensitivity: 'Moderate mist, rain & crowd timing sensitivity',
  },
  {
    id: 'outdoor_events',
    label: 'Outdoor Events',
    icon: 'CalendarDays',
    description: 'Campus gatherings, fests, open-air talks, and evening meetups.',
    defaultDuration: 120,
    sensitivity: 'Moderate wind, rain & evening chill sensitivity',
  },
];

export const DURATION_OPTIONS = [15, 30, 45, 60, 90, 120, 180];

export function getActivityById(activityId) {
  return ACTIVITIES.find((a) => a.id === activityId) || ACTIVITIES[0];
}
