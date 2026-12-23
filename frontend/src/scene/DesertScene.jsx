import { useEffect, useMemo, useRef } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import { Line, OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import Terrain from './Terrain'
import { LabelOverlay, LabelTracker } from './Labels'
import SpiceLayer, { columnHeight } from './SpiceLayer'
import { Settlements, WaterLayer } from './WaterLayer'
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

function Routes({ data }) {
  const lines = useMemo(
    () =>
      data.routes
        .filter((r) => r.path?.length > 1)
        .map((r) => ({ id: r.id, points: r.path.map(([x, y]) => toWorld(data, x, y, 0.35)) })),
    [data],
  )
  return lines.map((line) => <Line key={line.id} points={line.points} color="#fff3dc" lineWidth={4} />)
}

function buildLabels(data, layers) {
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
  ]
}

export default function DesertScene({ data, layers, selected, onSelect }) {
  const controls = useRef()
  const labelElements = useRef({})
  const labels = useMemo(() => buildLabels(data, layers), [data, layers])
  const selectedId = selected?.id
  const target = useMemo(() => (selected ? toWorld(data, selected.x, selected.y) : null), [data, selected])

  return (
    <>
      <Canvas shadows="percentage" dpr={[1, 2]} camera={{ position: [27, 27, 36], fov: 45 }}>
        <color attach="background" args={['#e8b98a']} />
        <fog attach="fog" args={['#e8b98a', 60, 125]} />
        <hemisphereLight args={['#ffe3c2', '#8a4a2c', 1.3]} />
        <directionalLight
          position={[-28, 26, -12]}
          intensity={3}
          color="#ffe0b0"
          castShadow
          shadow-mapSize={[2048, 2048]}
          shadow-bias={-0.0008}
          shadow-normalBias={0.05}
        >
          <orthographicCamera attach="shadow-camera" args={[-38, 38, 38, -38, 1, 100]} />
        </directionalLight>

        <Terrain data={data} layers={layers} onClear={() => onSelect(null)} />
        {/* Endless sand around the map */}
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.6, 0]}>
          <planeGeometry args={[400, 400]} />
          <meshStandardMaterial color="#c98048" roughness={1} />
        </mesh>

        <Settlements data={data} selectedId={selectedId} onSelect={onSelect} />
        {layers.water && <WaterLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.spice && <SpiceLayer data={data} selectedId={selectedId} onSelect={onSelect} />}
        {layers.routes && <Routes data={data} />}
        <LabelTracker labels={labels} elements={labelElements} />

        <OrbitControls ref={controls} makeDefault enableDamping minDistance={10} maxDistance={75} maxPolarAngle={1.4} />
        <CameraFocus controls={controls} target={target} />
      </Canvas>
      <LabelOverlay labels={labels} elements={labelElements} selectedId={selectedId} />
    </>
  )
}
