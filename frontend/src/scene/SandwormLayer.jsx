import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Line } from '@react-three/drei'
import * as THREE from 'three'
import { heightAt, toWorld } from './terrainMath'

const RISK_COLOR = { Low: '#f2d16b', Medium: '#ff9a3d', High: '#ff3b2f' }
const SEGMENTS = 9
const SPACING = 1 // distance between body segments, in cells

// A circle that follows the ground, so hills don't hide it.
function circlePoints(data, x, y, radius) {
  return Array.from({ length: 49 }, (_, i) => {
    const angle = (i / 48) * Math.PI * 2
    const gx = THREE.MathUtils.clamp(x + Math.cos(angle) * radius, 0, data.size - 1)
    const gy = THREE.MathUtils.clamp(y + Math.sin(angle) * radius, 0, data.size - 1)
    return toWorld(data, gx, gy, 0.35)
  })
}

// Segments that rise and sink through the sand. Between predictions the body glides
// smoothly, but it always moves towards the latest estimated position.
function Body({ data, worm }) {
  const parts = useRef([])
  const path = useRef(null)

  useFrame(({ clock }, delta) => {
    const far = path.current && Math.hypot(path.current[0].x - worm.x, path.current[0].y - worm.y) > 8
    if (!path.current || far) {
      // New event: lay the body out straight behind the head.
      const [dx, dy] = [Math.cos(worm.heading), Math.sin(worm.heading)]
      path.current = Array.from({ length: SEGMENTS }, (_, i) => ({ x: worm.x - dx * i * SPACING, y: worm.y - dy * i * SPACING }))
    }
    const body = path.current
    const step = 1 - Math.exp(-1.3 * Math.min(delta, 0.1))
    body[0].x += (worm.x - body[0].x) * step
    body[0].y += (worm.y - body[0].y) * step
    // Every segment follows the one in front of it.
    for (let i = 1; i < SEGMENTS; i++) {
      const dx = body[i].x - body[i - 1].x
      const dy = body[i].y - body[i - 1].y
      const distance = Math.hypot(dx, dy) || 1
      if (distance > SPACING) {
        body[i].x = body[i - 1].x + (dx / distance) * SPACING
        body[i].y = body[i - 1].y + (dy / distance) * SPACING
      }
    }
    const half = (data.size - 1) / 2
    parts.current.forEach((part, i) => {
      if (!part) return
      const rise = 0.15 + Math.sin(clock.elapsedTime * 1.6 - i * 0.8) * 0.4
      part.position.set(body[i].x - half, heightAt(data, body[i].x, body[i].y) + rise, body[i].y - half)
    })
  })

  return Array.from({ length: SEGMENTS }, (_, i) => (
    <mesh key={i} ref={(mesh) => (parts.current[i] = mesh)} castShadow scale={1.4 - i * 0.11}>
      <sphereGeometry args={[1, 20, 14]} />
      <meshStandardMaterial color={i % 2 ? '#6e4a37' : '#8b6047'} roughness={0.85} />
    </mesh>
  ))
}

// The grid cells that the backend marks as dangerous.
function DangerCells({ data, cells, color }) {
  const mesh = useRef()
  useEffect(() => {
    const place = new THREE.Object3D()
    place.rotation.x = -Math.PI / 2
    cells.forEach((c, i) => {
      place.position.set(...toWorld(data, c.x, c.y, 0.22))
      place.updateMatrix()
      mesh.current.setMatrixAt(i, place.matrix)
    })
    mesh.current.count = cells.length
    mesh.current.instanceMatrix.needsUpdate = true
  }, [data, cells])
  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, 400]} frustumCulled={false} raycast={() => null}>
      <planeGeometry args={[0.86, 0.86]} />
      <meshBasicMaterial color={color} transparent opacity={0.42} depthWrite={false} />
    </instancedMesh>
  )
}

export default function SandwormLayer({ data, worm }) {
  const color = RISK_COLOR[worm.risk] || RISK_COLOR.Medium
  const lines = useMemo(() => {
    const trail = [...worm.trail, worm].map((p) => toWorld(data, p.x, p.y, 0.45))
    return {
      trail: trail.length > 1 ? trail : null,
      next: worm.next && circlePoints(data, worm.next.x, worm.next.y, 1.3),
    }
  }, [data, worm])

  return (
    <group>
      <Body data={data} worm={worm} />
      <DangerCells data={data} cells={worm.cells.slice(0, 400)} color={color} />
      {lines.trail && <Line points={lines.trail} color="#fff3dc" lineWidth={3} />}
      {lines.next && <Line points={lines.next} color="#ffffff" lineWidth={4} />}
    </group>
  )
}
