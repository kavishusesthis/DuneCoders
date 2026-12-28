import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { Line } from '@react-three/drei'
import * as THREE from 'three'
import { glow } from './glow'
import { toWorld } from './terrainMath'

const MAX_CELLS = 2500
const CONVOY_SPEED = 5 // cells per second. Only for show.

// Cells that the route planner avoids because they are too dangerous.
function AvoidedCells({ data, cells }) {
  const mesh = useRef()
  useEffect(() => {
    const place = new THREE.Object3D()
    place.rotation.x = -Math.PI / 2
    const shown = cells.slice(0, MAX_CELLS)
    shown.forEach((c, i) => {
      place.position.set(...toWorld(data, c.x, c.y, 0.3))
      place.updateMatrix()
      mesh.current.setMatrixAt(i, place.matrix)
    })
    mesh.current.count = shown.length
    mesh.current.instanceMatrix.needsUpdate = true
  }, [data, cells])
  return (
    <instancedMesh ref={mesh} args={[undefined, undefined, MAX_CELLS]} frustumCulled={false} raycast={() => null}>
      <planeGeometry args={[0.86, 0.86]} />
      <meshBasicMaterial color="#ff8a1f" transparent opacity={0.38} depthWrite={false} />
    </instancedMesh>
  )
}

// A light that travels along the route, to show its direction.
function Convoy({ points }) {
  const light = useRef()
  const travelled = useRef(0)
  useFrame((_, delta) => {
    const last = points.length - 1
    travelled.current = (travelled.current + Math.min(delta, 0.1) * CONVOY_SPEED) % (last + 3)
    const at = Math.min(last, travelled.current)
    const i = Math.min(last - 1, Math.floor(at))
    light.current.position.lerpVectors(points[i], points[i + 1], at - i)
  })
  return (
    <mesh ref={light}>
      <sphereGeometry args={[0.5, 16, 12]} />
      <meshBasicMaterial color={glow('#8fb6ff', 2.4)} />
    </mesh>
  )
}

export default function RouteLayer({ data, route }) {
  const lines = useMemo(() => {
    const line = (cells, lift) => cells.map((p) => new THREE.Vector3(...toWorld(data, p.x, p.y, lift)))
    return { path: line(route.path, 0.7), shortest: line(route.shortest, 0.55) }
  }, [data, route])

  return (
    <group>
      <AvoidedCells data={data} cells={route.avoided} />
      {lines.shortest.length > 1 && (
        <Line points={lines.shortest} color="#fff3dc" lineWidth={2.5} dashed dashSize={0.7} gapSize={0.5} />
      )}
      <Line points={lines.path} color="#2f62ff" lineWidth={7} />
      <Convoy points={lines.path} />
    </group>
  )
}
