import { sensorReadings } from './data/mockData'

const RUNS = sensorReadings.events.length

// The recorded runs play when there is no live sandworm. Add ?run=1 (up to the number of runs) to the
// address to see a certain one instead of the live sandworm, for example when recording a video.
const chosen = Number(new URLSearchParams(window.location.search).get('run'))
export const RUN_CHOSEN = Number.isInteger(chosen) && chosen >= 1 && chosen <= RUNS
export const firstRun = () => (RUN_CHOSEN ? chosen - 1 : Math.floor(Math.random() * RUNS))

// Any other run than the current one.
export const otherRun = (run) => (run + 1 + Math.floor(Math.random() * (RUNS - 1))) % RUNS
