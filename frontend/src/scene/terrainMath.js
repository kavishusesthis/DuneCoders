// Converts grid positions (0-49) into 3D positions, and works out ground height.

export const HEIGHT = 7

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

export function toWorld(data, gx, gy, lift = 0) {
  const half = (data.size - 1) / 2
  return [gx - half, heightAt(data, gx, gy) + lift, gy - half]
}
