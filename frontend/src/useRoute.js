import { useEffect, useRef, useState } from 'react'
import { loadRoute } from './api'

const NOTHING = { route: null, error: null }

// Keeps the route up to date. The sandworm moves every two seconds, so new requests can come in
// before the last one is answered. Then only the newest one is sent afterwards.
export function useRoute({ options, scenario, seed, sandworm, connected }) {
  const [result, setResult] = useState(NOTHING)
  const queue = useRef({ busy: false, next: null })
  const { wanted, start, goal, mode, avoidWorm, avoidStorm } = options
  const possible = wanted && connected && Boolean(scenario) && start !== goal

  useEffect(() => {
    let current = true
    if (!possible) {
      setResult(NOTHING)
      return
    }
    const run = async (job) => {
      if (queue.current.busy) {
        queue.current.next = job
        return
      }
      queue.current.busy = true
      const answer = await job.ask()
      queue.current.busy = false
      const { next } = queue.current
      queue.current.next = null
      // An answer for an older sandworm position is still useful, one for another trip is not.
      if (job.trip === queue.current.trip) setResult(answer)
      if (next && next.trip === queue.current.trip) run(next)
    }
    const trip = [start, goal, mode, avoidWorm, avoidStorm, scenario, seed].join('|')
    queue.current.trip = trip
    // Wait a moment, in case several things change at once.
    const timer = setTimeout(() => {
      if (!current) return
      run({ trip, ask: () => loadRoute({ start, goal, mode, avoidWorm, avoidStorm }, scenario, seed, sandworm) })
    }, 60)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [possible, start, goal, mode, avoidWorm, avoidStorm, scenario, seed, sandworm])

  return possible ? result : NOTHING
}
