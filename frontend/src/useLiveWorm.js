import { useEffect, useRef, useState } from 'react'
import { STEP_SECONDS, stepSandworm } from './api'

// Asks the backend for the next step of the live sandworm every two seconds.
// `failed` becomes true when the backend can't do that, so the recorded runs can be shown instead.
export function useLiveWorm({ wanted, moving, scenario }) {
  const [frame, setFrame] = useState(null)
  const [failed, setFailed] = useState(false)
  const last = useRef(null)
  const latestScenario = useRef(scenario)
  const busy = useRef(false)

  useEffect(() => {
    latestScenario.current = scenario
  }, [scenario])

  useEffect(() => {
    if (!wanted || failed) return
    let current = true
    const step = async () => {
      if (busy.current) return // the last answer is late, so skip a turn
      busy.current = true
      try {
        last.current = await stepSandworm(latestScenario.current, last.current)
        setFrame(last.current)
      } catch (error) {
        console.warn('Showing recorded sandworm runs, because the live sandworm did not answer:', error)
        if (current) setFailed(true)
      } finally {
        busy.current = false
      }
    }
    if (!last.current) step() // one step right away, so there is something to see
    const timer = moving ? setInterval(step, STEP_SECONDS * 1000) : null
    return () => {
      current = false
      clearInterval(timer)
    }
  }, [wanted, moving, failed])

  return { frame, failed }
}
