import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import Marker from './Marker'
import { toWorld } from './terrainMath'

const GRAINS = 60

export function columnHeight(data, zone) {
  const maxYield = Math.max(1, ...data.zones.map((z) => z.predicted_yield))
  return 1.5 + 4 * (zone.predicted_yield / maxYield)
}

// A glowing column. Taller means a higher predicted yield.
function SpiceColumn({ height }) {
  const grains = useRef()
  const positions = useMemo(() => {
    const array = new Float32Array(GRAINS * 3)
    for (let i = 0; i < GRAINS; i++) {
      const angle = i * 2.4
      const radius = 0.4 + (i % 7) * 0.2
      array.set([Math.cos(angle) * radius, (i / GRAINS) * height, Math.sin(angle) * radius], i * 3)
    }
    return array
  }, [height])

  useFrame((_, delta) => {
    if (grains.current) grains.current.rotation.y += Math.min(delta, 0.1) * 0.6
  })

  return (
    <group>
      <mesh position={[0, height / 2, 0]}>
        <cylinderGeometry args={[0.28, 0.75, height, 20, 1, true]} />
        <meshBasicMaterial color="#ff7a2b" transparent opacity={0.6} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
      <mesh position={[0, 0.2, 0]} scale={[1, 0.45, 1]}>
        <sphereGeometry args={[1.1, 24, 12]} />
        <meshStandardMaterial color="#ff8a35" emissive="#f04d00" emissiveIntensity={0.9} />
      </mesh>
      <points ref={grains}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        </bufferGeometry>
        <pointsMaterial color="#ffd9a0" size={0.16} />
      </points>
    </group>
  )
}

export default function SpiceLayer({ data, selectedId, onSelect }) {
  return data.zones.map((z) => {
    const height = columnHeight(data, z)
    return (
      <Marker
        key={z.id}
        position={toWorld(data, z.x, z.y)}
        selected={selectedId === z.id}
        onSelect={() => onSelect(z.id)}
      >
        <SpiceColumn height={height} />
      </Marker>
    )
  })
}
