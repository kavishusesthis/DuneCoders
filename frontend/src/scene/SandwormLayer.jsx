import { useEffect, useMemo, useRef } from 'react'
import { Line } from '@react-three/drei'
import * as THREE from 'three'
import SandwormBody from './SandwormBody'
import { toWorld } from './terrainMath'

const RISK_COLOR = { Low: '#f2d16b', Medium: '#ff9a3d', High: '#ff3b2f' }

// A circle that follows the ground, so hills don't hide it.
function circlePoints(data, x, y, radius) {
  return Array.from({ length: 49 }, (_, i) => {
    const angle = (i / 48) * Math.PI * 2
    const gx = THREE.MathUtils.clamp(x + Math.cos(angle) * radius, 0, data.size - 1)
    const gy = THREE.MathUtils.clamp(y + Math.sin(angle) * radius, 0, data.size - 1)
    return toWorld(data, gx, gy, 0.35)
  })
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
      <SandwormBody data={data} worm={worm} />
      <DangerCells data={data} cells={worm.cells.slice(0, 400)} color={color} />
      {lines.trail && <Line points={lines.trail} color="#fff3dc" lineWidth={3} />}
      {lines.next && <Line points={lines.next} color="#ffffff" lineWidth={4} />}
    </group>
  )
}
