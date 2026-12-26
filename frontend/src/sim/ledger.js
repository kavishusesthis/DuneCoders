// The record book. Two different checks, because they prove different things:
//  - the hash chain shows a record was changed after it was written
//  - the vibration check shows whether it was true when it was written
import { sha256 } from './sha256'

export const SAND_ERROR = 0.08
export const SINGLE_ALARM = 3
export const TOTAL_ALARM = 3.5

const contents = (r) => JSON.stringify([r.n, r.kind, r.when, r.place, r.tonnes, r.prev])
export const hashOf = (r) => sha256(contents(r))

export const createLedger = () => ({ records: [], heard: {} })

// `heard` is what the sensors measured. It is kept apart from the record, as a real system would.
export function addRecord(ledger, fields, heard) {
  const prev = ledger.records.at(-1)?.hash ?? '0'.repeat(64)
  const record = { n: ledger.records.length + 1, ...fields, prev }
  record.hash = hashOf(record)
  ledger.records.push(record)
  ledger.heard[record.n] = heard
  return record
}

// The number of the first record that no longer matches its hash, or null.
export function brokenAt(ledger) {
  let prev = '0'.repeat(64)
  for (const r of ledger.records) {
    if (r.prev !== prev || hashOf(r) !== r.hash) return r.n
    prev = r.hash
  }
  return null
}

export const gapScore = (record, heard) => (record.tonnes - heard) / (SAND_ERROR * Math.max(heard, 0.25))

export function checkRecord(ledger, record) {
  const heard = ledger.heard[record.n] ?? 0
  if (hashOf(record) !== record.hash) {
    return { ok: false, heard, why: `Record ${record.n} was changed after it was written.` }
  }
  if (record.kind !== 'harvest') return { ok: true, heard, why: 'Trades are checked against the store, not the sand.' }
  const z = gapScore(record, heard)
  if (z > SINGLE_ALARM) return { ok: false, heard, z, why: `They wrote ${record.tonnes.toFixed(2)} t. The sand heard about ${heard.toFixed(1)} t.` }
  if (z < -SINGLE_ALARM) return { ok: false, heard, z, why: `The sand heard about ${heard.toFixed(1)} t, but only ${record.tonnes.toFixed(2)} t was written. Some may have been skimmed.` }
  return { ok: true, heard, z, why: `The sand heard about ${heard.toFixed(1)} t, which matches.` }
}

// Small lies add up: this looks at all of one zone's records together.
export function checkPlace(ledger, place) {
  const list = ledger.records.filter((r) => r.kind === 'harvest' && r.place === place)
  if (list.length < 3) return { ok: true, score: 0, count: list.length }
  const score = list.reduce((sum, r) => sum + gapScore(r, ledger.heard[r.n] ?? 0), 0) / Math.sqrt(list.length)
  return { ok: Math.abs(score) <= TOTAL_ALARM, score, count: list.length, name: list[0].name }
}

export function audit(ledger) {
  const flags = []
  const broken = brokenAt(ledger)
  if (broken) flags.push({ key: `chain-${broken}`, n: broken, text: `Record ${broken} was changed after it was written.` })
  for (const r of ledger.records) {
    if (r.n === broken) continue
    const result = checkRecord(ledger, r)
    if (!result.ok) flags.push({ key: `record-${r.n}`, n: r.n, text: result.why })
  }
  for (const place of new Set(ledger.records.map((r) => r.place))) {
    const result = checkPlace(ledger, place)
    const already = flags.some((f) => ledger.records[f.n - 1]?.place === place)
    if (!result.ok && !already) flags.push({ key: `total-${place}`, place, text: `Small gaps add up in ${result.name}: ${result.count} records all lean the same way.` })
  }
  return flags
}
