// Runs one exported function of a src module on several cores and joins the results.
// The simulation is plain JavaScript, so scripts and the browser use exactly the same code.
import { availableParallelism } from 'node:os'
import { isMainThread, parentPort, Worker, workerData } from 'node:worker_threads'
import { fileURLToPath } from 'node:url'
import { runnerImport } from 'vite'

const root = fileURLToPath(new URL('..', import.meta.url))
export const load = async (path) => (await runnerImport(fileURLToPath(new URL(`../${path}`, import.meta.url)), { root, configFile: false, logLevel: 'error' })).module

export async function parallel(path, name, seeds, options = {}) {
  const workers = Math.max(1, Math.min(6, availableParallelism() - 1))
  const parts = Array.from({ length: workers }, (_, i) => seeds.filter((_, j) => j % workers === i)).filter((p) => p.length)
  const results = await Promise.all(parts.map((part) => new Promise((resolve, reject) => {
    const worker = new Worker(fileURLToPath(import.meta.url), { workerData: { path, name, seeds: part, options } })
    worker.once('message', resolve)
    worker.once('error', reject)
  })))
  return results.flat().sort((a, b) => a.seed - b.seed)
}

if (!isMainThread && workerData?.path) {
  const module = await load(workerData.path)
  parentPort.postMessage(workerData.seeds.map((seed) => ({ seed, ...module[workerData.name](seed, workerData.options) })))
}
