import { parallel } from './parallel.mjs'
const t0 = performance.now()
const r = await parallel('src/sim/policies.js', 'measureHearing', Array.from({ length: 90 }, (_, i) => 1000 + i))
const mean = (f) => r.reduce((s, x) => s + f(x), 0) / r.length
const e = r.flatMap((x) => x.errors).sort((a, b) => a - b)
console.log({ perCrawler: mean((x) => x.lost / x.crawlers), days: mean((x) => (x.lost > 0 ? 1 : 0)), spice: mean((x) => x.spice), reserve: mean((x) => x.reserve), heard: mean((x) => x.heard), med: e[e.length >> 1], p90: e[Math.floor(e.length * 0.9)], falseLiar: mean((x) => x.liars), s: (performance.now() - t0) / 1000 })
