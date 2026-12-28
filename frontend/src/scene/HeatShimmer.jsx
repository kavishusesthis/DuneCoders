import { useEffect, useMemo } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { useFBO } from '@react-three/drei'
import * as THREE from 'three'

// Draws the scene to a picture first, then bends it slightly, like air over hot sand.
// Things further away (higher on the screen) bend more.
export default function HeatShimmer({ temperature }) {
  const dpr = useThree((state) => state.viewport.dpr)
  const size = useThree((state) => state.size)
  const target = useFBO(Math.max(1, Math.round(size.width * dpr)), Math.max(1, Math.round(size.height * dpr)), {
    samples: 4,
    type: THREE.HalfFloatType,
  })

  const screen = useMemo(() => {
    const material = new THREE.ShaderMaterial({
      uniforms: { uScene: { value: null }, uTime: { value: 0 }, uAmount: { value: 0 } },
      vertexShader: 'varying vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }',
      fragmentShader: `
        uniform sampler2D uScene;
        uniform float uTime, uAmount;
        varying vec2 vUv;
        void main() {
          float far = smoothstep(0.15, 0.85, vUv.y);
          float wave = sin(vUv.y * 95.0 - uTime * 4.0 + sin(vUv.x * 14.0 + uTime) * 1.5)
                     + 0.6 * sin(vUv.y * 170.0 - uTime * 6.5 + vUv.x * 9.0);
          vec2 uv = clamp(vUv + vec2(wave, wave * 0.35) * uAmount * far, 0.001, 0.999);
          gl_FragColor = texture2D(uScene, uv);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`,
      depthTest: false,
      depthWrite: false,
    })
    const scene = new THREE.Scene()
    const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), material)
    quad.frustumCulled = false
    scene.add(quad)
    return { scene, quad, material, camera: new THREE.Camera() }
  }, [])

  useEffect(
    () => () => {
      screen.quad.geometry.dispose()
      screen.material.dispose()
    },
    [screen],
  )

  // Priority 1 replaces the normal drawing step while this is on screen.
  useFrame(({ gl, scene, camera }, delta) => {
    const u = screen.material.uniforms
    u.uTime.value += Math.min(delta, 0.1)
    u.uAmount.value = 0.0011 * THREE.MathUtils.clamp((temperature - 25) / 20, 0.3, 1.4)
    u.uScene.value = target.texture
    gl.setRenderTarget(target)
    gl.render(scene, camera)
    gl.setRenderTarget(null)
    gl.render(screen.scene, screen.camera)
  }, 1)

  return null
}
