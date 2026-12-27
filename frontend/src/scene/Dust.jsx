import { useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { windVector } from './stormField'

const SPAN = 62 // width of the dusty area, a little wider than the map

const vertexShader = `
  uniform sampler2D uField;
  uniform vec2 uOffset;
  uniform float uSize, uScale, uTime, uMapSize;
  attribute vec3 aRandom;
  varying float vAlpha;
  void main() {
    vec2 p = fract(position.xz + uOffset * (0.7 + 0.6 * aRandom.y));
    vec2 ground = (p - 0.5) * ${SPAN.toFixed(1)};
    // How strong the storm is right here decides whether this grain is visible.
    float storm = texture2D(uField, clamp(ground / uMapSize + 0.5, 0.01, 0.99)).r;
    float shown = step(aRandom.x, pow(storm, 1.6) + 0.015);
    vec2 edge = smoothstep(0.0, 0.08, p) * smoothstep(0.0, 0.08, 1.0 - p);
    vAlpha = shown * edge.x * edge.y * (0.35 + 0.65 * storm);
    float height = 1.5 + position.y * (3.0 + 7.0 * storm) + sin(uTime * 1.7 + aRandom.z * 6.28) * 0.35;
    vec4 view = modelViewMatrix * vec4(ground.x, height, ground.y, 1.0);
    gl_PointSize = vAlpha > 0.0 ? uSize * (0.6 + 0.8 * aRandom.z) * uScale / -view.z : 0.0;
    gl_Position = projectionMatrix * view;
  }
`
const fragmentShader = `
  uniform vec3 uColor;
  uniform float uOpacity;
  varying float vAlpha;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float soft = smoothstep(1.0, 0.0, d);
    gl_FragColor = vec4(uColor, soft * vAlpha * uOpacity);
    #include <colorspace_fragment>
  }
`

function Particles({ data, count, size, opacity, color }) {
  const material = useRef()

  const { positions, randoms } = useMemo(() => {
    const p = new Float32Array(count * 3)
    const r = new Float32Array(count * 3)
    for (let i = 0; i < p.length; i++) {
      // Spread evenly without needing real randomness
      p[i] = (Math.sin(i * 12.9898 + count) * 43758.5453) % 1
      r[i] = (Math.sin(i * 78.233 + count) * 12543.8547) % 1
      if (p[i] < 0) p[i] += 1
      if (r[i] < 0) r[i] += 1
    }
    return { positions: p, randoms: r }
  }, [count])

  const field = useMemo(() => {
    const bytes = Uint8Array.from(data.stormField, (v) => Math.round(v * 255))
    const texture = new THREE.DataTexture(bytes, data.size, data.size, THREE.RedFormat)
    texture.minFilter = texture.magFilter = THREE.LinearFilter
    texture.unpackAlignment = 1
    texture.needsUpdate = true
    return texture
  }, [data])
  useEffect(() => () => field.dispose(), [field])

  const uniforms = useMemo(
    () => ({
      uField: { value: null },
      uOffset: { value: new THREE.Vector2() },
      uTime: { value: 0 },
      uSize: { value: size },
      uScale: { value: 1 },
      uMapSize: { value: 49 },
      uColor: { value: new THREE.Color(color) },
      uOpacity: { value: opacity },
    }),
    [size, color, opacity],
  )

  useFrame(({ gl, camera }, delta) => {
    const u = material.current.uniforms
    const dt = Math.min(delta, 0.1)
    const [x, z] = windVector(data.weather.windDirection)
    // Real wind speed sets how fast the dust travels.
    const speed = (data.weather.windKmh / 7 / SPAN) * dt
    u.uOffset.value.x += x * speed
    u.uOffset.value.y += z * speed
    u.uTime.value += dt
    u.uField.value = field
    u.uMapSize.value = data.size - 1
    u.uScale.value = (gl.domElement.height / 2) * camera.projectionMatrix.elements[5]
  })

  return (
    <points frustumCulled={false} raycast={() => null}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
        <bufferAttribute attach="attributes-aRandom" args={[randoms, 3]} />
      </bufferGeometry>
      <shaderMaterial
        ref={material}
        args={[{ uniforms, vertexShader, fragmentShader, transparent: true, depthWrite: false }]}
      />
    </points>
  )
}

// Grains and clouds. Both get thicker where the predicted storm intensity is higher.
export default function Dust({ data }) {
  return (
    <>
      <Particles data={data} count={5000} size={0.24} opacity={0.9} color="#ffe2b0" />
      <Particles data={data} count={260} size={11} opacity={0.2} color="#d9a468" />
    </>
  )
}
