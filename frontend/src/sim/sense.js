// The ground sensors, and what can be worked out from them.
// Nothing here knows where the worm really is: it only sees 24 noisy numbers.
import { inside } from './ground'

const VIBRATION_REACH = 6 // cells
export const RUMBLE_REACH = 5
const NOISE = 0.05
const DROPOUT = 0.03
const STEP = 2 // search grid spacing, in cells

export function createSensors(data, rng) {
  const gap = data.size / 5
  const sensors = []
  for (let row = 0; row < 5; row++) {
    for (let col = 0; col < 5; col++) {
      if (row === 2 && col === 2) continue // the base stands here
      sensors.push({
        id: `G${sensors.length + 1}`,
        x: (col + 0.5) * gap + rng.range(-1.5, 1.5),
        y: (row + 0.5) * gap + rng.range(-1.5, 1.5),
        value: 0,
        excess: 0,
        ok: true,
        fake: null,
      })
    }
  }
  const spots = []
  for (let y = 1; y < data.size - 1; y += STEP) {
    for (let x = 1; x < data.size - 1; x += STEP) {
      if (!inside(data, x, y)) continue
      spots.push({ x, y, k: sensors.map((s) => Math.exp(-Math.hypot(s.x - x, s.y - y) / RUMBLE_REACH)) })
    }
  }
  return { sensors, spots }
}

const expected = (s, sources) =>
  sources.reduce((sum, src) => sum + src.loud * Math.exp(-Math.hypot(src.x - s.x, src.y - s.y) / VIBRATION_REACH), 0)

// Physics: what every sensor measures. `rumble` is the worm's own noise.
export function readSensors(sensors, sources, rumble, rng) {
  for (const s of sensors) {
    s.ok = rng.next() > DROPOUT
    if (!s.ok) continue
    const worm = rumble.loud * Math.exp(-Math.hypot(rumble.x - s.x, rumble.y - s.y) / RUMBLE_REACH)
    s.value = Math.max(0, expected(s, sources) + worm + rng.gauss() * NOISE)
    if (s.fake !== null) s.value = s.fake + rng.gauss() * NOISE
  }
}

// Finds the single place that best explains what is left after our own noise is removed.
function locate(sensors, spots, skip = -1) {
  let best = { score: 0, x: 0, y: 0, power: 0 }
  for (const spot of spots) {
    let rk = 0
    let kk = 0
    for (let i = 0; i < sensors.length; i++) {
      if (i === skip || !sensors[i].ok) continue
      rk += sensors[i].excess * spot.k[i]
      kk += spot.k[i] * spot.k[i]
    }
    if (rk <= 0 || kk === 0) continue
    const score = rk / Math.sqrt(kk)
    if (score > best.score) best = { score, x: spot.x, y: spot.y, power: rk / kk }
  }
  return best
}

export const createHearing = (data) => ({
  x: data.size / 2, y: data.size / 2, power: 0, heard: false, lastHeard: -Infinity, speed: 0, history: [], jump: 0, liar: null,
})

// Updates the best guess of where the worm is. `known` is the noise we know we are making.
export function listen(hearing, { sensors, spots }, known, t) {
  for (const s of sensors) s.excess = s.ok ? s.value - expected(s, known) : 0

  // Sensor honesty: can the other sensors explain the loudest one?
  let loudest = 0
  sensors.forEach((s, i) => s.excess > sensors[loudest].excess && (loudest = i))
  const s = sensors[loudest]
  hearing.liar = null
  if (s.excess > 1.2) {
    const others = locate(sensors, spots, loudest)
    const predicted = others.power * Math.exp(-Math.hypot(others.x - s.x, others.y - s.y) / RUMBLE_REACH)
    if (others.score < 0.3 || predicted < 0.12 * s.excess) hearing.liar = s.id
  }

  const found = locate(sensors, spots, hearing.liar ? loudest : -1)
  hearing.heard = found.score > 0.22
  if (!hearing.heard) {
    hearing.power *= 0.9
    return hearing
  }
  const gap = Math.hypot(found.x - hearing.x, found.y - hearing.y)
  const stale = t - hearing.lastHeard > 120
  hearing.jump = gap > 8 ? hearing.jump + 1 : 0
  const blend = stale || hearing.jump > 2 ? 1 : gap > 8 ? 0 : 0.35
  hearing.x += (found.x - hearing.x) * blend
  hearing.y += (found.y - hearing.y) * blend
  hearing.power += (found.power - hearing.power) * 0.35
  hearing.lastHeard = t
  hearing.history.push({ t, x: hearing.x, y: hearing.y })
  while (hearing.history.length > 14) hearing.history.shift()
  return hearing
}
