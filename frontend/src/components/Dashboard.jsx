import { Bar } from './Bar'
import DetailPanel from './DetailPanel'
import RoutePanel from './RoutePanel'
import ThreatPanel from './ThreatPanel'
import { SPICE_STATUS, TARGET_DAYS, WATER_STATUS, litres, tonnes } from './helpers'

function WaterList({ data, selectedId, onSelect }) {
  return (
    <>
      {data.waterSummary && <p className={data.waterAlert ? 'alert' : 'summary'}>{data.waterSummary}</p>}
      <ul className="list">
        {data.settlements.map((s) => (
          <li key={s.id}>
            <button className="row" aria-pressed={selectedId === s.id} onClick={() => onSelect(s.id)}>
              <span className="row-top">
                <span>{s.name}</span>
                <strong>{s.days.toFixed(1)} days</strong>
              </span>
              <Bar value={s.days / TARGET_DAYS} kind="water" />
              <span className="row-note">
                {WATER_STATUS[s.status] || s.status}, {s.allocated > 0 ? `gets ${litres(s.allocated)}` : 'needs no delivery'}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

function SpiceList({ zones, selectedId, onSelect }) {
  const maxYield = Math.max(0.01, ...zones.map((z) => z.predictedYield))
  return (
    <ul className="list">
      {zones.map((z) => (
        <li key={z.id}>
          <button className="row" aria-pressed={selectedId === z.id} onClick={() => onSelect(z.id)}>
            <span className="row-top">
              <span>
                #{z.priority} {z.name}
              </span>
              <strong>{tonnes(z.predictedYield)}</strong>
            </span>
            <Bar value={z.predictedYield / maxYield} kind="spice" />
            <span className="row-note">
              {SPICE_STATUS[z.status] || z.status}, quota {tonnes(z.quota)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  )
}

export default function Dashboard({ data, tab, onTab, selected, onSelect, sandworm, routing }) {
  const demand = data.settlements.reduce((sum, s) => sum + s.demand, 0)
  const remaining = data.facilities.reduce((sum, f) => sum + f.remaining, 0)
  const totalYield = data.zones.reduce((sum, z) => sum + z.predictedYield, 0)

  return (
    <aside className="dashboard">
      <dl className="totals">
        <div>
          <dt>Water demand</dt>
          <dd>{Math.round(demand / 1000)} kL</dd>
        </div>
        <div>
          <dt>Reserve left</dt>
          <dd>{Math.round(remaining / 1000)} kL</dd>
        </div>
        <div>
          <dt>Spice yield</dt>
          <dd>{totalYield.toFixed(1)} t</dd>
        </div>
      </dl>

      {selected && tab !== 'route' && <DetailPanel item={selected} onClose={() => onSelect(null)} />}

      <div className="tabs">
        <button aria-pressed={tab === 'water'} onClick={() => onTab('water')}>
          Water
        </button>
        <button aria-pressed={tab === 'spice'} onClick={() => onTab('spice')}>
          Spice
        </button>
        <button aria-pressed={tab === 'threats'} onClick={() => onTab('threats')}>
          Threats
        </button>
        <button aria-pressed={tab === 'route'} onClick={() => onTab('route')}>
          Route
        </button>
      </div>
      {tab === 'water' && <WaterList data={data} selectedId={selected?.id} onSelect={onSelect} />}
      {tab === 'spice' && <SpiceList zones={data.zones} selectedId={selected?.id} onSelect={onSelect} />}
      {tab === 'route' && <RoutePanel data={data} {...routing} />}
      {tab === 'threats' && (
        <ThreatPanel
          data={data}
          sandworm={sandworm}
          selectedId={selected?.id}
          onSelect={onSelect}
        />
      )}
    </aside>
  )
}
