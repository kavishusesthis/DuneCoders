import { useLayoutEffect, useMemo, useRef } from 'react'
import * as THREE from 'three'
import { seededRandom } from './random'
import { groundHeight } from './terrainMath'

// Rounded boulder or cliff with an uneven surface.
function rockGeometry(seed, detail) {
  const random = seededRandom(seed)
  const bumps = Array.from({ length: 5 }, () => [random() * 4 - 2, random() * 4 - 2, random() * 4 - 2, random() * 6])
  const geometry = new THREE.IcosahedronGeometry(1, detail)
  const position = geometry.attributes.position
  const point = new THREE.Vector3()
  for (let i = 0; i < position.count; i++) {
    point.fromBufferAttribute(position, i)
    const uneven = bumps.reduce((sum, [a, b, c, d]) => sum + Math.sin(point.x * a + point.y * b + point.z * c + d), 0)
    point.multiplyScalar(1 + uneven * 0.075)
    position.setXYZ(i, point.x, point.y, point.z)
  }
  geometry.computeVertexNormals()
  return geometry
}

function Rocks({ geometry, items, color }) {
  const mesh = useRef()
  useLayoutEffect(() => {
    const place = new THREE.Object3D()
    items.forEach((item, i) => {
      place.position.set(...item.position)
      place.rotation.set(0, item.turn, 0)
      place.scale.set(...item.scale)
      place.updateMatrix()
      mesh.current.setMatrixAt(i, place.matrix)
    })
    mesh.current.instanceMatrix.needsUpdate = true
  }, [items])
  return (
    <instancedMesh
      ref={mesh}
      args={[geometry, undefined, items.length]}
      castShadow
      receiveShadow
      frustumCulled={false}
      raycast={() => null}
    >
      <meshStandardMaterial color={color} roughness={0.95} flatShading />
    </instancedMesh>
  )
}

// Rocks and cliffs. Decoration only: they are not in the grid data and don't affect any model.
export default function Scenery({ data }) {
  const shapes = useMemo(() => ({ boulder: rockGeometry(11, 1), cliff: rockGeometry(23, 2) }), [])

  const { boulders, cliffs } = useMemo(() => {
    const random = seededRandom(77)
    const half = (data.size - 1) / 2
    const places = [...data.settlements, ...data.zones, ...data.facilities, ...data.sensors]
    const ground = (x, z) => groundHeight(data, x + half, z + half)

    const boulders = []
    for (let tries = 0; tries < 900 && boulders.length < 130; tries++) {
      const x = (random() - 0.5) * 150
      const z = (random() - 0.5) * 150
      const onMap = Math.abs(x) < half && Math.abs(z) < half
      // Keep the map itself clear: only a few small rocks, away from every place.
      const crowded = places.some((p) => Math.hypot(p.x - half - x, p.y - half - z) < 5)
      if (onMap && (crowded || random() < 0.35)) continue
      const size = onMap ? 0.25 + random() * 0.45 : 0.4 + random() ** 2 * 2.2
      boulders.push({
        position: [x, ground(x, z) + size * 0.15, z],
        turn: random() * 6.3,
        scale: [size, size * (0.5 + random() * 0.4), size * (0.7 + random() * 0.5)],
      })
    }

    const cliffs = Array.from({ length: 16 }, (_, i) => {
      const angle = (i / 16) * Math.PI * 2 + random() * 0.3
      // Further away on the side where the opening shot flies past
      const nearCamera = angle > 5.8 || angle < 2.1
      const distance = (nearCamera ? 100 : 58) + random() * 45
      const [x, z] = [Math.cos(angle) * distance, Math.sin(angle) * distance]
      const width = 5 + random() * 8
      return {
        position: [x, ground(x, z) - 1, z],
        turn: random() * 6.3,
        scale: [width, 4 + random() * 7, width * (0.5 + random() * 0.4)],
      }
    })
    return { boulders, cliffs }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.elevation, data.size])

  return (
    <>
      <Rocks geometry={shapes.boulder} items={boulders} color="#8a5640" />
      <Rocks geometry={shapes.cliff} items={cliffs} color="#935a42" />
    </>
  )
}
