import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { loadSandworm, loadState, normalise } from './api'
import Dashboard from './components/Dashboard'
import ScenarioPanel from './components/ScenarioPanel'
import DesertScene from './scene/DesertScene'
import './styles.css'

const FIRST_SEED = 42
const FRAME_MS = 2000 // the readings are 2 seconds apart, so this plays at real speed
const CLOSE_CELLS = 5 // the screen shakes when the sandworm is this close to a spice zone
const END_PAUSE = 2 // moments to wait before the event starts again

const NO_READINGS = {}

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
  const [event, setEvent] = useState(null)
  const [moment, setMoment] = useState(0)
  const [playing, setPlaying] = useState(true)
  const [arrived, setArrived] = useState(false) // the opening camera move is over
  const onArrive = useCallback(() => setArrived(true), [])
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
  const [resetCount, setResetCount] = useState(0)
  const latest = useRef(0)
  const connected = state?.source === 'live'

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

  // The sandworm event only depends on the seed, not on the scenario.
  useEffect(() => {
    let current = true
    loadSandworm(seed, () => current).then((result) => {
      if (!current || !result) return
      setEvent(result)
      setMoment(0)
    })
    return () => {
      current = false
    }
  }, [seed, connected])

  const momentCount = event?.frames.length || 0
  useEffect(() => {
    if (!playing || !arrived || momentCount === 0) return
    const timer = setInterval(() => setMoment((m) => (m + 1) % (momentCount + END_PAUSE)), FRAME_MS)
    return () => clearInterval(timer)
  }, [playing, arrived, momentCount])
  const frame = event?.frames[Math.min(moment, momentCount - 1)] || null

  const data = useMemo(() => (state ? normalise(state.raw) : null), [state])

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

  const picked = items[selectedId]
  const selected = picked?.kind === 'sensor' ? { ...picked, reading: frame?.readings[picked.id] } : picked
  const worm = layers.sandworm ? frame?.worm : null

  const chooseScenario = (next) => {
    setScenario(next)
    load(next, seed)
  }

  // Live: same scenario with different conditions. Not connected: try the backend again.
  const refresh = () => {
    const next = connected ? Math.floor(Math.random() * 100000) : FIRST_SEED
    setSeed(next)
    load(scenario, next)
  }

  const chooseTab = (next) => {
    setTab(next)
    // The storm map and sensors belong with the threats, so they are shown when that tab opens.
    if (next === 'threats') setLayers((current) => ({ ...current, storm: true, sensors: true, sandworm: true }))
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

  // The sandworm is right next to a spice zone.
  const danger = arrived && Boolean(worm) && frame.zones.some((z) => z.distance <= CLOSE_CELLS)

  const showWholeMap = () => {
    setSelectedId(null)
    setResetCount((n) => n + 1)
  }

  const available = Object.keys(LAYER_NAMES).filter((name) => name !== 'routes' || data.routes.length > 0)

  return (
    <div className="app">
      <header className="topbar">
        <h1>Arrakis Pulse</h1>
        <span className={`badge ${state.source}`}>{SOURCE_TEXT[state.source]}</span>
        <button className="refresh" onClick={refresh} disabled={loading}>
          {loading ? 'Loading…' : connected ? 'New conditions' : 'Try again'}
        </button>
      </header>

      <main className="map">
        <DesertScene
          data={data}
          layers={layers}
          readings={frame?.readings || NO_READINGS}
          worm={worm}
          selected={selected}
          onSelect={select}
          resetCount={resetCount}
          danger={danger}
          arrived={arrived}
          onArrive={onArrive}
        />
        <div className={`danger-edge ${danger ? 'on' : ''}`} />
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
              {name === 'sandworm' && event?.source === 'saved' && ' (saved run)'}
            </label>
          ))}
        </div>
        <div className="view-help">
          <button onClick={showWholeMap}>Whole map</button>
          <span>Drag to turn, right-drag to move, scroll to zoom</span>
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
        selected={selected}
        onSelect={select}
        sandworm={{ frame, source: event?.source, playing, onPlay: () => setPlaying(!playing) }}
      />
    </div>
  )
}
