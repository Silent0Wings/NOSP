// The boxes the live cullers ask the GPU about: one per group, or one per 16 consecutive groups (the union of their
// boxes), as in the tool of the run. Drawn as wire boxes: passed (drawn) and failed (skipped) in two colours.
const EDGES = [
  [0, 1], [1, 3], [3, 2], [2, 0],
  [4, 5], [5, 7], [7, 6], [6, 4],
  [0, 4], [1, 5], [2, 6], [3, 7]
]

function boxLines(lo, hi, out) {
  const c = []
  for (let i = 0; i < 8; i++) {
    c.push(new BABYLON.Vector3(i & 1 ? hi[0] : lo[0], i & 2 ? hi[1] : lo[1], i & 4 ? hi[2] : lo[2]))
  }
  for (const [a, b] of EDGES) out.push([c[a], c[b]])
}

export function buildBoxes(scene, data) {
  let pass = null
  let fail = null
  let colors = { boxPass: '#7fb2ff', boxFail: '#5a6072' }
  let last = null

  function clear() {
    if (pass) pass.dispose()
    if (fail) fail.dispose()
    pass = null
    fail = null
  }

  function make(name, lines, hex, alpha) {
    if (lines.length === 0) return null
    const m = BABYLON.MeshBuilder.CreateLineSystem(name, { lines }, scene)
    m.color = BABYLON.Color3.FromHexString(hex)
    m.alpha = alpha
    m.isPickable = false
    return m
  }

  // cluster = groups per query (1 or 16); visible(g) = 1 when group g passed on this view.
  function show(cluster, visible) {
    last = { cluster, visible }
    clear()
    const passLines = []
    const failLines = []
    for (let g0 = 0; g0 < data.groupCount; g0 += cluster) {
      const g1 = Math.min(g0 + cluster, data.groupCount)
      const lo = [Infinity, Infinity, Infinity]
      const hi = [-Infinity, -Infinity, -Infinity]
      for (let g = g0; g < g1; g++) {
        for (let a = 0; a < 3; a++) {
          lo[a] = Math.min(lo[a], data.lo[g * 3 + a])
          hi[a] = Math.max(hi[a], data.hi[g * 3 + a])
        }
      }
      boxLines(lo, hi, visible(g0) ? passLines : failLines)
    }
    pass = make('boxes_pass', passLines, colors.boxPass, cluster === 1 ? 0.35 : 0.9)
    fail = make('boxes_fail', failLines, colors.boxFail, cluster === 1 ? 0.25 : 0.7)
  }

  function hide() {
    last = null
    clear()
  }

  function setTheme(pal) {
    colors = pal
    if (last) show(last.cluster, last.visible)
  }

  return { show, hide, setTheme }
}
