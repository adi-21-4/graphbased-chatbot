// How far a scheme reaches. Cap colours follow Indian road milestones:
// yellow for national highways, green for state highways, blue for city and district roads.
export const REACH = {
  local: { label: 'City or district', cap: '#1f5fa8' },
  state: { label: 'Whole state', cap: '#1e8a4c' },
  national: { label: 'Across India', cap: '#f5b800' }
}

// Locations look like "Patna, Bihar", "Bihar" or "National".
export function reachOf(location) {
  if (!location || location === 'National' || location === 'Pan-India') return 'national'
  return location.includes(', ') ? 'local' : 'state'
}

export function reachText(location) {
  return { local: `Only in ${location}`, state: `All of ${location}`, national: 'Across India' }[reachOf(location)]
}
