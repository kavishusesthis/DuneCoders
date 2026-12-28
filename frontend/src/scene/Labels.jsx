import { useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import * as THREE from 'three'

// Name tags are ordinary HTML drawn on top of the canvas (LabelOverlay).
// LabelTracker runs inside the canvas and moves each tag to its 3D position.

// Who gets the space first when tags would overlap. Tags marked `optional` are hidden
// if there is no room. The others move up or down a row instead.
const PRIORITY = { danger: 0, water: 1, spice: 2, settlement: 3, sensor: 4 }
const ROWS = [0, -1, 1, -2, 2, -3, 3]
const GAP = 4

function overlaps(a, b, margin) {
  return (
    Math.abs(a.x - b.x) < (a.w + b.w) / 2 + margin && Math.abs(a.y - b.y) < (a.h + b.h) / 2 + margin
  )
}

export function LabelTracker({ labels, elements, selectedId }) {
  const point = useMemo(() => new THREE.Vector3(), [])
  const memory = useRef(new Map()) // the row and offset each tag had in the last frame

  const ordered = useMemo(() => {
    const rank = (l) => (l.id === selectedId ? -1 : PRIORITY[l.kind.split(' ')[0]] + (l.optional ? 10 : 0))
    return [...labels].sort((a, b) => rank(a) - rank(b))
  }, [labels, selectedId])

  useFrame(({ camera, size }, delta) => {
    const placed = []
    for (const label of ordered) {
      const element = elements.current[label.id]
      if (!element) continue
      point.set(...label.position).project(camera)
      const x = (point.x * 0.5 + 0.5) * size.width
      const y = (0.5 - point.y * 0.5) * size.height
      const last = memory.current.get(label.id) || { row: 0, shift: 0, shown: false }
      const box = { x, y, w: element.offsetWidth, h: element.offsetHeight }
      const isFree = (row, margin) => {
        const moved = { ...box, y: y + row * (box.h + GAP) }
        return !placed.some((other) => overlaps(moved, other, margin))
      }

      let row
      if (label.optional) {
        // Needs a little more room to appear than to stay, so tags don't flicker.
        row = isFree(0, last.shown ? 0 : 8) ? 0 : undefined
      } else {
        // Go back to the normal place only when there is clearly room. Otherwise stay put.
        row = isFree(0, last.row === 0 ? 0 : 8) ? 0 : isFree(last.row, 0) ? last.row : ROWS.find((r) => isFree(r, 0))
        row ??= 0
      }

      const shown = row !== undefined && point.z < 1
      const goal = (row ?? 0) * (box.h + GAP)
      const shift = last.shown ? last.shift + (goal - last.shift) * (1 - Math.exp(-10 * Math.min(delta, 0.1))) : goal
      memory.current.set(label.id, { row: row ?? 0, shift, shown })
      if (shown) placed.push({ ...box, y: y + goal })
      element.style.visibility = shown ? 'visible' : 'hidden'
      element.style.transform = `translate(-50%, -50%) translate(${x}px, ${y + shift}px)`
    }
  })
  return null
}

export function LabelOverlay({ labels, elements, selectedId, hidden }) {
  return (
    <div className="label-overlay" style={{ opacity: hidden ? 0 : 1 }}>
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
