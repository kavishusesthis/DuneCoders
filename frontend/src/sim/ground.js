// What the sand is like at a grid position.
const ROCK_LEVEL = 0.85
const BEDROCK_RADIUS = 2.4 // settlements and the base stand on rock

export function levelAt(data, x, y) {
  const last = data.size - 1
  const cx = Math.max(0, Math.min(last, Math.round(x)))
  const cy = Math.max(0, Math.min(last, Math.round(y)))
  return data.elevation[cy * data.size + cx]
}

const rockMaps = new WeakMap()

// Worked out once per map, because the simulation asks thousands of times a second.
function rockMap(data) {
  let map = rockMaps.get(data)
  if (!map) {
    const solid = [...data.settlements, ...data.facilities]
    map = data.elevation.map((level, i) => {
      const x = i % data.size
      const y = Math.floor(i / data.size)
      return level > ROCK_LEVEL || solid.some((p) => Math.hypot(p.x - x, p.y - y) < BEDROCK_RADIUS) ? 1 : 0
    })
    rockMaps.set(data, map)
  }
  return map
}

export function isRock(data, x, y) {
  const last = data.size - 1
  const cx = Math.max(0, Math.min(last, Math.round(x)))
  const cy = Math.max(0, Math.min(last, Math.round(y)))
  return rockMap(data)[cy * data.size + cx] === 1
}

// Low basins are "drum sand" and carry vibration further. Rock barely shakes.
export function groundGain(data, x, y) {
  if (isRock(data, x, y)) return 0.3
  return levelAt(data, x, y) < 0.35 ? 1.8 : 1
}

export const inside = (data, x, y) => x >= 0.5 && y >= 0.5 && x <= data.size - 1.5 && y <= data.size - 1.5
