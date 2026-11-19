import { RUN56 } from '../config/dataset.js'
import { CELL_COLORS } from '../systems/pick.js'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Recorded range across the three gated seeds (verdict.json keys, via config/dataset.js).
const gatedSeeds = RUN56.gated.perSeed
const gatedLow = Math.min(...gatedSeeds.map((s) => s.vsSah))
const gatedHigh = Math.max(...gatedSeeds.map((s) => s.vsSah))
const gatedCiUpper = Math.max(...gatedSeeds.map((s) => s.vsSahCi[1]))

// Top-right overlay: camera bucket, both splits, and the triangle count on each side of each split.
export function createReadout(container) {
  // A compact, collapsible corner card. Open by default on wide screens, closed on phone width.
  const root = el('details', 'b3d-readout')
  root.open = window.innerWidth > 860
  root.appendChild(el('summary', '', 'Live view'))

  const rows = {}
  const fields = [
    ['bucket', 'Camera bucket'],
    ['sah', 'SAH split'],
    ['cls', 'Classifier split'],
    ['sahSides', 'SAH triangles low / high'],
    ['clsSides', 'Classifier triangles low / high'],
    ['range', 'Recorded cost / SAH (gated)'],
    ['ci', 'Worst CI upper']
  ]
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of fields) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '—')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)
  rows.range.textContent = gatedLow.toFixed(5) + ' to ' + gatedHigh.toFixed(5)
  rows.ci.textContent = gatedCiUpper.toFixed(5)

  const legend = el('div', 'b3d-legend')
  const items = [
    ['SAH low', CELL_COLORS.sah[0]],
    ['SAH high', CELL_COLORS.sah[1]],
    ['Classifier low', CELL_COLORS.cls[0]],
    ['Classifier high', CELL_COLORS.cls[1]]
  ]
  for (const [label, hex] of items) {
    const item = el('span', 'b3d-legend-item')
    const sw = el('span', 'b3d-legend-sw')
    sw.style.background = hex
    item.appendChild(sw)
    item.appendChild(document.createTextNode(label))
    legend.appendChild(item)
  }
  root.appendChild(legend)

  root.appendChild(
    el('p', 'b3d-caveat', 'Illustration: boxes and planes are not recorded results.')
  )
  container.appendChild(root)

  function update(d) {
    rows.bucket.textContent = d.bucket
    rows.sah.textContent = d.sah
    rows.cls.textContent = d.cls
    rows.sahSides.textContent = d.sahCount.low + ' / ' + d.sahCount.high
    rows.clsSides.textContent = d.clsCount.low + ' / ' + d.clsCount.high
  }

  return {
    update,
    dispose() {
      root.remove()
    }
  }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine —')
  const fpsNode = el('span', 'b3d-status-item', '— fps')
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · Reset view in the top bar'))
  container.appendChild(root)

  let frames = 0
  let last = performance.now()

  function tick() {
    frames += 1
    const now = performance.now()
    if (now - last >= 1000) {
      fpsNode.textContent = Math.round((frames * 1000) / (now - last)) + ' fps'
      frames = 0
      last = now
    }
  }

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    tick,
    dispose() {
      root.remove()
    }
  }
}
