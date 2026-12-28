import { useMemo, useRef, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { PerformanceMonitor } from '@react-three/drei'
import Atmosphere from './Atmosphere'
import CameraControls, { START_VIEW } from './CameraControls'
import Dust from './Dust'
import Effects from './Effects'
import RouteLayer from './RouteLayer'
import SandwormLayer from './SandwormLayer'
import Scenery from './Scenery'
import SensorLayer from './SensorLayer'
import StormLayer from './StormLayer'
import Terrain from './Terrain'
import { OBJECT_SIZE } from './Marker'
import { LabelOverlay, LabelTracker } from './Labels'
import SpiceLayer, { columnHeight } from './SpiceLayer'
import { Settlements, WaterLayer } from './WaterLayer'
import { lookFor } from './looks'
import { toWorld } from './terrainMath'

// Add ?quality=high to the address to keep all effects on, for example when recording.
const KEEP_QUALITY = new URLSearchParams(window.location.search).get('quality') === 'high'
const STRONG_SIGNAL = 0.45
const MAX_SENSOR_LABELS = 3

function buildLabels(data, layers, selectedId, readings, worm) {
  const make = (item, kind, height, text = item.name) => ({
    id: item.id,
    kind,
    text,
    position: toWorld(data, item.x, item.y, height),
  })
  // 25 sensor names would cover the map. Only the selected sensor and the ones with the
  // strongest signals are named, and only where there is room.
  const strongest = data.sensors
    .filter((s) => s.id !== selectedId && readings[s.id] > STRONG_SIGNAL)
    .sort((a, b) => readings[b.id] - readings[a.id])
    .slice(0, MAX_SENSOR_LABELS)
  const sensorLabels = [
    ...data.sensors.filter((s) => s.id === selectedId).map((s) => make(s, 'sensor minor', 4, s.id)),
    ...strongest.map((s) => ({ ...make(s, 'sensor minor', 4, s.id), optional: true })),
  ]
  return [
    ...data.settlements.map((s) => make(s, 'settlement', 2.4 * OBJECT_SIZE)),
    ...(layers.water ? data.facilities.map((f) => make(f, 'water', 2.7 * OBJECT_SIZE)) : []),
    ...(layers.spice
      ? data.zones.map((z) => make(z, 'spice', columnHeight(data, z) * OBJECT_SIZE + 1, `#${z.priority} ${z.name}`))
      : []),
    ...(layers.sensors ? sensorLabels : []),
    ...(worm ? [make({ ...worm, id: 'worm' }, 'danger', 3.6, 'Sandworm')] : []),
    ...(worm?.next ? [{ ...make({ ...worm.next, id: 'worm-next' }, 'danger minor', 0.3, 'Next'), optional: true }] : []),
  ]
}

export default function DesertScene({ data, layers, readings, worm, route, selected, onSelect, resetCount, danger, arrived, onArrive }) {
  const labelElements = useRef({})
  const [quality, setQuality] = useState(2)
  const look = lookFor(data.scenario)
  const selectedId = selected?.id
  const labels = useMemo(() => buildLabels(data, layers, selectedId, readings, worm), [data, layers, selectedId, readings, worm])
  // Only the selection moves the camera, not a change of scenario.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const target = useMemo(() => (selected ? toWorld(data, selected.x, selected.y) : null), [selectedId])

  return (
    <>
      <Canvas shadows="percentage" dpr={quality === 2 ? [1, 1.75] : 1} camera={{ position: START_VIEW, fov: 45, far: 500 }}>
        <Atmosphere look={look} storm={data.weather.storm} />
        <Terrain data={data} layers={layers} look={look} onClear={() => onSelect(null)} />
        <Dust data={data} />
        <Scenery data={data} />

        <Settlements data={data} selectedId={selectedId} onSelect={onSelect} />
        {layers.water && <WaterLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.spice && <SpiceLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.storm && <StormLayer data={data} />}
        {layers.sensors && <SensorLayer data={data} readings={readings} selectedId={selectedId} onSelect={onSelect} />}
        {worm && <SandwormLayer data={data} worm={worm} />}
        {route && <RouteLayer data={data} route={route} />}
        <LabelTracker labels={labels} elements={labelElements} selectedId={selectedId} />

        {quality > 0 && <Effects shimmer={look.shimmer} temperature={data.weather.temperature} danger={danger} />}
        {/* On a slow computer: first a less sharp picture, then no glow. */}
        {!KEEP_QUALITY && <PerformanceMonitor onDecline={() => setQuality((q) => Math.max(0, q - 1))} />}
        <CameraControls data={data} target={target} resetCount={resetCount} onArrive={onArrive} />
      </Canvas>
      <LabelOverlay labels={labels} elements={labelElements} selectedId={selectedId} hidden={!arrived} />
    </>
  )
}
