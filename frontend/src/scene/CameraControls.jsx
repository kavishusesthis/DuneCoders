import { useCallback, useEffect, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { groundHeight } from './terrainMath'

export const START_VIEW = [16, 38, 48]
const MOUSE = { LEFT: THREE.MOUSE.PAN, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.ROTATE }
const TOUCH = { ONE: THREE.TOUCH.PAN, TWO: THREE.TOUCH.DOLLY_ROTATE }
const CLOSE_UP = 24 // how near the camera flies to something that was clicked

// Moves like a game map: drag to move, right-drag to turn, scroll to zoom towards the pointer.
export default function CameraControls({ data, target, resetCount }) {
  const controls = useRef()
  const camera = useThree((state) => state.camera)
  const flight = useRef(null)

  // Fly to whatever was selected, keeping the current viewing angle.
  useEffect(() => {
    if (!target || !controls.current) return
    const goal = new THREE.Vector3(...target)
    const offset = camera.position.clone().sub(controls.current.target)
    offset.setLength(Math.min(offset.length(), CLOSE_UP))
    flight.current = { goal, position: goal.clone().add(offset) }
  }, [target, camera])

  useEffect(() => {
    if (resetCount === 0) return
    flight.current = { goal: new THREE.Vector3(), position: new THREE.Vector3(...START_VIEW) }
  }, [resetCount])

  // Stop flying as soon as the user moves the map.
  const stop = useCallback(() => {
    flight.current = null
  }, [])

  useFrame((_, delta) => {
    const map = controls.current
    if (!map) return
    if (flight.current) {
      const { goal, position } = flight.current
      const step = 1 - Math.exp(-3.5 * Math.min(delta, 0.1))
      map.target.lerp(goal, step)
      camera.position.lerp(position, step)
      if (camera.position.distanceTo(position) < 0.05) flight.current = null
    }

    // Keep the centre of the view on the map, and the camera above the sand.
    const half = (data.size - 1) / 2
    const dx = THREE.MathUtils.clamp(map.target.x, -half, half) - map.target.x
    const dz = THREE.MathUtils.clamp(map.target.z, -half, half) - map.target.z
    map.target.x += dx
    map.target.z += dz
    camera.position.x += dx
    camera.position.z += dz
    const floor = groundHeight(data, camera.position.x + half, camera.position.z + half) + 2
    if (camera.position.y < floor) camera.position.y = floor
  })

  return (
    <OrbitControls
      ref={controls}
      makeDefault
      mouseButtons={MOUSE}
      touches={TOUCH}
      screenSpacePanning={false}
      zoomToCursor
      minDistance={9}
      maxDistance={72}
      maxPolarAngle={1.32}
      onStart={stop}
    />
  )
}
