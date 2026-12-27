const LOCALE = 'en-IN'

export const litres = (value) => `${Math.round(value).toLocaleString(LOCALE)} L`
export const tonnes = (value) => `${value.toFixed(2)} t`
export const percent = (value) => `${Math.round(value * 100)}%`

// The water optimizer tries to give every settlement two days of supply.
export const TARGET_DAYS = 2

export const WATER_STATUS = {
  critical: 'Critical',
  warning: 'Below target',
  stable: 'Stable',
}

export const SPICE_STATUS = {
  nominal_dispatch: 'Extract',
  throttled_by_storm: 'Reduced by storm',
  capped_at_capacity: 'At full capacity',
  underutilized: 'Not in use',
}

// The same limits as the backend uses for its risk levels.
export function stormLevel(storm) {
  if (storm >= 0.66) return 'High'
  if (storm >= 0.33) return 'Medium'
  return 'Low'
}

// The spice optimizer sends numbers but no text, so the sentence is written here.
export function spiceAdvice(z) {
  if (z.status === 'throttled_by_storm') {
    return `Storm danger is high, so output is limited. Extract up to ${tonnes(z.quota)} today.`
  }
  if (z.quota === 0) return 'Do not extract here today. Other zones are a better use of the budget.'
  if (z.priority === 1) return `Best zone today. Send harvesters here first, for ${tonnes(z.quota)}.`
  return `Extract ${tonnes(z.quota)} today, after the zones ranked above it.`
}

// Our own wording, based on the predicted storm intensity.
export const VISIBILITY = { Low: 'Clear', Medium: 'Reduced', High: 'Poor' }
export const STORM_STATUS = { Low: 'Calm', Medium: 'Storm building', High: 'Active storm' }

const COMPASS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW']
// `heading` is an angle on the grid, where x goes east and y goes south.
export function compass(heading) {
  const degrees = (heading * 180) / Math.PI + 90
  return COMPASS[Math.round((((degrees % 360) + 360) % 360) / 45) % 8]
}

const ORDER = ['Low', 'Medium', 'High']
export const worst = (...levels) => ORDER[Math.max(...levels.map((level) => ORDER.indexOf(level)))] || 'Low'
