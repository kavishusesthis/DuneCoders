// The worm's true rules. Only world.js may import this file (a test checks it).
// Everything that predicts the worm has to work from sensor readings instead.
import { groundGain, inside, isRock } from './ground'

const REACH = 9 // cells
const GAIN = 0.0045
const DECAY = 0.0015
const CURIOUS = 1
const HUNTING = 1.6
const SPEED = { resting: 0.02, deep: 0.03, curious: 0.06, hunting: 0.17, breach: 0 } // cells per second
const RUMBLE = { resting: 0.15, deep: 0.5, curious: 1.3, hunting: 2.6, breach: 3.5 }

export function createWorm(data, rng) {
  let x, y
  do {
    x = rng.range(2, data.size - 3)
    y = rng.range(2, data.size - 3)
  } while (isRock(data, x, y))
  return { x, y, heading: rng.range(0, Math.PI * 2), anger: rng.range(0, 0.5), state: 'deep', rest: 0, target: null }
}

export const wormRumble = (worm) => RUMBLE[worm.state]

export const pullOn = (data, worm, s) =>
  s.loud * s.reg * s.reg * groundGain(data, s.x, s.y) * Math.exp(-Math.hypot(s.x - worm.x, s.y - worm.y) / REACH)

function move(data, worm, heading, distance) {
  // Turn away from rock: try the wanted direction first, then wider and wider angles.
  for (const turn of [0, 0.4, -0.4, 0.8, -0.8, 1.3, -1.3, 1.9, -1.9, 2.6, -2.6, Math.PI]) {
    const h = heading + turn
    const x = worm.x + Math.cos(h) * distance
    const y = worm.y + Math.sin(h) * distance
    if (inside(data, x, y) && !isRock(data, x, y)) {
      worm.x = x
      worm.y = y
      worm.heading = h
      return
    }
  }
}

// Moves the worm by one step. Returns the source it swallowed, if any.
export function stepWorm(data, worm, sources, rng, dt) {
  if (worm.state === 'breach') {
    worm.rest -= dt
    if (worm.rest <= 0) Object.assign(worm, { state: 'resting', rest: 420, anger: 0, target: null })
    return null
  }

  let best = null
  let strongest = 0
  for (const s of sources) {
    const pull = pullOn(data, worm, s)
    if (pull > strongest) {
      strongest = pull
      best = s
    }
  }

  if (worm.state === 'resting') {
    worm.rest -= dt
    if (worm.rest > 0) strongest = 0
    else worm.state = 'deep'
  }

  const calming = strongest < 0.03 ? DECAY * 4 : DECAY
  worm.anger = Math.max(0, worm.anger + (GAIN * strongest - calming * worm.anger) * dt)
  if (worm.state !== 'resting') {
    worm.state = worm.anger > HUNTING ? 'hunting' : worm.anger > CURIOUS ? 'curious' : 'deep'
  }
  worm.target = worm.state === 'curious' || worm.state === 'hunting' ? best : null

  let heading = worm.heading
  if (worm.target) {
    const dx = best.x - worm.x
    const dy = best.y - worm.y
    const distance = Math.hypot(dx, dy)
    if (worm.state === 'hunting' && distance < 0.6) {
      Object.assign(worm, { x: best.x, y: best.y, state: 'breach', rest: 40 })
      return best
    }
    heading = Math.atan2(dy, dx)
    // A curious worm circles instead of attacking.
    if (worm.state === 'curious' && distance < 4) heading += Math.PI / 2
  } else {
    heading += rng.gauss() * 0.05 * Math.sqrt(dt)
  }
  move(data, worm, heading, SPEED[worm.state] * dt)
  return null
}
