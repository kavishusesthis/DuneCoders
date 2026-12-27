import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { loadState, normalise } from './api'
import Dashboard from './components/Dashboard'
import ScenarioPanel from './components/ScenarioPanel'
import { exampleThreat } from './data/exampleThreat'
import DesertScene from './scene/DesertScene'
import './styles.css'

const FIRST_SEED = 42

const SOURCE_TEXT = {
  live: 'Live data',
  fallback: 'Backend not connected, showing saved run',
}

const LAYER_NAMES = {
  water: 'Water',
  spice: 'Spice',
  storm: 'Storm map',
  sensors: 'Sensors',
  sandworm: 'Sandworm',
  routes: 'Routes',
}

export default function App() {
  const [state, setState] = useState(null)
  const [scenario, setScenario] = useState('nominal')
  const [seed, setSeed] = useState(FIRST_SEED)
  const [example, setExample] = useState(false)
  const [layers, setLayers] = useState({
    water: true,
    spice: true,
    storm: false,
    sensors: false,
    sandworm: true,
    routes: true,
  })
  const [tab, setTab] = useState('water')
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(true)
  const latest = useRef(0)

  const load = useCallback(async (nextScenario, nextSeed) => {
    const request = ++latest.current
    setLoading(true)
    const result = await loadState(nextScenario, nextSeed)
    // Ignore an old answer if something newer was asked for in the meantime.
    if (request !== latest.current) return
    setState(result)
    setLoading(false)
  }, [])

  useEffect(() => {
    load('nominal', FIRST_SEED)
  }, [load])

  const data = useMemo(() => {
    if (!state) return null
    return normalise(example ? { ...state.raw, ...exampleThreat } : state.raw)
  }, [state, example])

  // One lookup of everything that can be clicked on the map.
  const items = useMemo(() => {
    if (!data) return {}
    const tagged = [
      ...data.settlements.map((s) => ({ ...s, kind: 'settlement' })),
      ...data.facilities.map((f) => ({ ...f, kind: 'facility' })),
      ...data.zones.map((z) => ({ ...z, kind: 'zone' })),
      ...data.sensors.map((s) => ({ ...s, kind: 'sensor' })),
    ]
    return Object.fromEntries(tagged.map((item) => [item.id, item]))
  }, [data])

  if (!data) return <p className="loading">Loading the desert…</p>

  const isLive = state.source === 'live'

  const chooseScenario = (next) => {
    setScenario(next)
    load(next, seed)
  }

  // Live: same scenario with different conditions. Not connected: try the backend again.
  const refresh = () => {
    const next = isLive ? Math.floor(Math.random() * 100000) : FIRST_SEED
    setSeed(next)
    load(scenario, next)
  }

  const chooseTab = (next) => {
    setTab(next)
    // The storm map belongs with the threats, so it is shown when that tab opens.
    if (next === 'threats') setLayers((current) => ({ ...current, storm: true }))
  }

  const select = (id) => {
    setSelectedId(id)
    const kind = items[id]?.kind
    if (kind === 'settlement' || kind === 'facility') setTab('water')
    if (kind === 'zone') {
      // Stay on Threats if that is where the zone was picked.
      setTab((current) => (current === 'threats' ? current : 'spice'))
      setLayers((current) => ({ ...current, spice: true }))
    }
  }

  const toggleExample = () => {
    if (!example) setLayers((current) => ({ ...current, sensors: true, sandworm: true, routes: true }))
    setExample(!example)
  }

  const available = Object.keys(LAYER_NAMES).filter((name) => {
    if (name === 'sandworm') return data.sandworm
    if (name === 'routes') return data.routes.length > 0
    return true
  })

  return (
    <div className="app">
      <header className="topbar">
        <h1>Arrakis Pulse</h1>
        <span className={`badge ${state.source}`}>{SOURCE_TEXT[state.source]}</span>
        <button className="refresh" onClick={refresh} disabled={loading}>
          {loading ? 'Loading…' : isLive ? 'New conditions' : 'Try again'}
        </button>
      </header>

      <main className="map">
        <DesertScene data={data} layers={layers} selected={items[selectedId]} onSelect={select} />
        <ScenarioPanel data={data} chosen={scenario} loading={loading} onChoose={chooseScenario} />
        <div className="layers" role="group" aria-label="Map layers">
          {available.map((name) => (
            <label key={name} className={name}>
              <input
                type="checkbox"
                checked={layers[name]}
                onChange={() => setLayers((current) => ({ ...current, [name]: !current[name] }))}
              />
              {LAYER_NAMES[name]}
              {example && (name === 'sandworm' || name === 'routes') && ' (example)'}
            </label>
          ))}
        </div>
        {layers.storm && (
          <div className="storm-key" aria-label="Storm map colours">
            <span style={{ '--key': '#3f8f6b' }}>Low</span>
            <span style={{ '--key': '#f0c445' }}>Medium</span>
            <span style={{ '--key': '#d3321d' }}>High</span>
          </div>
        )}
      </main>

      <Dashboard
        data={data}
        tab={tab}
        onTab={chooseTab}
        selected={items[selectedId]}
        onSelect={select}
        example={example}
        onExample={toggleExample}
      />
    </div>
  )
}
