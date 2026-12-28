import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import Sky, { SUN_POSITION } from './Sky'

const HAZE = new THREE.Color('#bd8850')
const mix = THREE.MathUtils.lerp

// Sky, sun and haze. Changes fade in slowly when the scenario changes.
export default function Atmosphere({ look, storm }) {
  const sky = useRef()
  const fog = useRef()
  const sun = useRef()
  const target = useMemo(
    () => ({
      sky: new THREE.Color(look.sky).lerp(HAZE, storm * 0.6),
      sun: new THREE.Color(look.sun),
      // A stronger storm brings the haze closer.
      near: mix(72, 38, storm),
      far: mix(170, 122, storm),
    }),
    [look, storm],
  )
  // Only used for the first frame. After that, useFrame does the fading.
  const start = useRef(target).current

  useFrame((_, delta) => {
    const step = 1 - Math.exp(-2.5 * Math.min(delta, 0.1))
    sky.current.lerp(target.sky, step)
    fog.current.color.copy(sky.current)
    fog.current.near = mix(fog.current.near, target.near, step)
    fog.current.far = mix(fog.current.far, target.far, step)
    sun.current.color.lerp(target.sun, step)
    sun.current.intensity = mix(sun.current.intensity, look.sunPower, step)
  })

  return (
    <>
      <color ref={sky} attach="background" args={[start.sky]} />
      <fog ref={fog} attach="fog" args={[start.sky, start.near, start.far]} />
      <Sky horizon={sky} look={look} storm={storm} />
      <hemisphereLight args={['#ffd9c9', '#8a4a3c', 1.5]} />
      <directionalLight
        ref={sun}
        position={SUN_POSITION}
        castShadow
        shadow-mapSize={[2048, 2048]}
        shadow-bias={-0.0008}
        shadow-normalBias={0.05}
      >
        <orthographicCamera attach="shadow-camera" args={[-40, 40, 34, -34, 1, 120]} />
      </directionalLight>
    </>
  )
}
