import { BUCKETS } from '../config/dataset.js'
import { describeLevel } from '../systems/recursion.js'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Stage overlay: the split trace for the current view. Labelled as illustration on the page.
export function createReadout(container) {
  const root = el('aside', 'hud b3d-readout b3d-trace')
  root.setAttribute('aria-label', 'Recursion trace')
  const head = el('div', 'b3d-trace-head')
  head.appendChild(el('div', 'b3d-readout-title', 'Recursion trace'))
  head.appendChild(el('span', 'b3d-tag b3d-tag-illus', 'illustration'))
  root.appendChild(head)

  const dl = el('dl', 'b3d-kv')
  const viewRow = el('dd', '', '—')
  const depthRow = el('dd', '', '—')
  const nodesRow = el('dd', '', '—')
  const cellsRow = el('dd', '', '—')
  dl.appendChild(el('dt', '', 'View from'))
  dl.appendChild(viewRow)
  dl.appendChild(el('dt', '', 'Split levels'))
  dl.appendChild(depthRow)
  dl.appendChild(el('dt', '', 'Splits drawn'))
  dl.appendChild(nodesRow)
  dl.appendChild(el('dt', '', 'Cells'))
  dl.appendChild(cellsRow)
  root.appendChild(dl)

  const levelsHost = el('div', 'b3d-trace-levels')
  root.appendChild(levelsHost)

  // Picked-cell inspector: filled when a cell on the stage is clicked.
  const pickBox = el('div', 'b3d-pick')
  pickBox.hidden = true
  pickBox.appendChild(el('div', 'b3d-pick-title', 'Picked cell'))
  const pickHost = el('div', 'b3d-trace-levels')
  pickBox.appendChild(pickHost)
  root.appendChild(pickBox)

  root.appendChild(el('p', 'caveat', 'Stand-in splits, not the trained model. The recorded numbers are on the left.'))

  container.appendChild(root)

  function update({ bucket, depth, levels, cells }) {
    viewRow.textContent = BUCKETS[bucket] ? BUCKETS[bucket].label : '—'
    depthRow.textContent = String(depth)
    nodesRow.textContent = String(levels.reduce((n, nodes) => n + nodes.length, 0))
    cellsRow.textContent = String(cells.length)
    levelsHost.textContent = ''
    levels.forEach((nodes, i) => {
      const text = 'level ' + i + ' · ' + nodes.length + (nodes.length === 1 ? ' node: ' : ' nodes: ') + describeLevel(nodes)
      levelsHost.appendChild(el('div', 'b3d-level', text))
    })
  }

  function dispose() {
    root.remove()
  }

  function showPick(lines) {
    pickHost.textContent = ''
    for (const line of lines) pickHost.appendChild(el('div', 'b3d-level', line))
    pickBox.hidden = false
  }

  function clearPick() {
    pickBox.hidden = true
  }

  return { update, showPick, clearPick, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine —')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · the cells follow the side you look from')
  root.appendChild(engineNode)
  root.appendChild(hint)
  container.appendChild(root)

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    dispose() {
      root.remove()
    }
  }
}
