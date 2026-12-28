import { useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import Marker from './Marker'
import { toWorld } from './terrainMath'

const ACTIVE = 0.15 // readings below this are background noise

// Rings that spread out from a sensor. A stronger reading makes them wider and brighter.
function Waves({ reading }) {
  const rings = useRef([])
  useFrame(({ clock }) => {
    rings.current.forEach((ring, i) => {
      if (!ring) return
      const t = (clock.elapsedTime * 0.5 + i / 3) % 1
      ring.scale.setScalar(0.4 + t * (1.5 + reading * 4))
      ring.material.opacity = (1 - t) * (0.35 + 0.65 * reading)
    })
  })
  return [0, 1, 2].map((i) => (
    <mesh key={i} ref={(mesh) => (rings.current[i] = mesh)} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.7, 0]}>
      <ringGeometry args={[0.88, 1, 40]} />
      <meshBasicMaterial color="#b8f36b" transparent depthWrite={false} side={THREE.DoubleSide} />
    </mesh>
  ))
}

export default function SensorLayer({ data, readings, selectedId, onSelect }) {
  return data.sensors.map((s) => (
    <group key={s.id}>
      <Marker size={1.1} position={toWorld(data, s.x, s.y)} selected={selectedId === s.id} onSelect={() => onSelect(s.id)}>
        <mesh position={[0, 1.4, 0]}>
          <cylinderGeometry args={[0.07, 0.1, 2.8, 8]} />
          <meshStandardMaterial color="#3b3f36" />
        </mesh>
        <mesh position={[0, 2.95, 0]}>
          <octahedronGeometry args={[0.34]} />
          <meshStandardMaterial color="#b8f36b" emissive="#6fae1f" emissiveIntensity={3.5} />
        </mesh>
      </Marker>
      {readings[s.id] > ACTIVE && (
        <group position={toWorld(data, s.x, s.y)}>
          <Waves reading={readings[s.id]} />
        </group>
      )}
    </group>
  ))
}
