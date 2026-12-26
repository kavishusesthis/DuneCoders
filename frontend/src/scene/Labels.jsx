import { useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

// Name tags are ordinary HTML drawn on top of the canvas (LabelOverlay).
// LabelTracker runs inside the canvas and moves each tag to its 3D position.

export function LabelTracker({ labels, elements }) {
  const point = useMemo(() => new THREE.Vector3(), [])

  useFrame(({ camera, size }) => {
    for (const label of labels) {
      const element = elements.current[label.id]
      if (!element) continue
      point.set(...label.position).project(camera)
      const x = (point.x * 0.5 + 0.5) * size.width
      const y = (0.5 - point.y * 0.5) * size.height
      element.style.visibility = point.z < 1 ? 'visible' : 'hidden'
      element.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px)`
    }
  })
  return null
}

export function LabelOverlay({ labels, elements, selectedId }) {
  return (
    <div className="label-overlay">
      {labels.map((label) => (
        <span
          key={label.id}
          ref={(element) => {
            elements.current[label.id] = element
          }}
          className={`map-label ${label.kind} ${label.id === selectedId ? 'is-selected' : ''}`}
        >
          {label.text}
        </span>
      ))}
    </div>
  )
}
