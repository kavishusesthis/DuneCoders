// The backend predicts storm intensity for ten places. This fills in the grid between them,
// giving more weight to places that are closer.
export function buildStormField(size, places) {
  const field = new Float32Array(size * size)
  if (places.length === 0) return field
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let sum = 0
      let weights = 0
      for (const p of places) {
        const weight = 1 / ((p.x - x) ** 2 + (p.y - y) ** 2 + 4) ** 1.5
        sum += p.storm * weight
        weights += weight
      }
      field[y * size + x] = sum / weights
    }
  }
  return field
}

export function stormAt(data, gx, gy) {
  const clamp = (v) => Math.max(0, Math.min(data.size - 1, Math.round(v)))
  return data.stormField[clamp(gy) * data.size + clamp(gx)]
}

// Wind directions say where the wind comes FROM (0 = north, 90 = east), as in weather reports.
// North is towards high y, the same as in the sensor names and the sandworm tracker. Returns the way the air moves, as [x, z].
export function windVector(degrees) {
  const angle = (degrees * Math.PI) / 180
  return [-Math.sin(angle), -Math.cos(angle)]
}
