import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

export const SUN_POSITION = [-42, 23, -20]

// Sunset sky. The bottom has the same colour as the haze, so the desert fades into it.
export default function Sky({ horizon, look, storm }) {
  const mesh = useRef()
  const target = useMemo(() => ({ top: new THREE.Color(look.zenith), sun: new THREE.Color(look.sun) }), [look])
  const material = useMemo(
    () =>
      new THREE.ShaderMaterial({
        side: THREE.BackSide,
        depthWrite: false,
        uniforms: {
          uHorizon: { value: new THREE.Color() },
          uTop: { value: target.top.clone() },
          uSun: { value: target.sun.clone() },
          uSunDirection: { value: new THREE.Vector3(...SUN_POSITION).setY(5).normalize() },
          uClear: { value: 1 },
        },
        vertexShader: `
          varying vec3 vDirection;
          void main() {
            vDirection = position;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }`,
        fragmentShader: `
          uniform vec3 uHorizon, uTop, uSun, uSunDirection;
          uniform float uClear;
          varying vec3 vDirection;
          void main() {
            vec3 d = normalize(vDirection);
            vec3 sky = mix(uHorizon, uTop, smoothstep(0.03, 0.42, d.y));
            float toSun = max(dot(d, uSunDirection), 0.0);
            sky += uSun * (pow(toSun, 6.0) * 0.22 + pow(toSun, 60.0) * 0.4) * uClear;
            sky += uSun * smoothstep(0.9988, 0.9993, toSun) * 3.0 * uClear;
            gl_FragColor = vec4(sky, 1.0);
            #include <tonemapping_fragment>
            #include <colorspace_fragment>
          }`,
      }),
    // The colours are updated below, so the material is only made once.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [],
  )

  useFrame(({ camera }, delta) => {
    const step = 1 - Math.exp(-2.5 * Math.min(delta, 0.1))
    const u = material.uniforms
    u.uHorizon.value.copy(horizon.current)
    u.uTop.value.lerp(target.top, step)
    u.uSun.value.lerp(target.sun, step)
    u.uClear.value += (1 - storm * 0.85 - u.uClear.value) * step
    mesh.current.position.copy(camera.position)
  })

  return (
    <mesh ref={mesh} material={material} renderOrder={-1} frustumCulled={false} raycast={() => null}>
      <sphereGeometry args={[400, 32, 24]} />
    </mesh>
  )
}
