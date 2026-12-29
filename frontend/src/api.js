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

// Turns one sandworm answer into what the map and panel show. `trail` holds the earlier positions.
function readMoment(f, trail) {
  const here = f.activity_detected ? cell(f.estimated_location) : null
  const frame = {
    time: number(f.time_s),
    probability: number(f.activity_probability),
    risk: riskWord(f.risk_level),
    readings: Object.fromEntries(
      (f.sensors || []).map((s) => [s.sensor_id, Math.min(1, number(s.signal_strength) / SIGNAL_FULL)]),
    ),
    alerts: f.safety_alerts || [],
    zones: (f.extraction_zone_risks || []).map((z) => ({
      id: z.zone_id,
      name: z.zone_name,
      distance: number(z.min_distance),
      risk: riskWord(z.risk_level),
      approaching: z.approaching === true,
    })),
    worm: null,
    raw: f, // the route planner needs the backend's own answer
  }
  if (here) {
    const next = cell(f.predicted_next_location)
    const before = trail.at(-1)
    const from = before || here
    const to = before ? here : next || here
    frame.worm = {
      ...here,
      next,
      trail,
      risk: frame.risk,
      heading: Math.atan2(to.y - from.y, to.x - from.x),
      // The first moment has no earlier position to measure a speed from.
      speed: before ? number(f.movement?.speed) : null,
      direction: before ? f.movement?.direction_label : null,
      cells: cellList(f.affected_grid_cells),
    }
  }
  return frame
}

const trailAfter = ({ worm }, trail) => (worm ? [...trail, { x: worm.x, y: worm.y }] : trail)

// Turns a recorded sandworm run into frames, one for each moment in time.
function readSandworm(raw, source) {
  let trail = []
  const frames = raw.frames.map((f) => {
    const frame = readMoment(f, trail)
    trail = trailAfter(frame, trail)
    return frame
  })
  return { source, eventId: raw.event_id, frames }
}

// Turns the backend responses into what the map and dashboard use.
// If the backend renames a field, this is the only place to change.
//   raw.grid, raw.sensors       = GET /api/grid and GET /api/sensors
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
  if (!response.ok) {
    const error = new Error(`${path} answered with status ${response.status}`)
    error.status = response.status
    error.detail = await response.json().then((body) => body.detail, () => null)
    throw error
  }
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
export function loadSandworm(run, isWanted) {
  const job = wormQueue.then(async () => {
    if (!isWanted()) return null
    try {
      const { sensors } = await loadFixedParts()
      const event = sensorReadings.events[run]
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

// How the live sandworm moves. The buffer has to stay 0: with 1 or more, its starting point is
// inside a blocked area and it never moves.
export const STEP_SECONDS = 2
const LIVE_WORM = { delta_t: STEP_SECONDS, speed: 1.8, attraction_strength: 0.15, random_turn_std_deg: 12, buffer_cells: 0 }
const LIVE_TRAIL = 20 // positions to keep behind the live sandworm

// Moves the live sandworm one step and returns the new moment. `previous` is the moment before it.
// The answer also has the true position, but the map only shows what the model works out.
export async function stepSandworm(scenario, previous) {
  const result = await request('/api/sandworm/step', { scenario_label: scenario, ...LIVE_WORM })
  const trail = previous ? trailAfter(previous, previous.worm?.trail || []).slice(-LIVE_TRAIL) : []
  return readMoment({ ...result.prediction, time_s: result.time_s }, trail)
}

const numberOrNull = (value) => (value === null || value === undefined || !Number.isFinite(Number(value)) ? null : Number(value))

// Asks the A* planner for a route. `sandworm` is the latest sandworm answer, or null.
export async function loadRoute({ start, goal, mode, avoidWorm, avoidStorm }, scenario, seed, sandworm) {
  try {
    const result = await request('/api/optimize/path', {
      start,
      goal,
      mode,
      scenario_label: scenario,
      seed,
      avoid_high_sandworm: avoidWorm,
      avoid_high_sandstorm: avoidStorm,
      sandworm_status: avoidWorm ? sandworm : null,
    })
    const path = cellList(result.path)
    if (path.length < 2) return { route: null, error: result.warnings?.[0] || 'No route was found.' }
    const metrics = result.metrics || {}
    return {
      error: null,
      route: {
        path,
        shortest: cellList(result.baseline_path),
        avoided: cellList(result.restricted_cells),
        // The panel has its own sentence for `fallback_used`, so that warning would be shown twice.
        warnings: (result.warnings || []).filter((text) => !text.startsWith('No fully safe path')),
        metrics: {
          cost: numberOrNull(metrics.total_cost),
          length: numberOrNull(metrics.path_length_cells),
          shortest: numberOrNull(metrics.baseline_length_cells),
          detour: numberOrNull(metrics.detour_pct),
          storm: numberOrNull(metrics.max_storm_intensity_on_path),
          worm: numberOrNull(metrics.min_distance_to_sandworm),
          fallback: metrics.fallback_used === true,
        },
      },
    }
  } catch (error) {
    console.warn('Could not load a route:', error)
    if (error.status === 404) return { route: null, error: 'This backend does not offer routes yet.' }
    return { route: null, error: typeof error.detail === 'string' ? error.detail : 'The route could not be loaded.' }
  }
}
