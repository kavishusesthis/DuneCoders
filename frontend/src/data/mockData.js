// Shown when the backend is not running. sampleState.json holds one real run of the team's
// models and optimizers for every scenario (seed 42).
import sample from './sampleState.json'
// One real run of the sandworm model and tracker, on an event it was not trained on.
import savedSandworm from './sampleSandworm.json'

export { savedSandworm }

export const createMockState = (scenario = 'nominal') => ({
  grid: sample.grid,
  sensors: sample.sensors,
  ...(sample.scenarios[scenario] || sample.scenarios.nominal),
})
