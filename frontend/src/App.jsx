import { useCallback, useEffect, useMemo, useState } from 'react'
import { loadState } from './api'
import Dashboard from './components/Dashboard'
import DesertScene from './scene/DesertScene'
import './styles.css'

const SOURCE_TEXT = {
  demo: 'Sample model run',
  live: 'Live data',
  fallback: 'Backend unreachable, showing sample run',
}

export default function App() {
  const [state, setState] = useState(null)
  const [layers, setLayers] = useState({ water: true, spice: true, routes: true })
  const [tab, setTab] = useState('water')
  const [selectedId, setSelectedId] = useState(null)

  const refresh = useCallback(() => loadState().then(setState), [])

  useEffect(() => {
    refresh()
  }, [refresh])

  const data = state?.data

  // One lookup of everything that can be clicked on the map.
  const items = useMemo(() => {
    if (!data) return {}
    const tagged = [
      ...data.settlements.map((s) => ({ ...s, kind: 'settlement' })),
      ...data.facilities.map((f) => ({ ...f, kind: 'facility' })),
      ...data.zones.map((z) => ({ ...z, kind: 'zone' })),
    ]
    return Object.fromEntries(tagged.map((item) => [item.id, item]))
  }, [data])

  if (!data) return <p className="loading">Loading the desert…</p>

  const select = (id) => {
    setSelectedId(id)
    if (!id) return
    const isZone = items[id]?.kind === 'zone'
    setTab(isZone ? 'spice' : 'water')
    // Make sure a zone picked from the list is visible on the map.
    if (isZone) setLayers((current) => ({ ...current, spice: true }))
  }

  const available = data.routes.length > 0 ? ['water', 'spice', 'routes'] : ['water', 'spice']

  return (
    <div className="app">
      <header className="topbar">
        <h1>Arrakis Pulse</h1>
        <span className={`badge ${state.source}`}>{SOURCE_TEXT[state.source]}</span>
        <button className="refresh" onClick={refresh}>
          Refresh
        </button>
      </header>

      <main className="map">
        <DesertScene data={data} layers={layers} selected={items[selectedId]} onSelect={select} />
        <div className="layers" role="group" aria-label="Map layers">
          {available.map((name) => (
            <label key={name} className={name}>
              <input
                type="checkbox"
                checked={layers[name]}
                onChange={() => setLayers((current) => ({ ...current, [name]: !current[name] }))}
              />
              {name[0].toUpperCase() + name.slice(1)}
            </label>
          ))}
        </div>
      </main>

      <Dashboard data={data} tab={tab} onTab={setTab} selected={items[selectedId]} onSelect={select} />
    </div>
  )
}
