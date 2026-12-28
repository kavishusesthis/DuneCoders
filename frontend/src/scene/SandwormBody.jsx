import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { DOT, glow } from './glow'
import { seededRandom } from './random'
import { heightAt } from './terrainMath'

const NODES = 12 // points the body is bent around
const SPACING = 1.05 // distance between them, in cells
const RINGS = 96
const SIDES = 22
const GRAINS = 260

// The body and head stay inside the 2 cells that the sandworm keeps away from buildings.
// Thickness along the body: open mouth, thick neck, thin tail, with raised armour bands.
function thickness(t) {
  const body = 1.25 * Math.sqrt(Math.max(0, 1 - t)) * (0.82 + 0.18 * Math.cos(t * 2))
  const mouth = 0.15 * Math.exp(-((t / 0.03) ** 2))
  const band = 1 + 0.11 * Math.abs(Math.sin(t * Math.PI * 13)) ** 0.6
  return Math.max(0.05, (body + mouth) * band)
}

function makeBody() {
  const random = seededRandom(5)
  const count = RINGS * (SIDES + 1)
  const geometry = new THREE.BufferGeometry()
  const colors = new Float32Array(count * 3)
  const rough = new Float32Array(count)
  const dark = new THREE.Color('#4d3024')
  const light = new THREE.Color('#b98762')
  const color = new THREE.Color()
  for (let r = 0; r < RINGS; r++) {
    const t = r / (RINGS - 1)
    const band = Math.abs(Math.sin(t * Math.PI * 13))
    for (let s = 0; s <= SIDES; s++) {
      const i = r * (SIDES + 1) + s
      const side = s % SIDES
      rough[i] = s === SIDES ? rough[r * (SIDES + 1)] : (random() - 0.5) * 0.09 + Math.sin(side * 3.1 + r) * 0.02
      color.lerpColors(dark, light, THREE.MathUtils.clamp(band * 0.75 + rough[i] * 3, 0, 1))
      color.toArray(colors, i * 3)
    }
  }
  const index = []
  for (let r = 0; r < RINGS - 1; r++) {
    for (let s = 0; s < SIDES; s++) {
      const a = r * (SIDES + 1) + s
      const b = a + SIDES + 1
      index.push(a, b, a + 1, a + 1, b, b + 1)
    }
  }
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
  geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(count * 3), 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  geometry.setIndex(index)
  return { geometry, rough }
}

