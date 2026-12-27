import { useMemo } from 'react'
import * as THREE from 'three'
import { toWorld } from './terrainMath'
import { windVector } from './stormField'

const arrow = new THREE.Shape()
arrow.moveTo(-1, -0.16)
arrow.lineTo(0.3, -0.16)
arrow.lineTo(0.3, -0.5)
arrow.lineTo(1.1, 0)
arrow.lineTo(0.3, 0.5)
arrow.lineTo(0.3, 0.16)
arrow.lineTo(-1, 0.16)
arrow.closePath()

// One arrow for each place, pointing the way the wind blows. Longer means faster.
export default function StormLayer({ data }) {
  const arrows = useMemo(
    () =>
      [...data.settlements, ...data.zones]
        .filter((p) => p.weather)
        .map((p) => {
          const [x, z] = windVector(p.weather.windDirection)
          return {
            id: p.id,
            position: toWorld(data, Math.min(data.size - 3, p.x + 2.8), p.y, 1.6),
            turn: Math.atan2(-z, x),
            length: 0.9 + Math.min(1.6, p.weather.windKmh / 40),
          }
        }),
    [data],
  )
  return arrows.map((a) => (
    <group key={a.id} position={a.position} rotation={[0, a.turn, 0]}>
      <mesh rotation={[-Math.PI / 2, 0, 0]} scale={[a.length, 1.3, 1]}>
        <shapeGeometry args={[arrow]} />
        <meshBasicMaterial color="#ffffff" side={THREE.DoubleSide} fog={false} />
      </mesh>
    </group>
  ))
}
