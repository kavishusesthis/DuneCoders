// The living desert. The server owns water and spice results; everything that moves is simulated here
// until the backend provides it. Same data + same seed + same actions = same run.
import { COSTS, CREW, GAITS, SORTIE_S } from '../config'
import { createWorm, stepWorm, wormRumble } from './hiddenWorm'
import { groundGain, inside, isRock, levelAt } from './ground'
import { createHearing, createSensors, listen, readSensors } from './sense'
import { crawlerRisk, trackExposure } from './risk'
import { createRng } from './rng'
import { createWater, drink, spendWater } from './water'
import { createLedger, addRecord } from './ledger'

const SENSE_EVERY = 5
export const DRILL = { loud: 3, reg: 0.8 }

// Crawlers need sand, so stand each one on the lowest soft ground near its zone.
function sandNear(data, zone) {
  let best = null
  for (let radius = 3; !best && radius < 12; radius += 2) {
    for (let y = zone.y - radius; y <= zone.y + radius; y++) {
      for (let x = zone.x - radius; x <= zone.x + radius; x++) {
        const d = Math.hypot(x - zone.x, y - zone.y)
        if (d < 2 || d > radius || !inside(data, x, y) || isRock(data, x, y)) continue
        const level = levelAt(data, x, y) + d * 0.02
        if (!best || level < best.level) best = { x, y, level }
      }
    }
  }
  return best || zone
}

export function createWorld(data, { seed = 1 } = {}) {
  const rng = createRng(seed)
  const maxQuota = Math.max(0.01, ...data.zones.map((z) => z.quota))
  const { sensors, spots } = createSensors(data, rng)
  const world = {
    data, seed, rng, t: 0, ids: 0, over: false,
    sensors, spots,
    hearing: createHearing(data),
    attention: 0, strongest: 0,
    worm: createWorm(data, rng),
    crawlers: data.zones
      .filter((z) => z.quota > 0)
      .map((z) => {
        const spot = sandNear(data, z)
        return {
          id: z.id, name: z.name, x: spot.x, y: spot.y, state: 'drilling', quota: z.quota, hopper: 0, delivered: 0,
          rate: z.quota / SORTIE_S, loud: 2.2 + 0.9 * (z.quota / maxQuota), reg: DRILL.reg, eta: 0, etaTotal: 0,
          risk: { p: 0, reasons: [], distanceM: 0 }, log: [], landed: 0,
        }
      }),
    scout: { x: 0, y: 0, gait: 'sandwalk', path: null, step: 0, state: 'resting', heading: 0, from: null, to: null },
    thumpers: [],
    hand: null, // what the judge taps
    store: 0, // tonnes brought home and not yet traded
    water: createWater(data),
    ledger: createLedger(),
    events: [],
    sources: [],
  }
  seedHistory(world, data)
  const start = data.settlements[data.settlements.length - 1] || data.facilities[0]
  if (start) Object.assign(world.scout, { x: start.x, y: start.y, from: start.id })
  world.sources = sourcesOf(world)
  return world
}

// A few honest days of records, so the auditor has something to compare with.
function seedHistory(world, data) {
  const quiet = createRng(world.seed + 7)
  for (let day = 3; day >= 1; day--) {
    for (const z of data.zones) {
      const tonnes = z.quota * quiet.range(0.8, 1)
      if (tonnes > 0) addRecord(world.ledger, { kind: 'harvest', when: `${day} day${day > 1 ? 's' : ''} ago`, place: z.id, name: z.name, tonnes: Number(tonnes.toFixed(2)) }, heardTonnes(tonnes, quiet))
    }
  }
}

// The sensors measure drilling energy, which gives tonnes with about 8% error.
const heardTonnes = (tonnes, rng) => Math.max(0, tonnes * (1 + 0.08 * rng.gauss()))

export function log(world, type, text, extra = {}) {
  world.events.push({ id: ++world.ids, t: world.t, type, text, ...extra })
  if (world.events.length > 60) world.events.shift()
}

