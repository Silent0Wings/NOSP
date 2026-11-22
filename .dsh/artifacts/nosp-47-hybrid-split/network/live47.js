// The real idea 47 network, run in the browser (owner, 2026-11-22). Nothing here is an illustration:
//   model47.js  the model of the gate arm H1 (below the fixed root, seed 1337), the exact ONNX bytes of the recorded run;
//   views47.js  for each of the 60 held-out views, the three node records the run's own walker produced (24 node
//               features and 12 camera features each: the root and its two children) and the recorded splits.
// The features of a node need its triangle subset, which only the run's C++ walker builds, so the page does not invent
// an input for the free camera: it runs the network on the recorded held-out view nearest the camera.
// Runtime: ONNX Runtime Web (WebAssembly, one CPU thread), pinned, from a CDN.
import { MODEL_B64 } from './model47.js'
import { META, FEAT_B64, CAM_B64 } from './views47.js'

const ORT_VERSION = '1.19.2'
const ORT_BASES = [
  'https://cdn.jsdelivr.net/npm/onnxruntime-web@' + ORT_VERSION + '/dist/',
  'https://unpkg.com/onnxruntime-web@' + ORT_VERSION + '/dist/'
]
const LIFT = 0.02 // world/bunny.js places the mesh 0.02 above the origin
const LEAF_THRESHOLD = 0.5 // the run's decoding: a node with is_leaf >= 0.5 gets no split
const T_TOLERANCE = 1e-4 // browser wasm against the recorded CPU run; the largest difference is reported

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

export async function createLiveNetwork() {
  const source = await loadOrt()
  const session = await window.ort.InferenceSession.create(bytesOf(MODEL_B64), { executionProviders: ['wasm'] })
  const feat = new Float32Array(bytesOf(FEAT_B64).buffer) // [views, 3, 24]
  const cam = new Float32Array(bytesOf(CAM_B64).buffer) // [views, 3, 12]
  const N = META.nodes
  const batch = META.batch
  const cache = new Map()

  // Per view: unit direction and log distance of the recorded camera (root record, lanes 0-2 are its position / R).
  const dirs = new Float32Array(META.views * 3)
  const logd = new Float32Array(META.views)
  for (let v = 0; v < META.views; v++) {
    const o = v * N * 12
    const d = Math.hypot(cam[o], cam[o + 1], cam[o + 2]) || 1e-12
    dirs[v * 3] = cam[o] / d
    dirs[v * 3 + 1] = cam[o + 1] / d
    dirs[v * 3 + 2] = cam[o + 2] / d
    logd[v] = Math.log(d)
  }

  // One view through the network, exactly as the run's StepSession did: the static batch is padded with inert rows.
  async function decide(v) {
    if (cache.has(v)) return cache.get(v)
    const features = new Float32Array(batch * 24)
    const camera = new Float32Array(batch * 12)
    const parents = new BigInt64Array(batch).fill(-1n)
    features.set(feat.subarray(v * N * 24, (v + 1) * N * 24))
    camera.set(cam.subarray(v * N * 12, (v + 1) * N * 12))
    parents[1] = 0n
    parents[2] = 0n
    const t0 = performance.now()
    const out = await session.run({
      node_features: new window.ort.Tensor('float32', features, [batch, 24]),
      camera_features: new window.ort.Tensor('float32', camera, [batch, 12]),
      parent_index: new window.ort.Tensor('int64', parents, [batch])
    })
    const ms = performance.now() - t0
    const logits = out.axis_logits.data
    const toff = out.t_offset.data
    const leaf = out.is_leaf.data
    const splits = []
    for (let i = 1; i < N; i++) {
      if (leaf[i] >= LEAF_THRESHOLD) {
        splits.push(null)
        continue
      }
      let axis = 0
      for (let a = 1; a < 3; a++) if (logits[i * 3 + a] > logits[i * 3 + axis]) axis = a // ties go to the lowest axis
      splits.push({ axis, t: Math.min(1, Math.max(0, toff[i])) })
    }
    const result = { splits, ms }
    cache.set(v, result)
    return result
  }

  // Same answers: every recorded decision below the root, through the browser's network (root rows are fixed, not decided).
  async function checkRecorded() {
    let same = 0
    let total = 0
    let worst = 0
    const t0 = performance.now()
    for (let v = 0; v < META.views; v++) {
      const { splits } = await decide(v)
      for (let i = 0; i < N - 1; i++) {
        total += 1
        const want = META.recAxis[v * (N - 1) + i]
        const wantT = META.recT[v * (N - 1) + i]
        const got = splits[i]
        const gotAxis = got ? got.axis : -1
        const dt = got ? Math.abs(got.t - wantT) : 0
        if (gotAxis === want && dt <= T_TOLERANCE) {
          same += 1
          worst = Math.max(worst, dt)
        }
      }
    }
    return { same, total, ms: performance.now() - t0, worstT: worst }
  }

  // The page camera (world position, Babylon frame) -> position / R in the frame the walker uses -> the nearest recorded view.
  function nearestView(camPos) {
    const p = [
      (camPos[0] * META.meshScale) / META.radius,
      ((camPos[1] - LIFT) * META.meshScale) / META.radius,
      (camPos[2] * META.meshScale) / META.radius
    ]
    const dist = Math.hypot(p[0], p[1], p[2]) || 1e-12
    const u = [p[0] / dist, p[1] / dist, p[2] / dist]
    const ld = Math.log(dist)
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

  // The two splits below the fixed root for one recorded view, with each node's box in the page's frame (the walker's
  // box: centre = lanes 0-2 * R, extent = lanes 3-5 * R, in the frame centred on the mesh; the page divides by the mesh scale).
  async function splitsFor(v) {
    const { splits, ms } = await decide(v)
    const nodes = []
    let same = true
    for (let i = 1; i < N; i++) {
      const o = (v * N + i) * 24
      const c = [feat[o], feat[o + 1], feat[o + 2]].map((x) => (x * META.radius) / META.meshScale)
      const e = [feat[o + 3], feat[o + 4], feat[o + 5]].map((x) => (x * META.radius) / META.meshScale)
      c[1] += LIFT
      const box = { min: [0, 1, 2].map((k) => c[k] - e[k] / 2), max: [0, 1, 2].map((k) => c[k] + e[k] / 2) }
      const s = splits[i - 1]
      const wantAxis = META.recAxis[v * (N - 1) + i - 1]
      if ((s ? s.axis : -1) !== wantAxis || (s && Math.abs(s.t - META.recT[v * (N - 1) + i - 1]) > T_TOLERANCE)) same = false
      nodes.push({
        side: (i === 1) === META.child1Low ? 'low' : 'high',
        box,
        axis: s ? s.axis : -1,
        t: s ? s.t : 0,
        plane: s ? box.min[s.axis] + s.t * (box.max[s.axis] - box.min[s.axis]) : 0
      })
    }
    return { view: v, viewId: META.held[v], nodes, ms, sameAsRecorded: same }
  }

  return { source, checkRecorded, nearestView, splitsFor, meta: META }
}
