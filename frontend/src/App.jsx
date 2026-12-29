import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { loadSandworm, loadState, normalise } from './api'
import { useLiveWorm } from './useLiveWorm'
import { useRoute } from './useRoute'
import { RUN_CHOSEN, firstRun, otherRun } from './wormRuns'
import Dashboard from './components/Dashboard'
import ScenarioPanel from './components/ScenarioPanel'
import DesertScene from './scene/DesertScene'
import './styles.css'

const FIRST_SEED = 42
const FRAME_MS = 2000 // the readings are 2 seconds apart, so this plays at real speed
const CLOSE_CELLS = 5 // the screen shakes when the sandworm is this close to a spice zone
const END_PAUSE = 1 // moments to wait before the next run starts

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
  route: 'Route',
}

export default function App() {
  const [state, setState] = useState(null)
  const [scenario, setScenario] = useState('nominal')
  const [seed, setSeed] = useState(FIRST_SEED)
  const [event, setEvent] = useState(null)
  const [run, setRun] = useState(firstRun) // which recorded sandworm run is playing
  const upcomingRun = useRef(null)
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
    route: true,
  })
  const [routeOptions, setRouteOptions] = useState({
    wanted: false, // becomes true when the Route tab is opened
    start: 'BASE',
    goal: 'E1',
    mode: 'balanced',
    avoidWorm: true,
    avoidStorm: false,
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

  // The live sandworm comes first. The recorded runs are for when the backend can't send it,
  // or when a certain run was asked for in the address.
  const canBeLive = connected && !RUN_CHOSEN
  const live = useLiveWorm({ wanted: canBeLive, moving: playing && arrived, scenario })
  const isLive = canBeLive && !live.failed
  const showRecorded = Boolean(state) && !isLive

  useEffect(() => {
    if (!showRecorded) return
    let current = true
    loadSandworm(run, () => current).then((result) => {
      if (!current || !result) return
      setEvent({ ...result, run })
      setMoment(0)
      // Load the following run while this one plays, so there is no waiting between them.
      upcomingRun.current = otherRun(run)
      if (result.source === 'live') loadSandworm(upcomingRun.current, () => true)
    })
    return () => {
      current = false
    }
  }, [run, connected, showRecorded])

  const momentCount = event?.frames.length || 0
  const lastMoment = momentCount + END_PAUSE
  useEffect(() => {
    if (!showRecorded || !playing || !arrived || momentCount === 0) return
    const timer = setInterval(() => setMoment((m) => Math.min(m + 1, lastMoment)), FRAME_MS)
    return () => clearInterval(timer)
  }, [showRecorded, playing, arrived, momentCount, lastMoment])

  const goToNextRun = useCallback(() => {
    setRun((now) => (upcomingRun.current === null || upcomingRun.current === now ? otherRun(now) : upcomingRun.current))
  }, [])

  // When a run is over, continue with a different one. The last picture stays until it has loaded.
  const isOver = momentCount > 0 && moment >= lastMoment && event.run === run
  useEffect(() => {
    if (isOver) goToNextRun()
  }, [isOver, goToNextRun])

  const frame = isLive ? live.frame : event?.frames[Math.min(moment, momentCount - 1)] || null
  const wormSource = isLive ? 'step' : event?.source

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

  const { route, error: routeError } = useRoute({
    options: routeOptions,
    scenario: data?.scenario,
    seed,
    // Only the sandworm changes from moment to moment, so without it one request is enough.
    sandworm: routeOptions.avoidWorm && frame?.worm ? frame.raw : null,
    connected,
  })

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
    goToNextRun()
    load(scenario, next)
  }

  const chooseTab = (next) => {
    setTab(next)
    // The storm map and sensors belong with the threats, so they are shown when that tab opens.
    if (next === 'route') {
      setRouteOptions((current) => ({ ...current, wanted: true }))
      setLayers((current) => ({ ...current, route: true }))
    }
    if (next === 'threats') setLayers((current) => ({ ...current, storm: true, sensors: true, sandworm: true }))
  }

  const select = (id) => {
    setSelectedId(id)
    const kind = items[id]?.kind
    if (tab === 'route') {
      // On the Route tab, clicking a place makes it the destination.
      if (kind && kind !== 'sensor') setRouteOptions((current) => ({ ...current, goal: id }))
      return
    }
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

  const available = Object.keys(LAYER_NAMES).filter((name) => name !== 'route' || route)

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
          route={layers.route ? route : null}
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
              {name === 'sandworm' && wormSource === 'saved' && ' (saved run)'}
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
        routing={{ options: routeOptions, onChange: setRouteOptions, route, error: routeError, connected }}
        sandworm={{ frame, source: wormSource, playing, onPlay: () => setPlaying(!playing) }}
      />
    </div>
  )
}