export function sourcesOf(world) {
  const list = []
  for (const c of world.crawlers) {
    if (c.state === 'drilling') list.push({ id: c.id, kind: 'crawler', x: c.x, y: c.y, loud: c.loud, reg: c.reg })
    if (c.state === 'lifting') list.push({ id: c.id, kind: 'crawler', x: c.x, y: c.y, loud: 0.7, reg: 0.4 })
  }
  const { scout } = world
  if (scout.state === 'walking') {
    const gait = GAITS[scout.gait]
    list.push({ id: 'scout', kind: 'scout', x: scout.x, y: scout.y, loud: gait.loud, reg: gait.reg })
  }
  for (const th of world.thumpers) list.push({ id: th.id, kind: 'thumper', x: th.x, y: th.y, loud: 3.4, reg: 1, hidden: th.hidden })
  if (world.hand) list.push({ id: 'hand', kind: 'hand', ...world.hand })
  return list
}

export function step(world, dt = 1) {
  if (world.over) return
  world.t += dt
  const { water, rng } = world
  drink(water, dt)

  for (const c of world.crawlers) stepCrawler(world, c, dt)
  stepScout(world, dt)
  world.thumpers = world.thumpers.filter((th) => world.t < th.until)
  if (world.hand && world.t > world.hand.until) world.hand = null
  if (water.siphon) {
    const taken = Math.min(water.reserve, water.siphon * dt)
    water.reserve -= taken
    water.stolen += taken
  }

  const sources = sourcesOf(world)
  world.sources = sources
  const eaten = stepWorm(world.data, world.worm, sources, rng, dt)
  if (eaten) breach(world, eaten)

  if (world.t % SENSE_EVERY < dt) {
    readSensors(world.sensors, sources, { x: world.worm.x, y: world.worm.y, loud: wormRumble(world.worm) }, rng)
    const known = sources.filter((s) => !s.hidden)
    listen(world.hearing, world, known, world.t)
    trackExposure(world, known, SENSE_EVERY)
    for (const c of world.crawlers) {
      if (c.state !== 'drilling' && c.state !== 'lifting') continue
      c.risk = crawlerRisk(world, c)
      c.log.push({ t: world.t, p: c.risk.p })
    }
  }

  if (world.t >= SORTIE_S) {
    for (const c of world.crawlers) if (c.state === 'drilling' || c.state === 'full') callCarryall(world, c.id)
    if (world.crawlers.every((c) => c.state === 'home' || c.state === 'lost')) {
      world.over = true
      log(world, 'over', 'The working day is over')
    }
  }
}

function stepCrawler(world, c, dt) {
  if (c.state === 'drilling') {
    c.hopper += c.rate * dt
    spendWater(world, 'cooling', (COSTS.crawlerPerHour * dt) / 3600, 'Crawler cooling')
    if (c.hopper + c.delivered >= c.quota) c.state = 'full'
    return
  }
  if (c.state !== 'lifting' && c.state !== 'returning') return
  c.eta -= dt
  if (c.eta > 0) return
  if (c.state === 'returning') {
    c.state = 'drilling'
    c.log = []
    c.landed = world.t
    log(world, 'landed', `${c.name} crawler is drilling again`)
    return
  }
  c.state = 'home'
  c.risk = { p: 0, reasons: [], distanceM: 0 }
  c.homeAt = world.t
  if (c.hopper > 0) {
    const tonnes = Number(c.hopper.toFixed(2))
    addRecord(world.ledger, { kind: 'harvest', when: 'today', place: c.id, name: c.name, tonnes }, heardTonnes(c.hopper, world.rng))
    world.store += c.hopper
    c.delivered += c.hopper
    log(world, 'home', `${c.name} crawler is home with ${tonnes} t`)
    c.hopper = 0
  }
}

function stepScout(world, dt) {
  const { scout } = world
  if (scout.state !== 'walking') return
  const gaitSpeed = GAITS[scout.gait].speed / 100 // cells per second
  let left = gaitSpeed * dt
  spendWater(world, 'scout', (COSTS.scoutPerHour * dt) / 3600, 'Scout')
  while (left > 0 && scout.step < scout.path.length) {
    const next = scout.path[scout.step]
    if (next.gait) scout.gait = next.gait
    const dx = next.x - scout.x
    const dy = next.y - scout.y
    const d = Math.hypot(dx, dy)
    if (d > 0) scout.heading = Math.atan2(dy, dx)
    if (d <= left) {
      scout.x = next.x
      scout.y = next.y
      scout.step++
      left -= d
    } else {
      scout.x += (dx / d) * left
      scout.y += (dy / d) * left
      left = 0
    }
  }
  if (scout.step >= scout.path.length) {
    scout.state = 'resting'
    scout.from = scout.to
    log(world, 'arrived', `Nasrin reached ${scout.toName}`)
  }
}

