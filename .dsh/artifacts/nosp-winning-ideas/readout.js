import { BUCKETS } from './config/dataset.js'

const README_NOTE = 'Counted gain over the default SAH on the nine measured meshes: 1.5 % to 15.5 %. Limited claim: idea 78 FAIL 20/25; idea 88 FAIL 0/3.'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Right-hand read-out: what the pick is, which bucket the camera fell in, and the honest
// caveat from winning_ideas/README.md's "Current standing" table.
export function createReadout(container) {
  const root = el('aside', 'b3d-readout')

  const title = el('div', 'b3d-readout-title', 'Live pick')
  root.appendChild(title)

  const rows = {}
  const fields = [
    ['mesh', 'Mesh'],
    ['bucket', 'Camera bucket'],
    ['split', 'Picked split'],
    ['depth', 'Depth'],
    ['ratio', 'Counted / SAH'],
    ['ci', 'CI upper'],
    ['tri', 'Triangles near / far']
  ]
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of fields) {
    const dt = el('dt', '', label)
    const dd = el('dd', '', '—')
    dl.appendChild(dt)
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)

  const caveat = el('p', 'b3d-caveat', README_NOTE)
  root.appendChild(caveat)

  const legend = el('div', 'b3d-legend')
  legend.appendChild(el('span', 'b3d-legend-item b3d-legend-gate', 'gate = 1.000 (default SAH)'))
  legend.appendChild(el('span', 'b3d-legend-item b3d-legend-pass', 'bar = counted gain'))
  root.appendChild(legend)

  container.appendChild(root)

  function update(data) {
    rows.mesh.textContent = data.mesh || '—'
    rows.bucket.textContent = data.bucket === undefined ? '—' : BUCKETS[data.bucket].label
    rows.split.textContent = data.split || '—'
    rows.depth.textContent = String(data.depth || 1)
    rows.ratio.textContent = data.ratio === undefined ? '—' : data.ratio.toFixed(4)
    rows.ci.textContent = data.ci === undefined || data.ci === null ? 'timed run' : data.ci.toFixed(4)
    rows.tri.textContent = data.triangles ? data.triangles.near + ' / ' + data.triangles.far : '—'
  }

  function dispose() {
    root.remove()
  }

  return { update, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine —')
  const fpsNode = el('span', 'b3d-status-item', '— fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · Ctrl+Shift+I for the inspector')
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(hint)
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
