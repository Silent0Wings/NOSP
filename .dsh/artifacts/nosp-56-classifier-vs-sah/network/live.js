// The real idea 56 classifier, run in the browser (owner, 2026-11-22). Nothing here is an illustration:
//   model56.js  the gated model of the recorded run (cap_holdout split, seed 1337), the exact ONNX bytes;
//   views56.js  the exact encoded input of every dataset view (direction, log distance, rotation 6D), and for the
//               972 held-out views the recorded pick and the recorded tree costs.
// The camera of the recorded views carries its own rotation (not a look-at), and the network needs it, so the page
// does not invent an input for the free camera: it runs the network on the recorded view nearest the camera.
// Runtime: ONNX Runtime Web (WebAssembly, one CPU thread), pinned, from a CDN.
import { MODEL_B64 } from './model56.js'
import { META, ENC_B64 } from './views56.js'

const ORT_VERSION = '1.19.2'
const ORT_BASES = [
  'https://cdn.jsdelivr.net/npm/onnxruntime-web@' + ORT_VERSION + '/dist/',
  'https://unpkg.com/onnxruntime-web@' + ORT_VERSION + '/dist/'
]
const LIFT = 0.02 // world/bunny.js places the mesh 0.02 above the origin

function bytesOf(b64) {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

function inject(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src
    s.async = true
    s.onload = () => (window.ort ? resolve() : reject(new Error(src + ' loaded but ort is undefined')))
    s.onerror = () => reject(new Error('could not load ' + src))
    document.head.appendChild(s)
  })
}

async function loadOrt() {
  if (window.ort) return 'already-present'
  const failures = []
  for (const base of ORT_BASES) {
    try {
      await inject(base + 'ort.min.js')
      window.ort.env.wasm.wasmPaths = base
      window.ort.env.wasm.numThreads = 1 // one thread, as the recorded run (and no cross-origin isolation needed)
      return base
    } catch (error) {
      failures.push(error.message)
    }
  }
  throw new Error('ONNX Runtime Web could not be loaded: ' + failures.join(' | '))
}

function argmax(scores, offset, n) {
  let best = 0
  let bestV = -Infinity
  for (let i = 0; i < n; i++) {
    const v = scores[offset + i]
    if (v > bestV) {
      bestV = v
      best = i
    }
  }
  return best
}

export async function createLiveNetwork() {
  const source = await loadOrt()
  const session = await window.ort.InferenceSession.create(bytesOf(MODEL_B64), { executionProviders: ['wasm'] })
  const enc = new Float32Array(bytesOf(ENC_B64).buffer)
  const dim = META.inputDim
  const n = META.candidates
  const heldIndex = new Map(META.held.map((v, i) => [v, i]))

  // Per view: unit direction and log distance, read back from the encoded input itself.
  const dirs = new Float32Array(META.views * 3)
  const logd = new Float32Array(META.views)
  for (let v = 0; v < META.views; v++) {
    dirs[v * 3] = enc[v * dim]
    dirs[v * 3 + 1] = enc[v * dim + 1]
    dirs[v * 3 + 2] = enc[v * dim + 2]
    logd[v] = enc[v * dim + 3]
  }

  async function scores(views) {
    const input = new Float32Array(views.length * dim)
    views.forEach((v, i) => input.set(enc.subarray(v * dim, v * dim + dim), i * dim))
    const t0 = performance.now()
    const out = await session.run({ pose_enc: new window.ort.Tensor('float32', input, [views.length, dim]) })
    return { data: out.score.data, ms: performance.now() - t0 }
  }

  // Same answers: every held-out view through the browser's network against the recorded pick.
  async function checkRecorded() {
    const { data, ms } = await scores(META.held)
    let same = 0
    for (let i = 0; i < META.held.length; i++) if (argmax(data, i * n, n) === META.picks[i]) same += 1
    return { same, total: META.held.length, ms }
  }

  // The page camera (world position, Babylon frame) -> the dataset frame -> the nearest recorded view.
  function nearestView(camPos) {
    const p = [
      camPos[0] * META.meshScale + META.meshCenter[0],
      (camPos[1] - LIFT) * META.meshScale + META.meshCenter[1],
      camPos[2] * META.meshScale + META.meshCenter[2]
    ]
    const d = [p[0] - META.statsCenter[0], p[1] - META.statsCenter[1], p[2] - META.statsCenter[2]]
    const dist = Math.hypot(d[0], d[1], d[2]) || 1e-12
    const u = [d[0] / dist, d[1] / dist, d[2] / dist]
    const ld = Math.log(dist / META.statsRadius)
    let best = 0
    let bestScore = Infinity
    for (let v = 0; v < META.views; v++) {
      const dot = u[0] * dirs[v * 3] + u[1] * dirs[v * 3 + 1] + u[2] * dirs[v * 3 + 2]
      const s = (1 - dot) * 40 + Math.abs(ld - logd[v]) // direction first, then the distance shell
      if (s < bestScore) {
        bestScore = s
        best = v
      }
    }
    const dot = u[0] * dirs[best * 3] + u[1] * dirs[best * 3 + 1] + u[2] * dirs[best * 3 + 2]
    return { view: best, angleDeg: (Math.acos(Math.min(1, Math.max(-1, dot))) * 180) / Math.PI }
  }

  async function pickFor(view) {
    const { data, ms } = await scores([view])
    const id = argmax(data, 0, n)
    const axis = Math.floor(id / META.offsetsPerAxis)
    const t = (id % META.offsetsPerAxis) / (META.offsetsPerAxis - 1)
    const h = heldIndex.get(view)
    const held = h !== undefined
    return {
      view,
      id,
      axis,
      t,
      ms,
      held,
      recordedPick: held ? META.picks[h] : null,
      costs: held ? { sah: META.costs[h][0], cls: META.costs[h][1], best: META.costs[h][2] } : null
    }
  }

  return { source, checkRecorded, nearestView, pickFor, meta: META }
}
