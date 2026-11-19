// Two rules for picking one probe per camera position, shown side by side.
//
// 1. nearestProbe: the probe closest to the camera. It is reported beside the gate, never gated; the gate baseline is
//    the best constant probe (lowest total training-label error). It is computed live from the camera position, so it
//    is not a recorded number.
// 2. learnedStandIn: ILLUSTRATION ONLY. The trained network (5 camera inputs, MLP) is not run in the browser, and
//    the recorded choice files are per held-out view, not per camera position on this page. This stand-in picks the
//    probe whose direction from the bunny is closest to the camera's direction. It shows that a rule can use
//    direction instead of distance; it is not the learned choice and its output is not measured.

export function nearestProbe(camPos, positions) {
  let best = 0
  let bestDist = Infinity
  for (let i = 0; i < positions.length; i++) {
    const d = BABYLON.Vector3.Distance(camPos, positions[i])
    if (d < bestDist) {
      bestDist = d
      best = i
    }
  }
  return { index: best, distance: bestDist }
}

export function learnedStandIn(camPos, centre, positions) {
  const c = new BABYLON.Vector3(centre[0], centre[1], centre[2])
  const toCam = camPos.subtract(c).normalize()
  let best = 0
  let bestDot = -Infinity
  for (let i = 0; i < positions.length; i++) {
    const dir = positions[i].subtract(c).normalize()
    const dot = BABYLON.Vector3.Dot(toCam, dir)
    if (dot > bestDot) {
      bestDot = dot
      best = i
    }
  }
  return { index: best }
}
