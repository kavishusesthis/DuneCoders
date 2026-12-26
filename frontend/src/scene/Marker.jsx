import { useState } from 'react'
import { useCursor } from '@react-three/drei'

// Shared behaviour for everything clickable: hover and selection ring.
export default function Marker({ position, selected, onSelect, children }) {
  const [hovered, setHovered] = useState(false)
  useCursor(hovered)

  return (
    <group
      position={position}
      onClick={(e) => {
        e.stopPropagation()
        if (e.delta < 4) onSelect()
      }}
      onPointerOver={(e) => {
        e.stopPropagation()
        setHovered(true)
      }}
      onPointerOut={() => setHovered(false)}
    >
      <group scale={hovered || selected ? 1.15 : 1}>{children}</group>
      {selected && (
        <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.5, 0]}>
          <ringGeometry args={[1.9, 2.15, 48]} />
          <meshBasicMaterial color="#fff3dc" depthTest={false} transparent />
        </mesh>
      )}
    </group>
  )
}