// The body follows the head over the sand, like a chain. Between predictions it glides,
// but it always moves towards the latest estimated position.
export default function SandwormBody({ data, worm }) {
  const chain = useRef(null)
  const head = useRef()
  const spray = useRef()
  const { geometry, rough } = useMemo(makeBody, [])
  const nodes = useMemo(() => Array.from({ length: NODES }, () => new THREE.Vector3()), [])
  const curve = useMemo(() => new THREE.CatmullRomCurve3(nodes), [nodes])
  const work = useMemo(
    () => ({
      centre: new THREE.Vector3(),
      ahead: new THREE.Vector3(),
      right: new THREE.Vector3(),
      up: new THREE.Vector3(),
      y: new THREE.Vector3(0, 1, 0),
      look: new THREE.Vector3(),
    }),
    [],
  )
  const grains = useMemo(
    () => ({
      positions: new Float32Array(GRAINS * 3).fill(-50),
      speed: new Float32Array(GRAINS * 3),
      life: Float32Array.from({ length: GRAINS }, (_, i) => i / GRAINS),
      random: seededRandom(9),
    }),
    [],
  )

  useFrame(({ clock }, delta) => {
    const dt = Math.min(delta, 0.1)
    const time = clock.elapsedTime
    const half = (data.size - 1) / 2

    // 1. Move the chain
    const jump = chain.current && Math.hypot(chain.current[0].x - worm.x, chain.current[0].y - worm.y) > 8
    if (!chain.current || jump) {
      // New event: lay the body out straight behind the head.
      chain.current = nodes.map((_, i) => ({
        x: worm.x - Math.cos(worm.heading) * i * SPACING,
        y: worm.y - Math.sin(worm.heading) * i * SPACING,
      }))
    }
    const body = chain.current
    const step = 1 - Math.exp(-1.3 * dt)
    body[0].x += (worm.x - body[0].x) * step
    body[0].y += (worm.y - body[0].y) * step
    for (let i = 1; i < NODES; i++) {
      const dx = body[i].x - body[i - 1].x
      const dy = body[i].y - body[i - 1].y
      const distance = Math.hypot(dx, dy) || 1
      if (distance > SPACING) {
        body[i].x = body[i - 1].x + (dx / distance) * SPACING
        body[i].y = body[i - 1].y + (dy / distance) * SPACING
      }
    }

    // 2. Raise the head, and let the rest rise and sink through the sand
    nodes.forEach((node, i) => {
      const { x, y } = body[i]
      const lift = 2.1 * Math.exp(-((i / 1.9) ** 2))
      const swim = Math.sin(time * 1.5 - i * 0.85) * 0.55 * Math.min(1, i / 3)
      node.set(x - half, heightAt(data, x, y) + 0.25 + lift + swim, y - half)
    })

    // 3. Wrap the skin around it
    const position = geometry.attributes.position
    const { centre, ahead, right, up, y, look } = work
    for (let r = 0; r < RINGS; r++) {
      const t = r / (RINGS - 1)
      curve.getPoint(t, centre)
      curve.getTangent(t, ahead)
      right.crossVectors(ahead, y).normalize()
      up.crossVectors(right, ahead)
      const radius = thickness(t)
      for (let s = 0; s <= SIDES; s++) {
        const i = r * (SIDES + 1) + s
        const angle = (s / SIDES) * Math.PI * 2
        const size = radius * (1 + rough[i])
        const a = Math.cos(angle) * size
        const b = Math.sin(angle) * size
        position.setXYZ(i, centre.x + right.x * a + up.x * b, centre.y + right.y * a + up.y * b, centre.z + right.z * a + up.z * b)
      }
    }
    position.needsUpdate = true
    geometry.computeVertexNormals()

    // 4. Mouth at the front, facing the way it moves
    curve.getPoint(0, centre)
    curve.getTangent(0, ahead)
    head.current.position.copy(centre)
    head.current.lookAt(look.copy(centre).sub(ahead))

    // 5. Sand thrown up along the front half of the body
    const g = grains
    for (let i = 0; i < GRAINS; i++) {
      g.life[i] -= dt * 0.9
      if (g.life[i] <= 0) {
        const at = Math.min(NODES - 1, Math.floor(g.random() * 6) + 1)
        const angle = g.random() * Math.PI * 2
        const { x, y: gy } = body[at]
        const px = x + Math.cos(angle) * 1.3
        const py = gy + Math.sin(angle) * 1.3
        g.positions.set([px - half, heightAt(data, px, py) + 0.1, py - half], i * 3)
        g.speed.set([Math.cos(angle) * (0.5 + g.random()), 2.2 + g.random() * 2.8, Math.sin(angle) * (0.5 + g.random())], i * 3)
        g.life[i] = 0.6 + g.random() * 0.5
      }
      g.speed[i * 3 + 1] -= 6 * dt
      for (let k = 0; k < 3; k++) g.positions[i * 3 + k] += g.speed[i * 3 + k] * dt
    }
    spray.current.geometry.attributes.position.needsUpdate = true
  })

  return (
    <group>
      <mesh geometry={geometry} castShadow frustumCulled={false} raycast={() => null}>
        <meshStandardMaterial vertexColors roughness={0.9} side={THREE.DoubleSide} />
      </mesh>
      <group ref={head} scale={0.85}>
        {/* Thick lip around the open mouth, and a glowing throat */}
        <mesh castShadow>
          <torusGeometry args={[1.45, 0.3, 14, 32]} />
          <meshStandardMaterial color="#8a5b42" roughness={0.8} />
        </mesh>
        <mesh position={[0, 0, -0.75]}>
          <circleGeometry args={[1.35, 28]} />
          <meshBasicMaterial color="#1b0906" side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0, 0, -0.65]}>
          <circleGeometry args={[0.62, 24]} />
          <meshBasicMaterial color={glow('#ff5a1f', 2.2)} side={THREE.DoubleSide} />
        </mesh>
        {/* Four large plates that frame the mouth */}
        {[0, 1, 2, 3].map((i) => (
          <group key={i} rotation={[0, 0, (i * Math.PI) / 2 + Math.PI / 4]}>
            <mesh castShadow position={[0, 1.55, 0.35]} rotation={[0.95, 0, 0]} scale={[1, 1, 0.35]}>
              <coneGeometry args={[0.55, 1.5, 5]} />
              <meshStandardMaterial color="#d9b48a" roughness={0.6} flatShading />
            </mesh>
          </group>
        ))}
      </group>
      <points ref={spray} frustumCulled={false} raycast={() => null}>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[grains.positions, 3]} />
        </bufferGeometry>
        <pointsMaterial map={DOT} color="#f1c88d" size={0.5} transparent opacity={0.85} depthWrite={false} />
      </points>
    </group>
  )
}
