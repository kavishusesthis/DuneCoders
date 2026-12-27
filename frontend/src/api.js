import { createMockState } from './data/mockData'
import { smoothElevation } from './scene/terrainMath'

// Where the backend runs. To use another address, set VITE_API_URL in a file called .env.
const API_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '')

// Team settings: total water to share out (litres) and spice to harvest per day (tonnes).
const WATER_RESERVE = 250000
const SPICE_BUDGET = 15
const EXTRACTION_ZONES = ['E1', 'E2', 'E3', 'E4', 'E5']

const number = (value, fallback = 0) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}

// Turns the backend responses into what the map and dashboard use.
// If the backend renames a field, this is the only place to change.
//   raw.grid   = the terrain grid, with settlements and zones
//   raw.water  = the water optimizer's result
//   raw.spice  = the spice optimizer's result
//   raw.routes = A* routes (optional)
function normalise(raw) {
  const cells = raw?.grid?.grid
  if (!Array.isArray(cells) || !raw.water?.allocations || !raw.spice?.allocations) {
    throw new Error('The backend response needs "grid", "water" and "spice"')
  }

  const size = number(raw.grid.metadata?.width, 50)
  const elevation = new Float32Array(size * size)
  for (const cell of cells) elevation[cell.y * size + cell.x] = number(cell.elevation)

  // The models only know IDs, so positions come from the grid file.
  const place = (id) => {
    const area = raw.grid.zones[id]
    if (!area) throw new Error(`"${id}" is not in the grid file`)
    return { id, name: area.name, x: area.anchor[0], y: area.anchor[1] }
  }

  const settlements = raw.water.allocations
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

  const zones = raw.spice.allocations
    .map((z) => ({
      ...place(z.zone_id),
      predictedYield: number(z.predicted_spice_yield),
      quota: number(z.allocated_quota_tonnes),
      storm: number(z.sandstorm_intensity),
      efficiency: number(z.equipment_efficiency),
      score: number(z.risk_adjusted_score),
      status: z.status,
    }))
    .sort((a, b) => b.score - a.score)
    .map((z, i) => ({ ...z, priority: i + 1 }))

  // All water is sent out from the base.
  const summary = raw.water.summary || {}
  const facilities = Object.entries(raw.grid.facilities || {}).map(([id, f]) => ({
    id,
    name: f.name,
    x: f.anchor[0],
    y: f.anchor[1],
    reserve: number(summary.total_available_reserves),
    sent: number(summary.total_allocated_liters),
    remaining: number(summary.remaining_reserves),
  }))

  return {
    size,
    elevation: smoothElevation(elevation, size),
    settlements,
    zones,
    facilities,
    waterSummary: raw.water.recommendations?.[0],
    routes: raw.routes || [],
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

// The model predicts the yield of each zone, then the optimizer shares out the budget.
async function loadSpice(seed) {
  const predictions = await Promise.all(
    EXTRACTION_ZONES.map((zone_id, i) => request('/api/simulate/spice', { zone_id, seed: seed + i })),
  )
  return request('/api/optimize/spice', {
    total_harvest_budget_tonnes: SPICE_BUDGET,
    zone_states: predictions.map((p) => ({
      zone_id: p.selected_zone_id,
      predicted_spice_yield: p.predicted_spice_yield_tonnes_per_day,
      sandstorm_intensity: p.selected_scenario.sandstorm_intensity,
      equipment_efficiency: p.selected_scenario.equipment_efficiency,
      operating_hours: p.selected_scenario.operating_hours,
    })),
  })
}

// The seed picks the weather and supply conditions. The same seed gives the same result.
export async function loadState(seed) {
  try {
    const [grid, water, spice] = await Promise.all([
      request('/api/grid'),
      // One call predicts demand and shares out water for all five settlements.
      request('/api/simulate/water', {
        settlement_id: 'S1',
        seed,
        total_available_reserves: WATER_RESERVE,
      }),
      loadSpice(seed),
    ])
    return { data: normalise({ grid, water: water.optimization, spice }), source: 'live' }
  } catch (error) {
    console.warn('Showing the saved sample run, because live data could not be loaded:', error)
    return { data: normalise(createMockState()), source: 'fallback' }
  }
}
