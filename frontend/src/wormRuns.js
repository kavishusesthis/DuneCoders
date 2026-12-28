import { sensorReadings } from './data/mockData'

const RUNS = sensorReadings.events.length

// A different run each time the page opens. Add ?run=1 (up to the number of runs) to the
// address to start with a certain one, for example when recording a video.
export function firstRun() {
  const chosen = Number(new URLSearchParams(window.location.search).get('run'))
  if (Number.isInteger(chosen) && chosen >= 1 && chosen <= RUNS) return chosen - 1
  return Math.floor(Math.random() * RUNS)
}

// Any other run than the current one.
export const otherRun = (run) => (run + 1 + Math.floor(Math.random() * (RUNS - 1))) % RUNS
