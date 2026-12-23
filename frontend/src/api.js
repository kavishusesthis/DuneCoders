import { createMockState } from './data/mockData'

// Set VITE_API_URL in a file called .env to use the real backend.
const API_URL = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '')

const number = (value, fallback = 0) => {
  const n = Number(value)
  return Number.isFinite(n) ? n : fallback
}

// If the backend uses different field names, this is the only place to change.
function normalise(raw) {
  if (!Array.isArray(raw?.cells) || raw.cells.length === 0) {
    throw new Error('The backend response has no "cells" list')
  }
  const size = number(raw.grid_size, 50)
  const elevation = new Float32Array(size * size)
  for (const cell of raw.cells) {
    if (cell.x >= 0 && cell.x < size && cell.y >= 0 && cell.y < size) {
      elevation[cell.y * size + cell.x] = number(cell.elevation)
    }
  }

  return {
    size,
    elevation,
    settlements: (raw.settlements || []).map((s) => ({
      ...s,
      name: s.name || s.id,
      water_demand: number(s.water_demand),
      water_allocated: number(s.water_allocated),
    })),
    facilities: (raw.facilities || []).map((f) => ({
      ...f,
      name: f.name || f.id,
      reserve: number(f.reserve),
      capacity: number(f.capacity, number(f.reserve)),
    })),
    zones: (raw.spice_zones || [])
      .map((z, i) => ({
        ...z,
        name: z.name || `Zone ${z.id}`,
        predicted_yield: number(z.predicted_yield),
        risk: number(z.risk),
        priority: number(z.priority, i + 1),
      }))
      .sort((a, b) => a.priority - b.priority),
    routes: raw.routes || [],
  }
}

export async function loadState() {
  if (!API_URL) {
    return { data: normalise(createMockState()), source: 'demo' }
  }
  try {
    const response = await fetch(`${API_URL}/api/state`, { signal: AbortSignal.timeout(8000) })
    if (!response.ok) throw new Error(`The backend answered with status ${response.status}`)
    return { data: normalise(await response.json()), source: 'live' }
  } catch (error) {
    console.error('Could not load live data:', error)
    return { data: normalise(createMockState()), source: 'fallback' }
  }
}
