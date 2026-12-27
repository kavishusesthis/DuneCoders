import { createMockState } from './data/mockData'
import { buildStormField } from './scene/stormField'
import { smoothElevation } from './scene/terrainMath'

// Where the backend runs. To use another address, set VITE_API_URL in a file called .env.
const API_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

// Team settings: total water to share out (litres) and spice to harvest per day (tonnes).
const WATER_RESERVE = 250000
const SPICE_BUDGET = 15
const STORM_LIMIT = 0.7

const number = (value, fallback = 0) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}
const average = (list, pick) => (list.length ? list.reduce((sum, item) => sum + pick(item), 0) / list.length : 0)

// Grid cells can be sent as [x, y], as { x, y }, or as { row, col }.
function cell(value) {
  if (!value) return null
  if (Array.isArray(value)) return { x: number(value[0]), y: number(value[1]) }
  return { x: number(value.x ?? value.col), y: number(value.y ?? value.row) }
}
const cellList = (values) => (values || []).map(cell).filter(Boolean)

// The terrain never changes, so it is only worked out once per grid.
const elevations = new WeakMap()
function elevationOf(grid, size) {
  if (!elevations.has(grid)) {
    const raw = new Float32Array(size * size)
    for (const c of grid.grid) raw[c.y * size + c.x] = number(c.elevation)
    elevations.set(grid, smoothElevation(raw, size))
  }
  return elevations.get(grid)
}

function readWeather(env) {
  if (!env) return null
  return {
    temperature: number(env.temperature_c),
    windKmh: number(env.wind_speed_kmh),
    windDirection: number(env.wind_direction_deg),
    windFrom: env.wind_direction_cardinal,
    moisture: number(env.moisture_pct),
    storm: number(env.sandstorm_intensity),
  }
}

function readSandworm(raw) {
  // No position means nothing to draw, for example when no activity was detected.
  if (!raw?.position) return null
  const here = cell(raw.position)
  const next = cell(raw.predicted_next)
  const trail = cellList(raw.trail)
  const before = trail.at(-1)
  const [from, to] = next ? [here, next] : before ? [before, here] : [here, here]
  return {
    ...here,
    next,
    trail,
    heading: Math.atan2(to.y - from.y, to.x - from.x),
    probability: number(raw.probability),
    risk: raw.risk_level || 'Medium',
    speed: raw.speed_cells_per_min === undefined ? null : number(raw.speed_cells_per_min),
    dangerRadius: number(raw.danger_radius, 5),
    alerts: (raw.alerts || []).map((a) => (typeof a === 'string' ? a : a.message)),
  }
}

