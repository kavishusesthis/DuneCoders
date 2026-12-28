import * as THREE from 'three'

// Colours brighter than 1 are what the glow effect picks up.
export const glow = (color, strength = 2.5) => new THREE.Color(color).multiplyScalar(strength)

// Soft round dot, so grains of sand are not drawn as squares.
function makeDot() {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 32
  const pen = canvas.getContext('2d')
  const fade = pen.createRadialGradient(16, 16, 0, 16, 16, 16)
  fade.addColorStop(0, 'white')
  fade.addColorStop(0.5, 'rgba(255, 255, 255, 0.8)')
  fade.addColorStop(1, 'rgba(255, 255, 255, 0)')
  pen.fillStyle = fade
  pen.fillRect(0, 0, 32, 32)
  return new THREE.CanvasTexture(canvas)
}
export const DOT = makeDot()
