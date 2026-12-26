// How far a scheme reaches.
export const REACH = {
  local: { label: 'City or district' },
  state: { label: 'Whole state' },
  national: { label: 'Across India' }
}

// Locations look like "Bihar" or "National". "City, State" also works.
export function reachOf(location) {
  if (!location || location === 'National' || location === 'Pan-India') return 'national'
  return location.includes(', ') ? 'local' : 'state'
}

export function reachText(location) {
  return { local: location, state: `All of ${location}`, national: 'Across India' }[reachOf(location)]
}
