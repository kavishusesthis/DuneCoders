import { useMemo } from 'react'
import { Line } from '@react-three/drei'
import { toWorld } from './terrainMath'

// A* routes. The first is the chosen one, the others are shown thinner as alternatives.
export default function RouteLayer({ data }) {
  const routes = useMemo(
    () =>
      data.routes.map((r) => ({
        id: r.id,
        points: r.path.map((p) => toWorld(data, p.x, p.y, 0.5)),
        blocked: r.blocked.map((p) => toWorld(data, p.x, p.y, 0.25)),
      })),
    [data],
  )
  return routes.map((r, i) => (
    <group key={r.id}>
      <Line points={r.points} color={i === 0 ? '#3d6bff' : '#a9bcff'} lineWidth={i === 0 ? 6 : 3} />
      {[r.points[0], r.points.at(-1)].map((p, end) => (
        <mesh key={end} position={p}>
          <sphereGeometry args={[0.45, 16, 12]} />
          <meshBasicMaterial color={end === 0 ? '#ffffff' : '#3d6bff'} />
        </mesh>
      ))}
      {r.blocked.map((p, n) => (
        <mesh key={n} position={p} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.9, 0.9]} />
          <meshBasicMaterial color="#5a1410" transparent opacity={0.75} />
        </mesh>
      ))}
    </group>
  ))
}
