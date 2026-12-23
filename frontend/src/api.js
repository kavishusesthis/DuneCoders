import { createMockState } from './data/mockData'
import { smoothElevation } from './scene/terrainMath'

// Set VITE_API_URL in a file called .env to use the real backend.
const API_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

const number = (value, fallback = 0) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}

// Turns the backend response into what the map and dashboard use.
// If the backend renames a field, this is the only place to change.
//   raw.grid   = hero_grid.json
//   raw.water  = result of optimize_water_distribution()
//   raw.spice  = result of optimize_spice_extraction()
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

export async function loadState() {
  if (!API_URL) {
    return { data: normalise(createMockState()), source: 'demo' }
  }
  try {
    const response = await fetch(`${API_URL}/api/state`, { signal: AbortSignal.timeout(15000) })
    if (!response.ok) throw new Error(`The backend answered with status ${response.status}`)
    return { data: normalise(await response.json()), source: 'live' }
  } catch (error) {
    console.error('Could not load live data:', error)
    return { data: normalise(createMockState()), source: 'fallback' }
  }
}
