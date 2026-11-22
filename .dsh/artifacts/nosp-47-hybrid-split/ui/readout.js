import { CONFIG } from '../config/constants.js'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Overlay in the stage: what is drawn now and the colour key. Labelled as illustration.
export function createReadout(stage) {
  const root = el('aside', 'hud b3d-readout')
  root.setAttribute('aria-label', 'Live scene readout')
  root.appendChild(el('div', 'b3d-readout-title', 'Live scene'))
  const rows = {}
  const fields = [
    ['mode', 'Shown'],
    ['stage', 'Stage'],
    ['root', 'Root cut'],
    ['cells', 'Cell triangles (computed)'],
    ['side', 'Camera side'],
    ['local', 'Below-root cuts'],
    ['pick', 'Picked cell (click one)'],
    ['run', 'Run']
  ]
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of fields) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '—')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)
  const caveat = el('p', 'caveat', "Below-root cuts are the real network's once it has loaded, else a stand-in. The numbers are in the panel.")
  root.appendChild(caveat)
  stage.appendChild(root)

  const legend = el('div', 'dock b3d-stage-legend')
  const items = [
    [CONFIG.colors.global, 'fixed root plane, same for every view'],
    [CONFIG.colors.near, 'root cell, low side (opacity = triangle share)'],
    [CONFIG.colors.far, 'root cell, high side (opacity = triangle share)'],
    [CONFIG.colors.local, "below-root cut (local mode): the network's, a stand-in until it loads"]
  ]
  for (const [hex, text] of items) {
    const item = el('span')
    const sw = el('span', 'b3d-swatch')
    sw.style.background = hex
    item.appendChild(sw)
    item.appendChild(document.createTextNode(text))
    legend.appendChild(item)
  }
  stage.appendChild(legend)

  function update(data) {
    if (data.caveat) caveat.textContent = data.caveat
    rows.mode.textContent = data.mode === 'global' ? 'global root split' : 'local splits below root'
    rows.stage.textContent = data.stage
    rows.pick.textContent = data.pick || '—'
    rows.root.textContent = data.root
    rows.cells.textContent = data.cells
    rows.side.textContent = data.side
    rows.local.textContent = data.local || '—'
    rows.run.textContent = data.run
  }

  function dispose() {
    root.remove()
    legend.remove()
  }

  return { update, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine —')
  const fpsNode = el('span', 'b3d-status-item', '— fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom')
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