function breach(world, source) {
  const event = { x: source.x, y: source.y, kind: source.kind }
  if (source.kind === 'crawler') {
    const c = world.crawlers.find((item) => item.id === source.id)
    // The last moment when calling the carryall would still have saved the crew.
    const lastCall = world.t - (c.state === 'lifting' ? c.etaTotal : 390)
    c.state = 'lost'
    spendWater(world, 'crawlerLost', COSTS.crawlerLost, `${c.name} crawler lost`, { x: c.x, y: c.y })
    log(world, 'breach', `The worm took the ${c.name} crawler`, {
      ...event, name: c.name, tonnes: c.hopper, crew: CREW, litres: COSTS.crawlerLost, lastCall,
      riskThen: [...c.log].reverse().find((r) => r.t <= lastCall)?.p ?? null, calledLate: c.etaTotal > 0 && c.eta > 0,
    })
    c.hopper = 0
  } else if (source.kind === 'scout') {
    world.scout.state = 'lost'
    log(world, 'breach', 'The worm took Nasrin', { ...event, name: 'Nasrin', tonnes: 0, crew: 1, litres: 0, lastCall: null })
  } else if (source.kind === 'thumper') {
    world.thumpers = world.thumpers.filter((th) => th.id !== source.id)
    log(world, 'decoy', 'The worm swallowed a thumper', event)
  } else {
    world.hand = null
    log(world, 'decoy', 'The worm came for your tapping', event)
  }
}

// Anyone can see the sand move once the worm is roused. A deep worm leaves no sign.
export function wormSign(world) {
  const { worm } = world
  return worm.state === 'curious' || worm.state === 'hunting' || worm.state === 'breach' ? { x: worm.x, y: worm.y, state: worm.state, heading: worm.heading } : null
}

// ---- Orders ----

const find = (world, id) => world.crawlers.find((c) => c.id === id)

export function callCarryall(world, id) {
  const c = find(world, id)
  if (!c || (c.state !== 'drilling' && c.state !== 'full')) return false
  c.etaTotal = c.eta = Math.round(world.rng.range(300, 480))
  c.state = 'lifting'
  spendWater(world, 'carryall', COSTS.carryall, 'Carryall lift', { x: c.x, y: c.y })
  return true
}

export function sendCrawler(world, id) {
  const c = find(world, id)
  if (!c || c.state !== 'home' || c.delivered >= c.quota * 0.98 || world.t > SORTIE_S - 1200) return false
  c.etaTotal = c.eta = Math.round(world.rng.range(300, 480))
  c.state = 'returning'
  spendWater(world, 'carryall', COSTS.carryall, 'Carryall lift', { x: c.x, y: c.y })
  return true
}

export function placeThumper(world, x, y, hidden = false) {
  if (!hidden && world.thumpers.filter((th) => !th.hidden).length >= 3) return false
  world.thumpers.push({ id: `T${++world.ids}`, x, y, from: world.t, until: world.t + 1200, hidden })
  if (!hidden) spendWater(world, 'thumper', COSTS.thumper, 'Thumper', { x, y })
  return true
}

export function walk(world, route, destination) {
  const { scout } = world
  if (scout.state === 'lost' || route.steps.length < 2) return false
  Object.assign(scout, { path: route.steps, step: 1, state: 'walking', to: destination.id, toName: destination.name })
  return true
}

export function trade(world, tonnes) {
  const amount = Math.min(tonnes, world.store)
  if (amount <= 0) return 0
  world.store -= amount
  const litres = amount * COSTS.litresPerTonne
  spendWater(world, 'trade', -litres, 'Spice traded', { x: world.data.facilities[0]?.x ?? 0, y: world.data.facilities[0]?.y ?? 0 })
  addRecord(world.ledger, { kind: 'trade', when: 'today', place: 'BASE', name: 'Arrakeen Command', tonnes: Number(amount.toFixed(2)) }, amount)
  return litres
}

// The judge's hand: loudness is fixed, regularity comes from their rhythm.
export function tapGround(world, x, y, reg) {
  world.hand = { x, y, loud: 9, reg, until: world.t + 60 }
}

export const groundGainAt = (world, x, y) => groundGain(world.data, x, y)
