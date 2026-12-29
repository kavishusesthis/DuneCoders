import { useEffect, useMemo, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import * as THREE from 'three'
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js'
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js'
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js'
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js'
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js'

export const calmMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches

// Bends the picture slightly, like air over hot sand. Things further away bend more.
const SHIMMER = {
  uniforms: { tDiffuse: { value: null }, uTime: { value: 0 }, uAmount: { value: 0 } },
  vertexShader: `
    varying vec2 vUv;
    void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse;
    uniform float uTime, uAmount;
    varying vec2 vUv;
    void main() {
      float far = smoothstep(0.15, 0.85, vUv.y);
      float wave = sin(vUv.y * 95.0 - uTime * 4.0 + sin(vUv.x * 14.0 + uTime) * 1.5)
                 + 0.6 * sin(vUv.y * 170.0 - uTime * 6.5 + vUv.x * 9.0);
      gl_FragColor = texture2D(tDiffuse, clamp(vUv + vec2(wave, wave * 0.35) * uAmount * far, 0.001, 0.999));
    }`,
}

// Draws the finished picture: glow, heat shimmer, and a shake when the sandworm is close.
export default function Effects({ shimmer, temperature, danger }) {
  const gl = useThree((state) => state.gl)
  const scene = useThree((state) => state.scene)
  const camera = useThree((state) => state.camera)
  const size = useThree((state) => state.size)
  const dpr = useThree((state) => state.viewport.dpr)
  const shake = useRef(0)

  const passes = useMemo(() => {
    const target = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, samples: 4 })
    const composer = new EffectComposer(gl, target)
    const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.5, 0.45, 1.15)
    const heat = new ShaderPass(SHIMMER)
    composer.addPass(new RenderPass(scene, camera))
    composer.addPass(bloom)
    composer.addPass(heat)
    composer.addPass(new OutputPass())
    return { composer, bloom, heat }
  }, [gl, scene, camera])

  useEffect(() => {
    passes.composer.setPixelRatio(dpr)
    passes.composer.setSize(size.width, size.height)
  }, [passes, size, dpr])

  useEffect(
    () => () => {
      passes.composer.passes.forEach((pass) => pass.dispose?.())
      passes.composer.dispose()
    },
    [passes],
  )

  // A jolt when the sandworm comes close. It dies down to a faint tremble.
  useEffect(() => {
    if (danger) shake.current = 1
  }, [danger])

  useFrame(({ clock }, delta) => {
    const dt = Math.min(delta, 0.1)
    passes.heat.enabled = shimmer > 0
    passes.heat.uniforms.uTime.value += dt
    passes.heat.uniforms.uAmount.value = 0.0011 * shimmer * THREE.MathUtils.clamp((temperature - 25) / 20, 0.3, 1.4)

    const rest = danger ? 0.12 : 0
    shake.current += (rest - shake.current) * (1 - Math.exp(-2 * dt))
    const strength = calmMotion ? 0 : shake.current * 0.32
    const t = clock.elapsedTime
    const x = Math.sin(t * 37) * strength
    const y = Math.sin(t * 43 + 1) * strength
    // Only for this one picture, so the map controls are not affected.
    camera.position.x += x
    camera.position.y += y
    camera.updateMatrixWorld()
    passes.composer.render(dt)
    camera.position.x -= x
    camera.position.y -= y
  }, 1)

  return null
}
