// Random numbers that are the same on every visit, so the scenery never moves.
export function seededRandom(seed) {
  let state = seed
  return () => {
    state = (state * 16807) % 2147483647
    return state / 2147483647
  }
}
