// Water is the currency: every action is paid for in litres.
import { DEMAND_ERROR } from '../config'

const DAY = 86400

export function createWater(data) {
  return {
    start: data.facilities.reduce((sum, f) => sum + f.remaining, 0),
    reserve: data.facilities.reduce((sum, f) => sum + f.remaining, 0),
    settlements: data.settlements.map((s) => ({ id: s.id, name: s.name, stock: s.stock + s.allocated, demand: s.demand })),
    ration: 0,
    drunk: 0,
    logged: 0, // everything the colony knows it spent (minus what it earned)
    spends: [],
    stolen: 0,
  }
}

// The only way to spend or earn water from the reserve.
export function spendWater(world, action, litres, reason, at) {
  const { water } = world
  const paid = litres > 0 ? Math.min(litres, water.reserve) : litres
  water.reserve -= paid
  water.logged += paid
  if (at) {
    water.spends.push({ id: ++world.ids, t: world.t, action, litres: paid, reason, ...at })
    if (water.spends.length > 40) water.spends.shift()
  }
  return paid
}

export function drink(water, dt) {
  for (const s of water.settlements) {
    const need = (s.demand * (1 - water.ration) * dt) / DAY
    const used = Math.min(need, s.stock)
    s.stock -= used
    water.drunk += used
  }
}

// Days until the first settlement runs dry, if the reserve always goes to whoever is driest.
export function daysUntilThirst(settlements, reserve, demandFactor = 1) {
  const list = settlements
    .filter((s) => s.demand > 0)
    .map((s) => ({ stock: s.stock, demand: s.demand * demandFactor }))
    .sort((a, b) => a.stock / a.demand - b.stock / b.demand)
  if (!list.length) return Infinity
  let stock = Math.max(0, reserve)
  let demand = 0
  let days = 0
  for (let i = 0; i < list.length; i++) {
    stock += list[i].stock
    demand += list[i].demand
    days = stock / demand
    const next = list[i + 1]
    if (!next || days <= next.stock / next.demand) return days
  }
  return days
}

export function thirst(water) {
  const use = 1 - water.ration
  const at = (factor) => daysUntilThirst(water.settlements, water.reserve, use * factor)
  const first = [...water.settlements].sort((a, b) => a.stock / a.demand - b.stock / b.demand)[0]
  return { days: at(1), low: at(1 + DEMAND_ERROR), high: at(1 - DEMAND_ERROR), first: first?.name }
}

// How much a number of litres changes the main figure, in minutes.
export function litresAsMinutes(water, litres) {
  const now = daysUntilThirst(water.settlements, water.reserve, 1 - water.ration)
  const then = daysUntilThirst(water.settlements, water.reserve - litres, 1 - water.ration)
  return (then - now) * 24 * 60
}
