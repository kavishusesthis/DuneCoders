// Demo data, used until the backend is running.
// It has the same shape that the backend should return from GET /api/state.

const SIZE = 50

// Small seeded random generator, so the map looks the same on every reload.
function seededRandom(seed) {
  let s = seed
  return () => {
    s = (s * 16807) % 2147483647
    return s / 2147483647
  }
}

// Elevation from 0 (low sand) to 1 (high rock).
function elevationAt(x, y) {
  const warp = Math.sin(y * 0.16) * 2.5
  const dunes = Math.pow(0.5 + 0.5 * Math.sin((x + warp) * 0.55 + y * 0.18), 1.6)
  const swell = 0.5 + 0.5 * Math.sin(x * 0.09 + 1) * Math.cos(y * 0.11)
  // A rocky ridge across the north-west corner
  const ridgeDistance = Math.abs(x + y * 0.8 - 17)
  const ridge = Math.exp(-(ridgeDistance ** 2) / 22) * (0.65 + 0.35 * Math.sin(x * 1.3 + y * 0.7))
  return Math.min(1, 0.05 + dunes * 0.24 + swell * 0.16 + ridge * 0.6)
}

function terrainFor(elevation) {
  if (elevation > 0.6) return 'rock'
  if (elevation > 0.25) return 'dune'
  return 'flat'
}

function buildCells() {
  const cells = []
  for (let y = 0; y < SIZE; y++) {
    for (let x = 0; x < SIZE; x++) {
      const elevation = Number(elevationAt(x, y).toFixed(3))
      cells.push({ x, y, elevation, terrain: terrainFor(elevation) })
    }
  }
  return cells
}

const settlementSeeds = [
  { id: 'S1', name: 'North Ridge', x: 23, y: 8, population: 5200 },
  { id: 'S2', name: 'Red Basin', x: 12, y: 27, population: 3100 },
  { id: 'S3', name: 'Dune Gate', x: 27, y: 24, population: 7400 },
  { id: 'S4', name: 'Salt Flats', x: 40, y: 17, population: 2600 },
  { id: 'S5', name: 'South Well', x: 22, y: 41, population: 4300 },
]

const facilities = [
  { id: 'W1', name: 'Ridge Reservoir', x: 21, y: 15, reserve: 1150, capacity: 1800 },
  { id: 'W2', name: 'Southern Condenser', x: 17, y: 35, reserve: 780, capacity: 1200 },
]

const zoneSeeds = [
  { id: 'Z1', x: 36, y: 7 },
  { id: 'Z2', x: 44, y: 28 },
  { id: 'Z3', x: 34, y: 35 },
  { id: 'Z4', x: 6, y: 42 },
  { id: 'Z5', x: 43, y: 43 },
  { id: 'Z6', x: 33, y: 16 },
]

export function createMockState() {
  const random = seededRandom(42)

  const withDemand = settlementSeeds.map((s) => ({
    ...s,
    water_demand: Math.round(s.population * (0.09 + random() * 0.03)),
  }))
  const reserve = facilities.reduce((sum, f) => sum + f.reserve, 0)
  const demand = withDemand.reduce((sum, s) => sum + s.water_demand, 0)

  // Share the reserve in proportion to demand, with a little variation.
  const settlements = withDemand.map((s) => ({
    ...s,
    water_allocated: Math.round(
      Math.min(s.water_demand, s.water_demand * (reserve / demand) * (0.82 + random() * 0.18)),
    ),
    facility_id: s.y > 25 ? 'W2' : 'W1',
  }))

  const spice_zones = zoneSeeds
    .map((z) => ({
      ...z,
      predicted_yield: Math.round(60 + random() * 140),
      risk: Number((0.15 + random() * 0.7).toFixed(2)),
    }))
    .sort((a, b) => b.predicted_yield * (1 - b.risk) - a.predicted_yield * (1 - a.risk))
    .map((z, i) => ({ ...z, priority: i + 1 }))

  return {
    grid_size: SIZE,
    cells: buildCells(),
    settlements,
    facilities,
    spice_zones,
    // Filled in by the backend in the final phase (A* pathfinding):
    // [{ id: 'R1', from: 'S1', to: 'Z1', path: [[23, 8], [24, 8], ...] }]
    routes: [],
  }
}
