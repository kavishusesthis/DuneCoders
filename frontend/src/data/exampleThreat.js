// Hand-made example of a sandworm and a route, in the format the backend should send.
// It only shows what the visuals look like. It is NOT a prediction, and the app says so on screen.
const SENSORS_NEAR = { VS09: 0.86, VS18: 0.52, VS19: 0.41, VS24: 0.38, VS10: 0.2, VS25: 0.18 }

const walk = (from, corners) => {
  const path = [from]
  for (const [x, y] of corners) {
    let [cx, cy] = path.at(-1)
    while (cx !== x || cy !== y) {
      cx += Math.sign(x - cx)
      cy += Math.sign(y - cy)
      path.push([cx, cy])
    }
  }
  return path
}

export const exampleThreat = {
  sandworm: {
    probability: 0.82,
    risk_level: 'High',
    position: [39, 26],
    trail: [[29, 32], [31, 31], [33, 29], [35, 28], [37, 27]],
    predicted_next: [42, 25],
    speed_cells_per_min: 2.1,
    danger_radius: 6,
    sensor_readings: SENSORS_NEAR,
    alerts: ['Hagga Basin: sandworm nearby. Stop extraction and move the crew out.'],
  },
  routes: [{ id: 'BASE-E3', path: walk([21, 23], [[28, 16], [36, 15], [43, 21], [43, 23]]) }],
}
