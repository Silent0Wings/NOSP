import { RUN } from '../config/dataset.js'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Right-hand overlay: which probe each rule picks for the current camera, the inspector for a clicked probe, and the
// run's verdict line.
export function createReadout(container, handlers = {}) {
  const root = el('aside', 'b3d-readout')
  root.appendChild(el('div', 'b3d-readout-title', 'Live pick (illustration)'))

  const rows = {}
  const fields = [
    ['nearest', 'Nearest to camera'],
    ['dist', 'Distance (bunny units)'],
    ['learned', 'Learned rule (stand-in)'],
    ['agree', 'Same probe?']
  ]
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of fields) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)

  // Inspector for a probe clicked in the scene (hidden until one is picked).
  const inspector = el('div', 'b3d-inspect')
  inspector.hidden = true
  const inspectHead = el('div', 'b3d-inspect-head')
  inspectHead.appendChild(el('span', 'b3d-inspect-title', ''))
  const clearBtn = el('button', 'b3d-btn b3d-inspect-clear', 'Clear')
  clearBtn.type = 'button'
  clearBtn.addEventListener('click', () => handlers.onClear && handlers.onClear())
  inspectHead.appendChild(clearBtn)
  inspector.appendChild(inspectHead)
  const inspectDl = el('dl', 'b3d-kv')
  const inspectRows = {}
  for (const [key, label] of [
    ['cam', 'Distance from camera'],
    ['radii', 'Distance from bunny (radii)'],
    ['share', 'Ground cell share (illustration)'],
    ['now', 'Nearest / stand-in now']
  ]) {
    inspectDl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    inspectDl.appendChild(dd)
    inspectRows[key] = dd
  }
  inspector.appendChild(inspectDl)
  root.appendChild(inspector)

  root.appendChild(el('p', 'b3d-caveat', 'Learned rule here is a direction stand-in, not the trained network.'))
  root.appendChild(el('p', 'b3d-verdict-line', 'Recorded run: ' + RUN.verdict + ' ' + RUN.passed + '/' + RUN.total + ' tiers'))
  container.appendChild(root)

  function update(data) {
    rows.nearest.textContent = 'probe ' + data.nearest
    rows.dist.textContent = data.distance.toFixed(2)
    rows.learned.textContent = 'probe ' + data.learned
    rows.agree.textContent = data.nearest === data.learned ? 'yes' : 'no'
    if (data.picked) {
      const p = data.picked
      inspector.hidden = false
      inspectHead.firstChild.textContent = 'Picked probe P' + p.index
      inspectRows.cam.textContent = p.camDistance.toFixed(2)
      inspectRows.radii.textContent = p.radii.toFixed(2)
      inspectRows.share.textContent = (p.share * 100).toFixed(1) + ' %'
      const flags = []
      flags.push(p.isNearest ? 'nearest' : 'not nearest')
      flags.push(p.isStandIn ? 'stand-in' : 'not stand-in')
      inspectRows.now.textContent = flags.join(' · ')
    } else {
      inspector.hidden = true
    }
  }

  function dispose() {
    root.remove()
  }

  return { update, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const fpsNode = el('span', 'b3d-status-item', '- fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · click a probe to inspect')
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
