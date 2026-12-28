import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { glow } from './glow'

const BUILDINGS = [
  [0, 0, 1],
  [1.05, 0.35, 0.6],
  [-0.75, 0.8, 0.55],
  [-0.45, -0.95, 0.5],
]

// All windows of a settlement as one shape, which is quicker to draw.
function windowGeometry() {
  const windows = BUILDINGS.flatMap(([x, z, size], b) =>
    Array.from({ length: 9 }, (_, i) => {
      const angle = (i / 9) * Math.PI * 2 + b
      return new THREE.BoxGeometry(0.13, 0.2, 0.06)
        .translate(0, 0.32, 0.77)
        .rotateY(angle)
        .scale(size, size, size)
        .translate(x, 0, z)
    }),
  )
  return mergeGeometries(windows)
}

// Domed buildings with lit windows, an antenna and a landing pad.
export default function SettlementModel({ scale }) {
  const windows = useMemo(windowGeometry, [])
  const beacon = useRef()
  useFrame(({ clock }) => {
    beacon.current.visible = clock.elapsedTime % 2 < 1.2
  })

  return (
    <group scale={scale}>
      {BUILDINGS.map(([x, z, size], i) => (
        <group key={i} position={[x, 0, z]} scale={size}>
          <mesh castShadow receiveShadow position={[0, 0.1, 0]}>
            <cylinderGeometry args={[0.72, 0.8, 1.2, 20]} />
            <meshStandardMaterial color="#dcc29c" roughness={0.8} />
          </mesh>
          <mesh castShadow position={[0, 0.7, 0]}>
            <sphereGeometry args={[0.72, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2]} />
            <meshStandardMaterial color="#f0dcb9" roughness={0.6} />
          </mesh>
          <mesh position={[0, 0.7, 0]} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[0.73, 0.045, 8, 28]} />
            <meshStandardMaterial color="#6b4a38" roughness={0.7} />
          </mesh>
        </group>
      ))}
      <mesh geometry={windows}>
        <meshBasicMaterial color={glow('#ffc36b', 1.9)} />
      </mesh>
      <group position={[1.05, 1, 0.35]}>
        <mesh castShadow position={[0, 0.55, 0]}>
          <cylinderGeometry args={[0.025, 0.04, 1.1, 6]} />
          <meshStandardMaterial color="#4a4340" />
        </mesh>
        <mesh position={[0.02, 0.8, 0]} rotation={[0, 0, -0.9]}>
          <coneGeometry args={[0.2, 0.12, 16, 1, true]} />
          <meshStandardMaterial color="#c9bba6" side={THREE.DoubleSide} />
        </mesh>
        <mesh ref={beacon} position={[0, 1.14, 0]}>
          <sphereGeometry args={[0.06, 10, 8]} />
          <meshBasicMaterial color={glow('#ff3b2f', 3)} />
        </mesh>
      </group>
      <group position={[0.75, 0.02, -1.35]}>
        <mesh castShadow receiveShadow>
          <cylinderGeometry args={[0.62, 0.7, 0.5, 24]} />
          <meshStandardMaterial color="#5b524c" roughness={0.8} />
        </mesh>
        <mesh position={[0, 0.265, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[0.36, 0.44, 28]} />
          <meshBasicMaterial color={glow('#ffd98a', 1.4)} />
        </mesh>
      </group>
    </group>
  )
}
