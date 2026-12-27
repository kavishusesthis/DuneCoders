import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { HEIGHT, heightAt } from './terrainMath'

const DETAIL = 4 // triangles per grid cell, along each side

const SAND_LOW = new THREE.Color('#b96a35')
const SAND_HIGH = new THREE.Color('#eab873')
const ROCK = new THREE.Color('#7a4a38')
const WATER_TINT = new THREE.Color('#2f8fa8')
const SPICE_TINT = new THREE.Color('#ff5a1f')

// How strongly a point is tinted by the nearest marker (0 to 1).
function influence(items, gx, gy, radius) {
  let strongest = 0
  for (const item of items) {
    const distance = Math.hypot(item.x - gx, item.y - gy)
    strongest = Math.max(strongest, 1 - distance / radius)
  }
  return Math.max(0, strongest)
}

export default function Terrain({ data, layers, onClear }) {
  // The shape only changes when new data arrives.
  const geometry = useMemo(() => {
    const segments = (data.size - 1) * DETAIL
    const geo = new THREE.PlaneGeometry(data.size - 1, data.size - 1, segments, segments)
    geo.rotateX(-Math.PI / 2)
    const position = geo.attributes.position
    const half = (data.size - 1) / 2
    for (let i = 0; i < position.count; i++) {
      position.setY(i, heightAt(data, position.getX(i) + half, position.getZ(i) + half))
    }
    geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(position.count * 3), 3))
    geo.computeVertexNormals()
    return geo
  }, [data])

  useEffect(() => () => geometry.dispose(), [geometry])

  // The colours change when a layer is switched on or off.
  useEffect(() => {
    const position = geometry.attributes.position
    const colors = geometry.attributes.color
    const half = (data.size - 1) / 2
    const color = new THREE.Color()
    for (let i = 0; i < position.count; i++) {
      const gx = position.getX(i) + half
      const gy = position.getZ(i) + half
      const level = position.getY(i) / HEIGHT
      const ripple = Math.sin(gx * 5 + Math.sin(gy * 0.9) * 2) * 0.05
      color.lerpColors(SAND_LOW, SAND_HIGH, THREE.MathUtils.clamp(level * 1.3 + ripple, 0, 1))
      color.lerp(ROCK, THREE.MathUtils.smoothstep(level, 0.72, 0.95))
      if (layers.water) color.lerp(WATER_TINT, influence(data.settlements, gx, gy, 6) * 0.7)
      if (layers.spice) color.lerp(SPICE_TINT, influence(data.zones, gx, gy, 6) * 0.8)
      colors.setXYZ(i, color.r, color.g, color.b)
    }
    colors.needsUpdate = true
  }, [geometry, data, layers.water, layers.spice])

  return (
    <mesh geometry={geometry} receiveShadow castShadow onClick={(e) => e.delta < 4 && onClear()}>
      <meshStandardMaterial vertexColors roughness={0.95} side={THREE.DoubleSide} />
    </mesh>
  )
}
