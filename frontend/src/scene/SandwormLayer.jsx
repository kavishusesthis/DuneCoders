import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Line } from '@react-three/drei'
import * as THREE from 'three'
import { heightAt, toWorld } from './terrainMath'

const RISK_COLOR = { Low: '#f2d16b', Medium: '#ff9a3d', High: '#ff3b2f' }

// A circle that follows the ground, so hills don't hide it.
function circlePoints(data, x, y, radius) {
  return Array.from({ length: 65 }, (_, i) => {
    const angle = (i / 64) * Math.PI * 2
    const gx = THREE.MathUtils.clamp(x + Math.cos(angle) * radius, 0, data.size - 1)
    const gy = THREE.MathUtils.clamp(y + Math.sin(angle) * radius, 0, data.size - 1)
    return toWorld(data, gx, gy, 0.3)
  })
}

// Segments that rise and sink through the sand, with the head pointing the way it moves.
function Body({ data, worm }) {
  const parts = useRef([])
  const half = (data.size - 1) / 2
  const angle = worm.heading ?? 0
  useFrame(({ clock }) => {
    parts.current.forEach((part, i) => {
      if (!part) return
      const gx = worm.x - Math.cos(angle) * i * 0.75
      const gy = worm.y - Math.sin(angle) * i * 0.75 + Math.sin(clock.elapsedTime * 1.6 - i * 0.7) * 0.25
      const rise = 0.1 + Math.sin(clock.elapsedTime * 1.6 - i * 0.8) * 0.4
      part.position.set(gx - half, heightAt(data, gx, gy) + rise, gy - half)
    })
  })
  return Array.from({ length: 9 }, (_, i) => (
    <mesh key={i} ref={(mesh) => (parts.current[i] = mesh)} castShadow scale={1.05 - i * 0.085}>
      <sphereGeometry args={[1, 20, 14]} />
      <meshStandardMaterial color={i % 2 ? '#6e4a37' : '#8b6047'} roughness={0.85} />
    </mesh>
  ))
}

export default function SandwormLayer({ data }) {
  const worm = data.sandworm
  const color = RISK_COLOR[worm.risk] || RISK_COLOR.Medium
  const lines = useMemo(() => {
    const trail = [...worm.trail, worm].map((p) => toWorld(data, p.x, p.y, 0.4))
    return {
      trail: trail.length > 1 ? trail : null,
      danger: circlePoints(data, worm.x, worm.y, worm.dangerRadius),
      next: worm.next && circlePoints(data, worm.next.x, worm.next.y, 1.4),
      path: worm.next && [toWorld(data, worm.x, worm.y, 1), toWorld(data, worm.next.x, worm.next.y, 1)],
    }
  }, [data, worm])

  return (
    <group>
      <Body data={data} worm={worm} />
      <Line points={lines.danger} color={color} lineWidth={4} />
      {lines.trail && <Line points={lines.trail} color="#fff3dc" lineWidth={3} />}
      {lines.next && <Line points={lines.next} color={color} lineWidth={3} />}
      {lines.path && <Line points={lines.path} color={color} lineWidth={3} dashed dashSize={0.6} gapSize={0.4} />}
    </group>
  )
}
