// Converts grid positions (0-49) into 3D positions, and works out ground height.

export const HEIGHT = 5

// The grid file gives each cell a random height, which would look like spikes.
// Average each cell with its neighbours, then stretch the result back to 0-1.
export function smoothElevation(elevation, size) {
  let current = elevation
  for (let pass = 0; pass < 3; pass++) {
    const next = new Float32Array(size * size)
    for (let y = 0; y < size; y++) {
      for (let x = 0; x < size; x++) {
        let sum = 0
        let count = 0
        for (let ny = Math.max(0, y - 2); ny <= Math.min(size - 1, y + 2); ny++) {
          for (let nx = Math.max(0, x - 2); nx <= Math.min(size - 1, x + 2); nx++) {
            sum += current[ny * size + nx]
            count++
          }
        }
        next[y * size + x] = sum / count
      }
    }
    current = next
  }
  const low = Math.min(...current)
  const range = Math.max(...current) - low || 1
  return current.map((value) => (value - low) / range)
}

function cubic(a, b, c, d, t) {
  return b + 0.5 * t * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)))
}

// Smooth ground height between the grid points.
export function heightAt(data, gx, gy) {
  const { size, elevation } = data
  const clamp = (v) => Math.max(0, Math.min(size - 1, v))
  const cell = (x, y) => elevation[clamp(y) * size + clamp(x)]
  const x = clamp(gx)
  const y = clamp(gy)
  const x0 = Math.floor(x)
  const y0 = Math.floor(y)
  const rows = [-1, 0, 1, 2].map((j) =>
    cubic(cell(x0 - 1, y0 + j), cell(x0, y0 + j), cell(x0 + 1, y0 + j), cell(x0 + 2, y0 + j), x - x0),
  )
  return cubic(...rows, y - y0) * HEIGHT
}

// Rolling dunes for the desert around the map. Scenery only: it has no data behind it.
function openDesert(x, y) {
  const wave = Math.sin(x * 0.11 + Math.sin(y * 0.05) * 1.8) * Math.cos(y * 0.09 + Math.sin(x * 0.04) * 1.5)
  const ridge = 1 - Math.abs(Math.sin(x * 0.055 + y * 0.075 + Math.sin(y * 0.03) * 2))
  return (0.3 + wave * 0.2 + ridge * 0.35) * HEIGHT
}

// How far a position is outside the map, in cells. 0 means it is on the map.
export function outsideBy(data, gx, gy) {
  const last = data.size - 1
  return Math.hypot(Math.max(0, -gx, gx - last), Math.max(0, -gy, gy - last))
}

// Ground height anywhere. At the edge, the map's own ground blends into the open desert.
export function groundHeight(data, gx, gy) {
  const height = heightAt(data, gx, gy)
  const outside = outsideBy(data, gx, gy)
  if (outside === 0) return height
  const t = Math.min(1, outside / 16)
  const blend = t * t * (3 - 2 * t)
  return height * (1 - blend) + openDesert(gx, gy) * blend
}

export function toWorld(data, gx, gy, lift = 0) {
  const half = (data.size - 1) / 2
  return [gx - half, heightAt(data, gx, gy) + lift, gy - half]
}
