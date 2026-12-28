import { percent } from './helpers'

const MODES = [
  { id: 'fastest', name: 'Fastest' },
  { id: 'balanced', name: 'Balanced' },
  { id: 'safest', name: 'Safest' },
]

function PlaceSelect({ label, value, data, onChange }) {
  const option = (p) => (
    <option key={p.id} value={p.id}>
      {p.name}
    </option>
  )
  return (
    <label className="field">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        <optgroup label="Base">{data.facilities.map(option)}</optgroup>
        <optgroup label="Settlements">{data.settlements.map(option)}</optgroup>
        <optgroup label="Spice zones">{data.zones.map(option)}</optgroup>
      </select>
    </label>
  )
}

function RouteResult({ route }) {
  const { metrics } = route
  const facts = [
    ['Length', metrics.length !== null && `${metrics.length.toFixed(0)} cells`],
    ['Shortest route', metrics.shortest !== null && `${metrics.shortest.toFixed(0)} cells`],
    ['Detour', metrics.detour !== null && `${metrics.detour.toFixed(0)}% longer`],
    ['Travel cost', metrics.cost !== null && metrics.cost.toFixed(1)],
    ['Strongest storm on route', metrics.storm !== null && percent(metrics.storm)],
    ['Closest to sandworm', metrics.worm !== null && `${metrics.worm.toFixed(1)} cells`],
  ].filter(([, value]) => value)
  return (
    <>
      <dl className="facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {metrics.fallback && (
        <p className="alert">No fully safe route exists right now. This is the least dangerous one.</p>
      )}
      {route.warnings.map((text) => (
        <p key={text} className="alert">
          {text}
        </p>
      ))}
    </>
  )
}

export default function RoutePanel({ data, options, onChange, route, error, connected }) {
  const set = (change) => onChange({ ...options, ...change })
  return (
    <div className="route">
      <PlaceSelect label="From" value={options.start} data={data} onChange={(start) => set({ start })} />
      <PlaceSelect label="To" value={options.goal} data={data} onChange={(goal) => set({ goal })} />
      <p className="row-note">You can also click a place on the map to go there.</p>

      <div className="modes" role="group" aria-label="Route type">
        {MODES.map((m) => (
          <button key={m.id} aria-pressed={options.mode === m.id} onClick={() => set({ mode: m.id })}>
            {m.name}
          </button>
        ))}
      </div>
      <label className="check">
        <input type="checkbox" checked={options.avoidWorm} onChange={() => set({ avoidWorm: !options.avoidWorm })} />
        Avoid the sandworm
      </label>
      <label className="check">
        <input type="checkbox" checked={options.avoidStorm} onChange={() => set({ avoidStorm: !options.avoidStorm })} />
        Avoid strong storms
      </label>

      {!connected && <p className="example-note">Routes need the backend. Start it, then click Try again.</p>}
      {connected && error && <p className="alert">{error}</p>}
      {connected && options.start === options.goal && <p className="row-note">Choose two different places.</p>}
      {route && <RouteResult route={route} />}
      {route && (
        <ul className="route-key">
          <li className="path">Planned route</li>
          <li className="shortest">Shortest route, ignoring danger</li>
          <li className="avoided">Avoided cells</li>
        </ul>
      )}
    </div>
  )
}
