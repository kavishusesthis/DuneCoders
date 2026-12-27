// Ways of running a day without a person, used to train the risk model and to measure results.
import { createMockState } from '../data/mockData'
import { normalise } from '../api'
import { callCarryall, createWorld, step, wormSign } from './world'
import { features, HORIZON_S } from './risk'

let shared = null
export const sampleData = () => (shared ??= normalise(createMockState()))

const LIMIT_S = 9000

// The simple manager: drill until full, and leave when a moving ridge of sand is seen nearby.
export function simpleManager(world) {
  const sign = wormSign(world)
  for (const c of world.crawlers) {
    const near = sign && Math.hypot(sign.x - c.x, sign.y - c.y) < 4
    if (c.state === 'full' || (c.state === 'drilling' && near)) callCarryall(world, c.id)
  }
}

export function runDay(seed, manager, onSense) {
  const world = createWorld(sampleData(), { seed })
  while (!world.over && world.t < LIMIT_S) {
    step(world)
    if (world.t % 5 === 0) {
      manager?.(world)
      onSense?.(world)
    }
  }
  return world
}

export function summary(world) {
  const lost = world.crawlers.filter((c) => c.state === 'lost').length
  return {
    lost,
    crawlers: world.crawlers.length,
    spice: world.crawlers.reduce((sum, c) => sum + c.delivered, 0),
    reserve: world.water.reserve,
  }
}

export function measureHearing(seed) {
  const errors = []
  let heard = 0
  let liars = 0
  let reads = 0
  const world = runDay(seed, simpleManager, (w) => {
    reads++
    if (w.hearing.liar) liars++
    if (!w.hearing.heard) return
    heard++
    errors.push(Math.hypot(w.hearing.x - w.worm.x, w.hearing.y - w.worm.y))
  })
  return { ...summary(world), errors, heard: heard / reads, liars: liars / reads }
}

// One row every 30 seconds for each crawler that keeps drilling, with what happened next.
export function riskRows(seed) {
  const rows = []
  const world = runDay(seed, null, (w) => {
    if (w.t % 30 !== 0) return
    for (const c of w.crawlers) {
      if (c.state !== 'drilling') continue
      const near = Math.hypot(w.hearing.x - c.x, w.hearing.y - c.y)
      rows.push({ id: c.id, t: w.t, x: features(w, c), base: c.loud * Math.exp(-near / 8) })
    }
  })
  const taken = {}
  for (const e of world.events) if (e.type === 'breach' && e.kind === 'crawler') taken[world.crawlers.find((c) => c.name === e.name).id] = e.t
  for (const r of rows) r.y = taken[r.id] !== undefined && taken[r.id] - r.t <= HORIZON_S ? 1 : 0
  return { rows: rows.filter((r) => taken[r.id] === undefined || r.t < taken[r.id]) }
}
