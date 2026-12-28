import { createMockState, savedSandworm, sensorReadings } from './data/mockData'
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

const SIGNAL_FULL = 60 // a sensor signal this strong counts as the maximum
const riskWord = (level) => String(level || '').replace(' Risk', '')

// Turns a replayed sandworm event into frames, one for each moment in time.
function readSandworm(raw, source) {
  const trail = []
  const frames = raw.frames.map((f) => {
    const here = f.activity_detected ? cell(f.estimated_location) : null
    const readings = Object.fromEntries(
      (f.sensors || []).map((s) => [s.sensor_id, Math.min(1, number(s.signal_strength) / SIGNAL_FULL)]),
    )
    const frame = {
      time: number(f.time_s),
      probability: number(f.activity_probability),
      risk: riskWord(f.risk_level),
      readings,
      alerts: f.safety_alerts || [],
      zones: (f.extraction_zone_risks || []).map((z) => ({
        id: z.zone_id,
        name: z.zone_name,
        distance: number(z.min_distance),
        risk: riskWord(z.risk_level),
        approaching: z.approaching === true,
      })),
      worm: null,
    }
    if (here) {
      const next = cell(f.predicted_next_location)
      const before = trail.at(-1)
      const from = before || here
      const to = before ? here : next || here
      frame.worm = {
        ...here,
        next,
        trail: [...trail],
        risk: frame.risk,
        heading: Math.atan2(to.y - from.y, to.x - from.x),
        // The first moment has no earlier position to measure a speed from.
        speed: before ? number(f.movement?.speed) : null,
        direction: before ? f.movement?.direction_label : null,
        cells: cellList(f.affected_grid_cells),
      }
      trail.push(here)
    }
    return frame
  })
  return { source, eventId: raw.event_id, frames }
}

// Turns the backend responses into what the map and dashboard use.
// If the backend renames a field, this is the only place to change.
//   raw.grid, raw.sensors       = GET /api/grid and GET /api/sensors
//   raw.routes                  = A* routes, not in the backend yet, see README.md
//   everything else             = POST /api/environment/scenario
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
    })),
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

// Sends the recorded sensor readings of one event to the sandworm model, moment by moment.
// The backend's tracker remembers earlier moments, which gives the speed and direction.
async function trackSandworm(sensors, event, isWanted) {
  const positions = Object.fromEntries(sensors.map((s) => [s.sensor_id, s]))
  await request('/api/sandworm/tracker/reset', {})
  const frames = []
  for (const [i, moment] of event.moments.entries()) {
    if (!isWanted()) return null
    const time = i * event.step_s
    const result = await request('/api/predict/sandworm', {
      delta_t: event.step_s,
      use_tracker: true,
      sensor_readings: Object.entries(moment).map(([id, values]) => {
        const { row, col, x, y, zone_id } = positions[id]
        const reading = Object.fromEntries(sensorReadings.fields.map((field, n) => [field, values[n]]))
        return { sensor_id: id, row, col, x, y, zone_id, time_s: time, ...reading }
      }),
    })
    frames.push({ ...result, time_s: time })
  }
  return { event_id: event.event_id, frames }
}

// All events share one tracker in the backend, so they are sent one after another.
let wormQueue = Promise.resolve()
const finishedEvents = new Map() // an event always gives the same answers, so it is only sent once

// Loaded separately, so the map does not have to wait for it.
// `isWanted` tells whether the answer is still needed. If not, the result is null.
export function loadSandworm(seed, isWanted) {
  const job = wormQueue.then(async () => {
    if (!isWanted()) return null
    try {
      const { sensors } = await loadFixedParts()
      const event = sensorReadings.events[seed % sensorReadings.events.length]
      if (!finishedEvents.has(event.event_id)) {
        const result = await trackSandworm(sensors, event, isWanted)
        if (!result) return null
        finishedEvents.set(event.event_id, readSandworm(result, 'live'))
      }
      return finishedEvents.get(event.event_id)
    } catch (error) {
      console.warn('Showing a saved sandworm run, because the backend did not send one:', error)
      return readSandworm(savedSandworm, 'saved')
    }
  })
  wormQueue = job
  return job
}
