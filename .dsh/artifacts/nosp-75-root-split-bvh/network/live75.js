// The real idea 75 lookup for the bunny, run in the browser (owner, 2026-11-22). Nothing here is an illustration.
// Idea 75 picks, for each view, one of 153 root planes with idea 76's nearest-neighbour lookup (no network, no model
// file). This is that rule in JavaScript, on the recorded tables of the full run (lookup75.js):
//   key of a view   the unit direction (eye - target) and a log radius (relative to the same direction at shell 2);
//   distance        sqrt(|direction difference|^2 + (beta * log-radius difference)^2), a stable sort, ties to the lower row;
//   plane value     (sum w * cost/SAH + lam * pooled) / (sum w + lam) over the k nearest training rows, w = 1 / (d + 1e-9);
//   pick            the plane with the lowest value, ties to the lowest plane id.
// The recorded run stored no per-view picks: tools/docs/build_page75_lookup.py recomputed the 216 cap picks with the
// recorded Python code and checked them against the recorded bunny numbers. checkRecorded() re-runs all 216 here.
import { META, KEY_DIR_B64, KEY_LOGR_B64, SAH_B64, PLAIN_B64, CBAR_B64, RATIO_B64, RADIUS_B64 } from './lookup75.js'

const EPS = 1e-9

function bytesOf(b64) {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}
const f64 = (b64) => new Float64Array(bytesOf(b64).buffer)
const f32 = (b64) => new Float32Array(bytesOf(b64).buffer)

export function createLookup() {
  const P = META.planes
  const keyDir = f64(KEY_DIR_B64)
  const keyLogR = f64(KEY_LOGR_B64)
  const sah = f64(SAH_B64)
  const plain = f64(PLAIN_B64)
  const cbar = f64(CBAR_B64)
  const ratio = f32(RATIO_B64)
  const radius = f64(RADIUS_B64)
  const train = META.train
  const trainPos = new Map(train.map((v, i) => [v, i]))
  const capPos = new Map(META.cap.map((v, i) => [v, i]))

  // The key direction of every view, made unit again as the recorded code does (knn_core._unit).
  const unit = new Float64Array(keyDir.length)
  for (let v = 0; v < META.views; v++) {
    const x = keyDir[v * 3]
    const y = keyDir[v * 3 + 1]
    const z = keyDir[v * 3 + 2]
    const n = Math.sqrt(x * x + y * y + z * z)
    unit[v * 3] = x / n
    unit[v * 3 + 1] = y / n
    unit[v * 3 + 2] = z / n
  }

  // Pick for one view, from the training rows (the view itself left out if it is one of them).
  function pick(view) {
    const { k, beta, lam } = META
    const rows = []
    for (const f of train) if (f !== view) rows.push(f)
    const d2 = new Float64Array(rows.length)
    const qx = unit[view * 3]
    const qy = unit[view * 3 + 1]
    const qz = unit[view * 3 + 2]
    for (let i = 0; i < rows.length; i++) {
      const f = rows[i]
      const dx = qx - unit[f * 3]
      const dy = qy - unit[f * 3 + 1]
      const dz = qz - unit[f * 3 + 2]
      const dl = keyLogR[view] - keyLogR[f]
      d2[i] = dx * dx + dy * dy + dz * dz + beta * beta * (dl * dl)
    }
    const order = Array.from(d2.keys()).sort((a, b) => d2[a] - d2[b] || a - b) // stable: ties by position
    const kk = Math.min(k, rows.length)
    const num = new Float64Array(P)
    let wsum = 0
    for (let j = 0; j < kk; j++) {
      const i = order[j]
      const w = 1 / (Math.sqrt(d2[i]) + EPS)
      const base = trainPos.get(rows[i]) * P
      for (let c = 0; c < P; c++) num[c] += w * ratio[base + c]
      wsum += w
    }
    let best = 0
    let bestV = Infinity
    for (let c = 0; c < P; c++) {
      const value = (num[c] + lam * cbar[c]) / (wsum + lam)
      if (value < bestV) {
        bestV = value
        best = c
      }
    }
    return best
  }

  // Same answers: every cap view's pick made here against the pick the recorded code made.
  function checkRecorded() {
    const t0 = performance.now()
    let same = 0
    for (let i = 0; i < META.cap.length; i++) if (pick(META.cap[i]) === META.capPicks[i]) same += 1
    return { same, total: META.cap.length, ms: performance.now() - t0 }
  }

  // Camera offset from the rig target, in the mesh's own units -> the nearest recorded view.
  function nearestView(offset) {
    const dist = Math.hypot(offset[0], offset[1], offset[2]) || 1e-12
    const u = [offset[0] / dist, offset[1] / dist, offset[2] / dist]
    const ld = Math.log(dist)
    let best = 0
    let bestScore = Infinity
    for (let v = 0; v < META.views; v++) {
      const dot = u[0] * unit[v * 3] + u[1] * unit[v * 3 + 1] + u[2] * unit[v * 3 + 2]
      const s = (1 - dot) * 40 + Math.abs(ld - Math.log(radius[v])) // direction first, then the distance shell
      if (s < bestScore) {
        bestScore = s
        best = v
      }
    }
    const dot = u[0] * unit[best * 3] + u[1] * unit[best * 3 + 1] + u[2] * unit[best * 3 + 2]
    return { view: best, angleDeg: (Math.acos(Math.min(1, Math.max(-1, dot))) * 180) / Math.PI }
  }

  // The pick for one recorded view, with the recorded counted costs of that pick (cap views) or the stored
  // cost / SAH times SAH (training views, which have no recorded pick).
  function pickFor(view) {
    const cap = capPos.get(view)
    const id = pick(view)
    const axis = Math.floor(id / META.offsetsPerAxis)
    const t = (id % META.offsetsPerAxis) / (META.offsetsPerAxis - 1)
    const rejected = META.planeStatus[id] !== 'ok'
    const out = {
      view,
      shell: Math.floor(view / META.directions),
      direction: view % META.directions,
      id,
      axis,
      t,
      rejected,
      held: cap !== undefined,
      sah: sah[view],
      plain: plain[view],
      recordedPick: cap !== undefined ? META.capPicks[cap] : null
    }
    if (cap !== undefined) out.cost = META.capPickCost[cap]
    else out.cost = rejected ? plain[view] : ratio[trainPos.get(view) * META.planes + id] * sah[view]
    return out
  }

  return { checkRecorded, nearestView, pickFor, pick, meta: META }
}
