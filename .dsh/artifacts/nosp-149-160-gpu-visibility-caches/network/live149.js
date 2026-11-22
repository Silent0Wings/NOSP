// The real idea 149 network, run in the browser (owner, 2026-11-22; item 250). Nothing here is an illustration:
// data149.js holds the recorded 'all' network of mesh T100k_1 (seed 1337, the exact X149NET1 bytes), the 1464 parts
// it reads, the 108 held-out views and the GPU shader's recorded logits for them.
// The network's input is geometric (camera position and direction, and each part's stored sphere and normal cone),
// so it runs on the visitor's own camera. The recorded views are used only for the same-answers check at load.
// Plain JavaScript, float64 arithmetic; no runtime library.
import { META, NET_B64, PARTS_B64, SHADER_LOGITS_B64, VISIBLE_BITS_B64 } from './data149.js'

const N_GEO = 15
const PART_BYTES = 48

function bytesOf(b64) {
  const bin = atob(b64)
  const out = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i)
  return out
}

function unpackNet(bytes) {
  const magic = String.fromCharCode(...bytes.subarray(0, 8))
  if (magic !== 'X149NET1') throw new Error('not an X149NET1 file')
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const nIn = dv.getUint32(8, true)
  const h1 = dv.getUint32(12, true)
  const h2 = dv.getUint32(16, true)
  const e = dv.getUint32(20, true)
  const parts = dv.getUint32(24, true)
  const thr = dv.getFloat32(28, true)
  const body = new Float32Array(bytes.slice(32).buffer)
  const sizes = [h1 * nIn, h1, h2 * h1, h2, h2, 1, parts * e]
  if (body.length !== sizes.reduce((a, b) => a + b, 0)) throw new Error('weights size does not match the header')
  const out = []
  let at = 0
  for (const s of sizes) {
    out.push(body.subarray(at, at + s))
    at += s
  }
  return { nIn, h1, h2, e, parts, thr, w1: out[0], b1: out[1], w2: out[2], b2: out[3], w3: out[4], b3: out[5][0], emb: out[6] }
}

export function createLive149() {
  const net = unpackNet(bytesOf(NET_B64))
  if (net.nIn !== N_GEO + net.e || net.parts !== META.parts) throw new Error('network and parts do not match')
  const raw = bytesOf(PARTS_B64)
  const dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength)
  const n = META.parts
  const c = new Float64Array(n * 3) // sphere centre
  const r = new Float64Array(n) // sphere radius
  const ax = new Float64Array(n * 3) // normal cone axis
  const cosw = new Float64Array(n) // normal cone value, clamped at -1 as the shader does
  for (let p = 0; p < n; p++) {
    const o = p * PART_BYTES
    for (let k = 0; k < 3; k++) {
      c[p * 3 + k] = dv.getFloat32(o + 4 * k, true)
      ax[p * 3 + k] = dv.getFloat32(o + 16 + 4 * k, true)
    }
    r[p] = dv.getFloat32(o + 12, true)
    cosw[p] = Math.max(dv.getFloat32(o + 28, true), -1)
  }
  // Layer 1 split: the embedding part of each part's input never changes, so it is added once.
  const { h1, h2, e, w1, b1, w2, b2, w3, b3, emb } = net
  const nIn = net.nIn
  const pre = new Float64Array(n * h1)
  for (let p = 0; p < n; p++) {
    for (let j = 0; j < h1; j++) {
      let s = b1[j]
      for (let k = 0; k < e; k++) s += w1[j * nIn + N_GEO + k] * emb[p * e + k]
      pre[p * h1 + j] = s
    }
  }
  const rig = META.rig
  const unit = META.unit
  const x = new Float64Array(N_GEO)
  const a1 = new Float64Array(h1)
  const a2 = new Float64Array(h2)

  // (parts) logits for one camera: the features of visibility_core.features, then 23 -> h1 -> h2 -> 1 with ReLU.
  function logits(eye, fwd, out) {
    const ce = [eye[0] - rig[0], eye[1] - rig[1], eye[2] - rig[2]]
    const cd = Math.max(Math.hypot(ce[0], ce[1], ce[2]), 1e-12)
    const camLog = Math.log2(cd / unit) / 3
    for (let p = 0; p < n; p++) {
      const vx = c[p * 3] - eye[0]
      const vy = c[p * 3 + 1] - eye[1]
      const vz = c[p * 3 + 2] - eye[2]
      const dist = Math.max(Math.hypot(vx, vy, vz), 1e-12)
      const dx = vx / dist
      const dy = vy / dist
      const dz = vz / dist
      x[0] = ce[0] / cd
      x[1] = ce[1] / cd
      x[2] = ce[2] / cd
      x[3] = camLog
      x[4] = dx * ax[p * 3] + dy * ax[p * 3 + 1] + dz * ax[p * 3 + 2]
      x[5] = cosw[p]
      x[6] = Math.min((r[p] / dist) * 16, 4)
      x[7] = (c[p * 3] - rig[0]) / unit
      x[8] = (c[p * 3 + 1] - rig[1]) / unit
      x[9] = (c[p * 3 + 2] - rig[2]) / unit
      x[10] = ax[p * 3]
      x[11] = ax[p * 3 + 1]
      x[12] = ax[p * 3 + 2]
      x[13] = dx * fwd[0] + dy * fwd[1] + dz * fwd[2]
      x[14] = (dist - cd) / unit
      for (let j = 0; j < h1; j++) {
        let s = pre[p * h1 + j]
        const row = j * nIn
        for (let k = 0; k < N_GEO; k++) s += w1[row + k] * x[k]
        a1[j] = s > 0 ? s : 0
      }
      let z = b3
      for (let j = 0; j < h2; j++) {
        let s = b2[j]
        const row = j * h1
        for (let k = 0; k < h1; k++) s += w2[row + k] * a1[k]
        z += w3[j] * (s > 0 ? s : 0)
      }
      out[p] = z
    }
    return out
  }

  // Same answers: the 108 recorded held-out views against the GPU shader's recorded logits.
  function checkRecorded() {
    const shader = new Float32Array(bytesOf(SHADER_LOGITS_B64).buffer)
    const mine = new Float64Array(n)
    let same = 0
    let worst = 0
    const t0 = performance.now()
    for (let v = 0; v < META.views; v++) {
      logits(META.eyes[v], META.fwds[v], mine)
      for (let p = 0; p < n; p++) {
        const s = shader[v * n + p]
        if (mine[p] >= META.cut === s >= META.cut) same += 1
        const d = Math.abs(mine[p] - s)
        if (d > worst) worst = d
      }
    }
    return { same, total: META.views * n, worst, ms: performance.now() - t0 }
  }

  const visBits = bytesOf(VISIBLE_BITS_B64)
  const rowBytes = Math.ceil(n / 8)
  function trulyVisible(view, part) {
    return (visBits[view * rowBytes + (part >> 3)] >> (part & 7)) & 1
  }

  return { meta: META, n, centres: c, radii: r, logits, checkRecorded, trulyVisible, cut: META.cut }
}
