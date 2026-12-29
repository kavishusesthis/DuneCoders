import { useCallback, useEffect, useLayoutEffect, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import * as THREE from 'three'
import { calmMotion } from './Effects'
import { groundHeight, toWorld } from './terrainMath'

export const START_VIEW = [17, 45, 56]
const CLOSEST = 18
const FURTHEST = 120
const LOWEST_ANGLE = 1.32
const INTRO_SECONDS = 4.2

// Finds the shortest distance from which every place and its label is inside the picture,
// so the map fits on any screen. The angle stays the same, and the centre is the middle of the grid.
function fitView(data, camera) {
  const direction = new THREE.Vector3(...START_VIEW).normalize()
  const places = [...data.settlements, ...data.zones, ...data.facilities, ...data.sensors]
  const points = places.flatMap((p) => [0, 6].map((lift) => new THREE.Vector3(...toWorld(data, p.x, p.y, lift))))
  const test = camera.clone()
  const point = new THREE.Vector3()
  for (let distance = 50; distance < FURTHEST; distance += 1) {
    test.position.copy(direction).multiplyScalar(distance)
    test.lookAt(0, 0, 0)
    test.updateMatrixWorld()
    const fits = points.every((p) => {
      point.copy(p).project(test)
      // More room at the bottom and top, where the panels are.
      return Math.abs(point.x) < 0.9 && point.y < 0.8 && point.y > -0.8
    })
    if (fits) return test.position.clone()
  }
  return direction.multiplyScalar(FURTHEST)
}

// Drag to turn, right-drag to move, scroll to zoom. Selecting something glides over to it.
export default function CameraControls({ data, target, resetCount, onArrive }) {
  const controls = useRef()
  const camera = useThree((state) => state.camera)
  const flight = useRef(null)

  const intro = useRef(null)

  // Fit the map to the screen once, when it first appears. The camera starts low over the
  // desert, looking towards the sun, and sweeps round to that view.
  useLayoutEffect(() => {
    const end = new THREE.Spherical().setFromVector3(fitView(data, camera))
    if (calmMotion) {
      camera.position.setFromSpherical(end)
      onArrive()
    } else {
      const start = new THREE.Spherical(74, 1.5, end.theta + 1.45)
      camera.position.setFromSpherical(start)
      intro.current = { start, end, time: 0 }
    }
    camera.lookAt(0, 0, 0)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [camera])

  // Glide to whatever was selected, keeping the same angle and distance.
  useEffect(() => {
    if (!target || !controls.current) return
    const goal = new THREE.Vector3(...target)
    const offset = camera.position.clone().sub(controls.current.target)
    flight.current = { goal, position: goal.clone().add(offset) }
  }, [target, camera])

  useEffect(() => {
    if (resetCount === 0) return
    flight.current = { goal: new THREE.Vector3(), position: fitView(data, camera) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetCount])

  // Stop gliding as soon as the user moves the map.
  const stop = useCallback(() => {
    if (intro.current) onArrive()
    intro.current = null
    flight.current = null
  }, [onArrive])

  useFrame((_, delta) => {
    const map = controls.current
    if (!map) return
    if (flight.current && intro.current) {
      intro.current = null
      onArrive()
    }
    // The opening shot may look at the horizon. After that, the camera stays higher.
    map.maxPolarAngle = intro.current ? 1.56 : LOWEST_ANGLE
    if (intro.current) {
      const { start, end } = intro.current
      intro.current.time += Math.min(delta, 0.05) / INTRO_SECONDS
      const t = Math.min(1, intro.current.time)
      const ease = t * t * t * (t * (t * 6 - 15) + 10)
      const at = (from, to) => THREE.MathUtils.lerp(from, to, ease)
      camera.position.setFromSphericalCoords(at(start.radius, end.radius), at(start.phi, end.phi), at(start.theta, end.theta))
      map.target.set(0, at(9, 0), 0)
      camera.position.y += map.target.y
      if (t === 1) {
        intro.current = null
        onArrive()
      }
    }
    if (flight.current) {
      const { goal, position } = flight.current
      const step = 1 - Math.exp(-4 * Math.min(delta, 0.1))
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
      enableDamping
      minDistance={CLOSEST}
      maxDistance={FURTHEST}
      maxPolarAngle={LOWEST_ANGLE}
      onStart={stop}
    />
  )
}
