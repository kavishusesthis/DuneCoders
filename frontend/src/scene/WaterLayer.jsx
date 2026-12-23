import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Line } from '@react-three/drei'
import * as THREE from 'three'
import Marker from './Marker'
import { toWorld } from './terrainMath'

// Domed buildings. Bigger population or demand means a bigger settlement.
function Settlement({ settlement, maxDemand }) {
  const scale = 0.75 + 0.5 * (settlement.water_demand / maxDemand)
  const buildings = [
    [0, 0, 1],
    [1.05, 0.35, 0.6],
    [-0.75, 0.8, 0.55],
    [-0.45, -0.95, 0.5],
  ]
  return (
    <group scale={scale}>
      {buildings.map(([x, z, size], i) => (
        <group key={i} position={[x, 0, z]} scale={size}>
          <mesh castShadow position={[0, 0.1, 0]}>
            <cylinderGeometry args={[0.72, 0.8, 1.2, 20]} />
            <meshStandardMaterial color="#e9d3ae" roughness={0.8} />
          </mesh>
          <mesh castShadow position={[0, 0.7, 0]}>
            <sphereGeometry args={[0.72, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2]} />
            <meshStandardMaterial color="#f6e6c8" roughness={0.6} />
          </mesh>
        </group>
      ))}
    </group>
  )
}

// A tank whose blue level shows how full it is.
function Facility({ facility }) {
  const fill = THREE.MathUtils.clamp(facility.reserve / (facility.capacity || 1), 0.05, 1)
  return (
    <group>
      <mesh position={[0, fill, 0]}>
        <cylinderGeometry args={[0.85, 0.85, 2 * fill, 28]} />
        <meshStandardMaterial color="#35b6d6" emissive="#1787a8" emissiveIntensity={0.7} />
      </mesh>
      <mesh position={[0, 1, 0]}>
        <cylinderGeometry args={[1, 1, 2, 28, 1, true]} />
        <meshStandardMaterial color="#d8f4fa" transparent opacity={0.28} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      {[0, 2].map((y) => (
        <mesh key={y} position={[0, y, 0]} rotation={[Math.PI / 2, 0, 0]}>
          <torusGeometry args={[1, 0.08, 8, 32]} />
          <meshStandardMaterial color="#4b4a4c" metalness={0.5} roughness={0.5} />
        </mesh>
      ))}
    </group>
  )
}

// Curved pipeline with drops moving from the facility to the settlement.
function WaterFlow({ from, to }) {
  const drops = useRef([])
  const curve = useMemo(() => {
    const start = new THREE.Vector3(...from)
    const end = new THREE.Vector3(...to)
    const middle = start.clone().lerp(end, 0.5)
    middle.y = Math.max(start.y, end.y) + 2 + start.distanceTo(end) * 0.15
    return new THREE.QuadraticBezierCurve3(start, middle, end)
  }, [from, to])
  const points = useMemo(() => curve.getPoints(32), [curve])

  useFrame(({ clock }) => {
    drops.current.forEach((drop, i) => {
      if (drop) curve.getPoint((clock.elapsedTime * 0.18 + i / 4) % 1, drop.position)
    })
  })

  return (
    <group>
      <Line points={points} color="#8be3f5" lineWidth={2} transparent opacity={0.65} />
      {[0, 1, 2, 3].map((i) => (
        <mesh key={i} ref={(mesh) => (drops.current[i] = mesh)}>
          <sphereGeometry args={[0.2, 12, 12]} />
          <meshBasicMaterial color="#d6f8ff" />
        </mesh>
      ))}
    </group>
  )
}

// If the backend doesn't say which facility serves a settlement, use the nearest.
function facilityFor(settlement, facilities) {
  const named = facilities.find((f) => f.id === settlement.facility_id)
  if (named) return named
  const distance = (f) => Math.hypot(f.x - settlement.x, f.y - settlement.y)
  return [...facilities].sort((a, b) => distance(a) - distance(b))[0]
}

export function Settlements({ data, selectedId, onSelect }) {
  const maxDemand = Math.max(1, ...data.settlements.map((s) => s.water_demand))
  return data.settlements.map((s) => (
    <Marker
      key={s.id}
      position={toWorld(data, s.x, s.y)}
      selected={selectedId === s.id}
      onSelect={() => onSelect(s.id)}
    >
      <Settlement settlement={s} maxDemand={maxDemand} />
    </Marker>
  ))
}

export function WaterLayer({ data, selectedId, onSelect }) {
  const flows = useMemo(
    () =>
      data.settlements.flatMap((s) => {
        const facility = facilityFor(s, data.facilities)
        if (!facility) return []
        return [{ id: s.id, from: toWorld(data, facility.x, facility.y, 2), to: toWorld(data, s.x, s.y, 1) }]
      }),
    [data],
  )
  return (
    <group>
      {data.facilities.map((f) => (
        <Marker
          key={f.id}
          position={toWorld(data, f.x, f.y)}
          selected={selectedId === f.id}
          onSelect={() => onSelect(f.id)}
        >
          <Facility facility={f} />
        </Marker>
      ))}
      {flows.map((flow) => (
        <WaterFlow key={flow.id} from={flow.from} to={flow.to} />
      ))}
    </group>
  )
}
