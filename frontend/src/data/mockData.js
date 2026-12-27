// Shown when the backend is not running. sampleState.json holds one real run of the team's
// models and optimizers for every scenario (seed 42).
import sample from './sampleState.json'

export const createMockState = (scenario = 'nominal') => ({
  grid: sample.grid,
  sensors: sample.sensors,
  ...(sample.scenarios[scenario] || sample.scenarios.nominal),
})
