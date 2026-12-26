// Turns what the sensors hear into the chance that the worm takes a crawler in the next 10 minutes.
// The weights are learned from simulated days by scripts/train-risk.mjs.
import { groundGain } from './ground'
import model from './riskModel.json'

export const HORIZON_S = 600
const REACH = 10
const MEMORY_S = 600

export const pullAt = (data, s, x, y) =>
  s.loud * s.reg * s.reg * groundGain(data, s.x, s.y) * Math.exp(-Math.hypot(s.x - x, s.y - y) / REACH)

// Called each time the sensors are read. Remembers how much attention we have been drawing.
export function trackExposure(world, sources, dt) {
  const { hearing, data } = world
  const keep = Math.exp(-dt / MEMORY_S)
  let strongest = 0
  for (const s of sources) strongest = Math.max(strongest, pullAt(data, s, hearing.x, hearing.y))
  world.attention = world.attention * keep + strongest * (1 - keep)
  world.strongest = strongest
}

export function features(world, place) {
  const { hearing, data } = world
  const distance = Math.hypot(hearing.x - place.x, hearing.y - place.y)
  const past = hearing.history[0]
  const seconds = past ? Math.max(5, world.t - past.t) : 5
  const closing = past ? (Math.hypot(past.x - place.x, past.y - place.y) - distance) / (seconds / 60) : 0
  const pull = pullAt(data, { ...place, loud: place.loud ?? 3, reg: place.reg ?? 0.8 }, hearing.x, hearing.y)
  const power = Math.min(4, Math.max(0, hearing.power))
  return [
    Math.min(3, world.attention * 3),
    distance / 10,
    power,
    power * Math.exp(-distance / 6),
    Math.max(-4, Math.min(8, closing)) / 4,
    Math.min(1.5, pull / Math.max(0.05, world.strongest)),
    world.attention * 3 * Math.min(1.5, pull / Math.max(0.05, world.strongest)),
  ]
}

const REASONS = [
  'steady drilling is drawing attention',
  null,
  'the worm is moving fast',
  'the worm is loud and close',
  'it is getting closer',
  'this is the loudest spot on the sand',
  'this crawler is the main target',
]

export function predict(x, weights = model) {
  let sum = weights.bias
  for (let i = 0; i < x.length; i++) sum += weights.w[i] * ((x[i] - weights.mean[i]) / weights.sd[i])
  return 1 / (1 + Math.exp(-sum))
}

export function crawlerRisk(world, crawler) {
  const x = features(world, crawler)
  const p = predict(x)
  const distanceM = Math.round((x[1] * 10 * 100) / 50) * 50
  const reasons = x
    .map((value, i) => ({ text: REASONS[i], push: model.w[i] * ((value - model.mean[i]) / model.sd[i]) }))
    .filter((r) => r.text && r.push > 0.15)
    .sort((a, b) => b.push - a.push)
    .slice(0, 2)
    .map((r) => r.text)
  return { p, reasons, distanceM }
}

export const riskWord = (p) => (p >= 0.3 ? 'Critical' : p >= 0.12 ? 'Rising' : 'Low')
