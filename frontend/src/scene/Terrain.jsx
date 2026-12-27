import { useEffect, useMemo } from 'react'
import * as THREE from 'three'
import { HEIGHT, heightAt } from './terrainMath'
import { stormAt } from './stormField'

const DETAIL = 4 // triangles per grid cell, along each side

const ROCK = new THREE.Color('#7a4a38')
const WATER_TINT = new THREE.Color('#2f8fa8')
const SPICE_TINT = new THREE.Color('#ff5a1f')

// Storm map colours, for low, medium and high intensity
const STORM_COLORS = ['#3f8f6b', '#f0c445', '#d3321d'].map((c) => new THREE.Color(c))

function stormColor(color, storm) {
  if (storm < 0.5) color.lerpColors(STORM_COLORS[0], STORM_COLORS[1], storm * 2)
  else color.lerpColors(STORM_COLORS[1], STORM_COLORS[2], Math.min(1, (storm - 0.5) * 2.5))
}

// Adds dried, cracked ground to the normal sand material.
const CRACKS = `
  uniform float uCracks;
  varying vec2 vGround;
  vec2 cellPoint(vec2 p) {
    return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453);
  }
  float crackDistance(vec2 p) {
    vec2 cell = floor(p), f = fract(p);
    float first = 8.0, second = 8.0;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) {
      vec2 offset = vec2(float(x), float(y));
      float d = length(offset + cellPoint(cell + offset) - f);
      if (d < first) { second = first; first = d; } else if (d < second) second = d;
    }
    return second - first;
  }
`

// How strongly a point is tinted by the nearest marker (0 to 1).
function influence(items, gx, gy, radius) {
  let strongest = 0
  for (const item of items) {
    const distance = Math.hypot(item.x - gx, item.y - gy)
    strongest = Math.max(strongest, 1 - distance / radius)
  }
  return Math.max(0, strongest)
}

export default function Terrain({ data, layers, look, onClear }) {
  const cracks = useMemo(() => ({ value: 0 }), [])
  useEffect(() => {
    cracks.value = look.cracks
  }, [cracks, look])

  const addCracks = useMemo(
    () => (shader) => {
      shader.uniforms.uCracks = cracks
      shader.vertexShader = shader.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec2 vGround;')
        .replace('#include <begin_vertex>', '#include <begin_vertex>\nvGround = position.xz;')
      shader.fragmentShader = shader.fragmentShader
        .replace('#include <common>', `#include <common>\n${CRACKS}`)
        .replace(
          '#include <color_fragment>',
          `#include <color_fragment>
          if (uCracks > 0.0) {
            float line = 1.0 - smoothstep(0.02, 0.1, crackDistance(vGround * 0.75));
            diffuseColor.rgb *= 1.0 - 0.5 * line * uCracks;
          }`,
        )
    },
    [cracks],
  )

  // The shape only changes when the grid changes.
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data.elevation, data.size])

  useEffect(() => () => geometry.dispose(), [geometry])

  // The colours change when a layer is switched on or off.
  useEffect(() => {
    const position = geometry.attributes.position
    const colors = geometry.attributes.color
    const half = (data.size - 1) / 2
    const color = new THREE.Color()
    const low = new THREE.Color(look.sandLow)
    const high = new THREE.Color(look.sandHigh)
    const tint = new THREE.Color()
    for (let i = 0; i < position.count; i++) {
      const gx = position.getX(i) + half
      const gy = position.getZ(i) + half
      const level = position.getY(i) / HEIGHT
      const ripple = Math.sin(gx * 5 + Math.sin(gy * 0.9) * 2) * 0.05
      color.lerpColors(low, high, THREE.MathUtils.clamp(level * 1.3 + ripple, 0, 1))
      color.lerp(ROCK, THREE.MathUtils.smoothstep(level, 0.72, 0.95))
      if (layers.storm) {
        stormColor(tint, stormAt(data, gx, gy))
        color.lerp(tint, 0.72)
      } else {
        if (layers.water) color.lerp(WATER_TINT, influence(data.settlements, gx, gy, 6) * 0.7)
        if (layers.spice) color.lerp(SPICE_TINT, influence(data.zones, gx, gy, 6) * 0.8)
      }
      colors.setXYZ(i, color.r, color.g, color.b)
    }
    colors.needsUpdate = true
  }, [geometry, data, look, layers.water, layers.spice, layers.storm])

  return (
    <mesh geometry={geometry} receiveShadow castShadow onClick={(e) => e.delta < 4 && onClear()}>
      <meshStandardMaterial vertexColors roughness={0.95} side={THREE.DoubleSide} onBeforeCompile={addCracks} />
    </mesh>
  )
}
