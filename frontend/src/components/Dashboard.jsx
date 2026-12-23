import DetailPanel from './DetailPanel'
import { coverage, format, riskLevel } from './helpers'

export function Bar({ value, kind }) {
  const percent = Math.round(Math.max(0, Math.min(1, value)) * 100)
  return (
    <span className="bar">
      <span className={`bar-fill ${kind}`} style={{ width: `${percent}%` }} />
    </span>
  )
}

function WaterList({ settlements, selectedId, onSelect }) {
  // The settlements that are shortest of water come first.
  const sorted = [...settlements].sort((a, b) => coverage(a) - coverage(b))
  return (
    <ul className="list">
      {sorted.map((s) => (
        <li key={s.id}>
          <button className="row" aria-pressed={selectedId === s.id} onClick={() => onSelect(s.id)}>
            <span className="row-top">
              <span>{s.name}</span>
              <strong>{Math.round(coverage(s) * 100)}% met</strong>
            </span>
            <Bar value={coverage(s)} kind="water" />
            <span className="row-note">
              {format(s.water_allocated)} of {format(s.water_demand)} units
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

function SpiceList({ zones, selectedId, onSelect }) {
  const maxYield = Math.max(1, ...zones.map((z) => z.predicted_yield))
  return (
    <ul className="list">
      {zones.map((z) => (
        <li key={z.id}>
          <button className="row" aria-pressed={selectedId === z.id} onClick={() => onSelect(z.id)}>
            <span className="row-top">
              <span>
                #{z.priority} {z.name}
              </span>
              <strong>{format(z.predicted_yield)} units</strong>
            </span>
            <Bar value={z.predicted_yield / maxYield} kind="spice" />
            <span className="row-note">{riskLevel(z.risk)} risk</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

export default function Dashboard({ data, tab, onTab, selected, onSelect }) {
  const demand = data.settlements.reduce((sum, s) => sum + s.water_demand, 0)
  const reserve = data.facilities.reduce((sum, f) => sum + f.reserve, 0)
  const totalYield = data.zones.reduce((sum, z) => sum + z.predicted_yield, 0)

  return (
    <aside className="dashboard">
      <dl className="totals">
        <div>
          <dt>Water demand</dt>
          <dd>{format(demand)}</dd>
        </div>
        <div>
          <dt>Water reserve</dt>
          <dd>{format(reserve)}</dd>
        </div>
        <div>
          <dt>Spice yield</dt>
          <dd>{format(totalYield)}</dd>
        </div>
      </dl>

      {selected && <DetailPanel data={data} item={selected} onClose={() => onSelect(null)} />}

      <div className="tabs">
        <button aria-pressed={tab === 'water'} onClick={() => onTab('water')}>
          Water distribution
        </button>
        <button aria-pressed={tab === 'spice'} onClick={() => onTab('spice')}>
          Spice extraction
        </button>
      </div>
      {tab === 'water' ? (
        <WaterList settlements={data.settlements} selectedId={selected?.id} onSelect={onSelect} />
      ) : (
        <SpiceList zones={data.zones} selectedId={selected?.id} onSelect={onSelect} />
      )}
    </aside>
  )
}
