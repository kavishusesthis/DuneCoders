import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { DOT, glow } from './glow'
import Marker from './Marker'
import { toWorld } from './terrainMath'

const GRAINS = 60
const COLUMN = glow('#ff5f14', 1.15)
const SPARKS = glow('#ffd9a0', 1.8)

export function columnHeight(data, zone) {
  const maxYield = Math.max(1, ...data.zones.map((z) => z.predictedYield))
  return 1.5 + 4 * (zone.predictedYield / maxYield)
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
        <meshBasicMaterial color={COLUMN} transparent opacity={0.42} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
      <mesh position={[0, 0.2, 0]} scale={[1, 0.45, 1]}>
        <sphereGeometry args={[1.1, 24, 12]} />
        <meshStandardMaterial color="#ff8a35" emissive="#f04d00" emissiveIntensity={1.5} />
      </mesh>
      <points ref={grains}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        </bufferGeometry>
        <pointsMaterial map={DOT} transparent depthWrite={false} color={SPARKS} size={0.24} />
      </points>
    </group>
  )
}

const LIGHT = { running: glow('#7dff8a', 2), slowed: glow('#ffb52e', 2.4), idle: '#8d8a86' }

// The harvester's drum turns faster when the equipment is more efficient,
// and slows down when a storm limits the zone.
function Harvester({ zone }) {
  const drum = useRef()
  const light = useRef()
  const state = zone.quota === 0 ? 'idle' : zone.status === 'throttled_by_storm' ? 'slowed' : 'running'
  const speed = state === 'idle' ? 0 : (state === 'slowed' ? 1.2 : 6) * zone.efficiency ** 2

  useFrame(({ clock }, delta) => {
    drum.current.rotation.x += Math.min(delta, 0.1) * speed
    light.current.visible = state === 'idle' || clock.elapsedTime % 1 < 0.6
  })

  return (
    <group position={[1.7, 0.35, 1.3]} rotation={[0, -0.6, 0]}>
      <mesh castShadow position={[0, 0.45, 0]}>
        <boxGeometry args={[1.1, 0.7, 1.7]} />
        <meshStandardMaterial color="#5d564f" roughness={0.7} />
      </mesh>
      <mesh castShadow position={[0, 0.95, -0.45]}>
        <boxGeometry args={[0.7, 0.4, 0.6]} />
        <meshStandardMaterial color="#d8a13a" roughness={0.6} />
      </mesh>
      {[-0.65, 0.65].map((x) => (
        <mesh key={x} castShadow position={[x, 0.15, 0]}>
          <boxGeometry args={[0.28, 0.45, 1.9]} />
          <meshStandardMaterial color="#2e2a27" />
        </mesh>
      ))}
      <group ref={drum} position={[0, 0.25, 1.15]}>
        {[0, 1, 2].map((i) => (
          <mesh key={i} rotation={[(i * Math.PI) / 3, 0, 0]}>
            <boxGeometry args={[1.3, 0.16, 0.8]} />
            <meshStandardMaterial color="#a8a29a" metalness={0.5} roughness={0.4} />
          </mesh>
        ))}
      </group>
      <mesh ref={light} position={[0, 1.3, -0.45]}>
        <sphereGeometry args={[0.16, 12, 10]} />
        <meshBasicMaterial color={LIGHT[state]} />
      </mesh>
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
        <Harvester zone={z} />
      </Marker>
    )
  })
}
