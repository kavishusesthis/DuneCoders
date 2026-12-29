import { SPICE_STATUS, WATER_STATUS, litres, percent, spiceAdvice, stormLevel, tonnes } from './helpers'

function describe(item) {
  if (item.kind === 'settlement') {
    return {
      type: 'Settlement',
      advice: item.recommendation,
      facts: [
        ['Status', WATER_STATUS[item.status] || item.status],
        ['Predicted demand', `${litres(item.demand)}/day`],
        ['Water in stock', litres(item.stock)],
        ['Delivery', litres(item.allocated)],
        ['Supply after delivery', `${item.days.toFixed(2)} days`],
      ],
    }
  }
  if (item.kind === 'facility') {
    return {
      type: 'Base and water reserve',
      facts: [
        ['Reserve', litres(item.reserve)],
        ['Sent to settlements', litres(item.sent)],
        ['Left in reserve', litres(item.remaining)],
      ],
    }
  }
  if (item.kind === 'sensor') {
    return {
      type: `${item.type[0].toUpperCase()}${item.type.slice(1)} sensor`,
      facts: [
        ['Near', item.near],
        ['Signal', item.reading === undefined ? 'No data' : `${Math.round(item.reading * 100)}% of maximum`],
      ],
    }
  }
  return {
    type: 'Spice extraction zone',
    advice: spiceAdvice(item),
    facts: [
      ['Status', SPICE_STATUS[item.status] || item.status],
      ['Predicted yield', `${tonnes(item.predictedYield)}/day`],
      ['Quota', `${tonnes(item.quota)}/day`],
      ['Equipment efficiency', percent(item.efficiency)],
      ...(item.hours === null ? [] : [['Operating hours', `${item.hours.toFixed(1)} h/day`]]),
    ],
  }
}

function weatherFacts(weather) {
  if (!weather) return []
  return [
    ['Storm intensity', `${stormLevel(weather.storm)} (${percent(weather.storm)})`],
    ['Temperature', `${weather.temperature.toFixed(0)}°C`],
    ['Wind', `${weather.windKmh.toFixed(0)} km/h from ${weather.windFrom}`],
    ['Moisture', `${weather.moisture.toFixed(0)}%`],
  ]
}

export default function DetailPanel({ item, onClose }) {
  const { type, advice, facts } = describe(item)
  return (
    <section className={`detail ${item.kind}`} aria-live="polite">
      <button className="close" onClick={onClose} aria-label="Close details">
        ×
      </button>
      <p className="detail-type">{type}</p>
      <h2>{item.name}</h2>
      <dl>
        {[...facts, ...weatherFacts(item.weather), ['Grid position', `${item.x}, ${item.y}`]].map(([name, value]) => (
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
