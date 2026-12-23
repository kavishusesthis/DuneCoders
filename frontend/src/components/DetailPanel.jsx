import { coverage, format, riskLevel, spiceAdvice, waterAdvice } from './helpers'

function describe(data, item) {
  if (item.kind === 'settlement') {
    return {
      type: 'Settlement',
      advice: waterAdvice(item),
      facts: [
        ['Predicted demand', `${format(item.water_demand)} units`],
        ['Allocated', `${format(item.water_allocated)} units`],
        ['Demand met', `${Math.round(coverage(item) * 100)}%`],
        item.population && ['Population', format(item.population)],
      ],
    }
  }
  if (item.kind === 'facility') {
    const full = item.capacity ? Math.round((item.reserve / item.capacity) * 100) : 0
    return {
      type: 'Water facility',
      facts: [
        ['Reserve', `${format(item.reserve)} units`],
        ['Capacity', `${format(item.capacity)} units`],
        ['Level', `${full}% full`],
      ],
    }
  }
  return {
    type: 'Spice extraction zone',
    advice: spiceAdvice(item),
    facts: [
      ['Predicted yield', `${format(item.predicted_yield)} units`],
      ['Risk', `${riskLevel(item.risk)} (${Math.round(item.risk * 100)}%)`],
      ['Priority', `${item.priority} of ${data.zones.length}`],
    ],
  }
}

export default function DetailPanel({ data, item, onClose }) {
  const { type, advice, facts } = describe(data, item)
  return (
    <section className={`detail ${item.kind}`} aria-live="polite">
      <button className="close" onClick={onClose} aria-label="Close details">
        ×
      </button>
      <p className="detail-type">{type}</p>
      <h2>{item.name}</h2>
      <dl>
        {[...facts, ['Grid position', `${item.x}, ${item.y}`]].filter(Boolean).map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {advice && <p className="advice">{advice}</p>}
    </section>
  )
}
