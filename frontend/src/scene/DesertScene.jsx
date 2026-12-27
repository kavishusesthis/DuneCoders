import { useEffect, useMemo, useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import Atmosphere from './Atmosphere'
import Dust from './Dust'
import HeatShimmer from './HeatShimmer'
import RouteLayer from './RouteLayer'
import SandwormLayer from './SandwormLayer'
import SensorLayer from './SensorLayer'
import StormLayer from './StormLayer'
import Terrain from './Terrain'
import { LabelOverlay, LabelTracker } from './Labels'
import SpiceLayer, { columnHeight } from './SpiceLayer'
import { Settlements, WaterLayer } from './WaterLayer'
import { lookFor } from './looks'
import { toWorld } from './terrainMath'

// Moves the camera smoothly to whatever was selected.
function CameraFocus({ controls, target }) {
  const moving = useRef(false)
  const goal = useMemo(() => new THREE.Vector3(), [])
  const step = useMemo(() => new THREE.Vector3(), [])

  useEffect(() => {
    if (!target) return
    goal.set(...target)
    moving.current = true
  }, [target, goal])

  // Stop as soon as the user takes over.
  useEffect(() => {
    const current = controls.current
    const stop = () => (moving.current = false)
    current?.addEventListener('start', stop)
    return () => current?.removeEventListener('start', stop)
  }, [controls])

  useFrame(({ camera }, delta) => {
    const current = controls.current
    if (!moving.current || !current) return
    step.copy(goal).sub(current.target)
    if (step.length() < 0.05) {
      moving.current = false
      return
    }
    step.multiplyScalar(1 - Math.exp(-4 * delta))
    current.target.add(step)
    camera.position.add(step)
    current.update()
  })
  return null
}

function buildLabels(data, layers, selectedId) {
  const make = (item, kind, height, text = item.name) => ({
    id: item.id,
    kind,
    text,
    position: toWorld(data, item.x, item.y, height),
  })
  return [
    ...data.settlements.map((s) => make(s, 'settlement', 3)),
    ...(layers.water ? data.facilities.map((f) => make(f, 'water', 3.2)) : []),
    ...(layers.spice
      ? data.zones.map((z) => make(z, 'spice', columnHeight(data, z) + 1, `#${z.priority} ${z.name}`))
      : []),
    // 25 sensor names would cover the map, so only active ones are labelled.
    ...(layers.sensors ? data.sensors.filter((s) => s.id === selectedId || s.reading > 0.4).map((s) => make(s, 'sensor', 4, s.id)) : []),
    ...(layers.sandworm && data.sandworm
      ? [
          make({ ...data.sandworm, id: 'worm' }, 'danger', 4, 'Sandworm'),
          ...(data.sandworm.next ? [make({ ...data.sandworm.next, id: 'worm-next' }, 'danger', 0.4, 'Predicted next')] : []),
        ]
      : []),
  ]
}

export default function DesertScene({ data, layers, selected, onSelect }) {
  const controls = useRef()
  const labelElements = useRef({})
  const look = lookFor(data.scenario)
  const selectedId = selected?.id
  const labels = useMemo(() => buildLabels(data, layers, selectedId), [data, layers, selectedId])
  // Only the selection moves the camera, not a change of scenario.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const target = useMemo(() => (selected ? toWorld(data, selected.x, selected.y) : null), [selectedId])

  return (
    <>
      <Canvas shadows="percentage" dpr={[1, 2]} camera={{ position: [16, 36, 46], fov: 45 }}>
        <Atmosphere look={look} storm={data.weather.storm} />
        <Terrain data={data} layers={layers} look={look} onClear={() => onSelect(null)} />
        <Dust data={data} />
        {look.shimmer > 0 && <HeatShimmer temperature={data.weather.temperature} />}

        <Settlements data={data} selectedId={selectedId} onSelect={onSelect} />
        {layers.water && <WaterLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.spice && <SpiceLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.storm && <StormLayer data={data} />}
        {layers.sensors && <SensorLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.sandworm && data.sandworm && <SandwormLayer data={data} />}
        {layers.routes && <RouteLayer data={data} />}
        <LabelTracker labels={labels} elements={labelElements} />

        <OrbitControls ref={controls} makeDefault enableDamping minDistance={10} maxDistance={75} maxPolarAngle={1.4} />
        <CameraFocus controls={controls} target={target} />
      </Canvas>
      <LabelOverlay labels={labels} elements={labelElements} selectedId={selectedId} />
    </>
  )
}