// Turns the backend responses into what the map and dashboard use.
// If the backend renames a field, this is the only place to change.
//   raw.grid, raw.sensors       = GET /api/grid and GET /api/sensors
//   everything else             = POST /api/environment/scenario
//   raw.sandworm and raw.routes = not in the backend yet, see README.md
export function normalise(raw) {
  const water = raw?.optimization?.water ?? raw?.water
  const spice = raw?.optimization?.spice ?? raw?.spice
  if (!Array.isArray(raw?.grid?.grid) || !water?.allocations || !spice?.allocations) {
    throw new Error('The backend response needs the grid and both optimizer results')
  }

  const size = number(raw.grid.metadata?.width, 50)
  const byZone = raw.environment?.by_zone || {}

  // The models only know IDs, so names and positions come from the grid file.
  const place = (id) => {
    const area = raw.grid.zones[id]
    if (!area) throw new Error(`"${id}" is not in the grid file`)
    return { id, name: area.name, x: area.anchor[0], y: area.anchor[1], weather: readWeather(byZone[id]) }
  }

  const settlements = water.allocations
    .map((s) => ({
      ...place(s.settlement_id),
      demand: number(s.predicted_demand),
      stock: number(s.water_stock),
      allocated: number(s.allocated_liters),
      days: number(s.post_allocation_days_remaining),
      status: s.status,
      priority: number(s.priority_rank),
      recommendation: s.recommendation_text,
    }))
    .sort((a, b) => a.priority - b.priority)

  const zones = spice.allocations
    .map((z) => ({
      ...place(z.zone_id),
      predictedYield: number(z.predicted_spice_yield),
      quota: number(z.allocated_quota_tonnes),
      storm: number(z.sandstorm_intensity),
      efficiency: number(z.equipment_efficiency),
      hours: z.operating_hours === undefined ? null : number(z.operating_hours),
      score: number(z.risk_adjusted_score),
      status: z.status,
    }))
    .sort((a, b) => b.score - a.score)
    .map((z, i) => ({ ...z, priority: i + 1 }))

  // All water is sent out from the base.
  const summary = water.summary || {}
  const facilities = Object.entries(raw.grid.facilities || {}).map(([id, f]) => ({
    id,
    name: f.name,
    x: f.anchor[0],
    y: f.anchor[1],
    reserve: number(summary.total_available_reserves),
    sent: number(summary.total_allocated_liters),
    remaining: number(summary.remaining_reserves),
  }))

  const measured = [...settlements, ...zones].filter((p) => p.weather)
  const overall = raw.global_environment || {}
  const readings = raw.sandworm?.sensor_readings || {}

  return {
    size,
    scenario: raw.scenario_label || 'nominal',
    elevation: elevationOf(raw.grid, size),
    settlements,
    zones,
    facilities,
    waterSummary: water.recommendations?.[0],
    waterAlert: summary.is_error === true,
    weather: {
      temperature: average(measured, (p) => p.weather.temperature),
      windKmh: average(measured, (p) => p.weather.windKmh),
      moisture: average(measured, (p) => p.weather.moisture),
      windDirection: number(overall.prevailing_wind_direction_deg),
      windFrom: overall.prevailing_wind_direction_cardinal || '',
      storm: number(overall.mean_extraction_sandstorm_intensity, average(zones, (z) => z.storm)),
    },
    stormField: buildStormField(size, measured.map((p) => ({ x: p.x, y: p.y, storm: p.weather.storm }))),
    sensors: (raw.sensors || []).map((s) => ({
      id: s.sensor_id,
      name: `Sensor ${s.sensor_id}`,
      near: s.zone_name,
      type: s.sensor_type,
      ...cell(s),
      reading: readings[s.sensor_id] === undefined ? null : number(readings[s.sensor_id]),
    })),
    sandworm: readSandworm(raw.sandworm),
    routes: (raw.routes || [])
      .map((r) => ({ id: r.id, path: cellList(r.path), blocked: cellList(r.blocked_cells) }))
      .filter((r) => r.path.length > 1),
  }
}

// Sends one request. With a body it is a POST, without one it is a GET.
async function request(path, body) {
  const options = { signal: AbortSignal.timeout(15000) }
  if (body) {
    options.method = 'POST'
    options.headers = { 'Content-Type': 'application/json' }
    options.body = JSON.stringify(body)
  }
  const response = await fetch(`${API_URL}${path}`, options)
  if (!response.ok) throw new Error(`${path} answered with status ${response.status}`)
  return response.json()
}

// The grid and sensors stay the same, so they are only downloaded once.
let fixedParts = null
async function loadFixedParts() {
  if (!fixedParts) {
    const [grid, sensors] = await Promise.all([request('/api/grid'), request('/api/sensors')])
    fixedParts = { grid, sensors }
  }
  return fixedParts
}

// The seed picks the conditions. The same scenario and seed always give the same result.
export async function loadState(scenario, seed) {
  try {
    const [fixed, result] = await Promise.all([
      loadFixedParts(),
      request('/api/environment/scenario', {
        scenario_label: scenario,
        seed,
        total_available_reserves: WATER_RESERVE,
        total_harvest_budget_tonnes: SPICE_BUDGET,
        storm_throttle_threshold: STORM_LIMIT,
      }),
    ])
    return { raw: { ...fixed, ...result }, source: 'live' }
  } catch (error) {
    console.warn('Showing a saved model run, because live data could not be loaded:', error)
    return { raw: createMockState(scenario), source: 'fallback' }
  }
}
