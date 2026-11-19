import { MESH_ROWS, TESTED_EXACT_PAIRS } from '../config/dataset.js'
import { THEMES } from '../config/constants.js'

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

const TESTED_SHARES = MESH_ROWS.map((m) => m.tested / TESTED_EXACT_PAIRS)
const SHARE_MIN = Math.min(...TESTED_SHARES)
const SHARE_MAX = Math.max(...TESTED_SHARES)

// Right-hand overlay: the 16 x 16 tile map of the current view and the counts for it.
export function createReadout(container) {
  let palette = THEMES.dark
  const root = el('aside', 'b3d-readout')
  root.appendChild(el('div', 'b3d-readout-title', 'Tile map, this view'))
  root.appendChild(
    el('p', 'b3d-readout-sub', '16 x 16 tiles, same field of view as the camera.')
  )

  const canvas = el('canvas', 'b3d-tiles')
  canvas.width = 200
  canvas.height = 200
  root.appendChild(canvas)
  const ctx = canvas.getContext('2d')

  const rows = {}
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of [
    ['kept', 'Exact pairs kept'],
    ['lit', 'Lights touching screen'],
    ['stand', 'Stand-in pairs tested'],
    ['selected', 'Selected light']
  ]) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '-')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)

  root.appendChild(
    el(
      'p',
      'b3d-readout-sub',
      'Measured learned lists test ' + (SHARE_MIN * 100).toFixed(1) + ' to ' + (SHARE_MAX * 100).toFixed(1) +
        ' % of the ' + TESTED_EXACT_PAIRS.toLocaleString('en-US') + ' pairs (gate_summary.md).'
    )
  )

  const legend = el('div', 'b3d-legend')
  legend.appendChild(el('span', 'b3d-legend-item', 'gold = exact test keeps a light'))
  legend.appendChild(el('span', 'b3d-legend-item', 'blue = tiles of the selected light'))
  legend.appendChild(el('span', 'b3d-legend-item', 'dashed = stand-in only (illustration)'))
  root.appendChild(legend)

  container.appendChild(root)

  function drawTiles(grid, frame, selected, learnedOn) {
    const size = canvas.width / grid
    ctx.clearRect(0, 0, canvas.width, canvas.height)
    ctx.fillStyle = palette.bg
    ctx.fillRect(0, 0, canvas.width, canvas.height)

    const exactCount = frame.exact.perTile
    const selTiles = selected >= 0 ? new Set(frame.exact.perLight[selected]) : null
    const standFor = new Set()
    if (learnedOn) {
      frame.learned.forEach((tiles) => tiles.forEach((t) => standFor.add(t)))
    }

    for (let t = 0; t < grid * grid; t++) {
      const i = t % grid
      const j = Math.floor(t / grid)
      const n = exactCount[t].length
      if (n > 0) {
        ctx.fillStyle = 'rgba(255, 212, 121, ' + Math.min(0.9, 0.3 + 0.12 * n).toFixed(2) + ')'
        ctx.fillRect(i * size, j * size, size, size)
      }
      if (standFor.has(t) && n === 0) {
        ctx.strokeStyle = palette.gate
        ctx.setLineDash([2, 2])
        ctx.lineWidth = 1
        ctx.strokeRect(i * size + 1, j * size + 1, size - 2, size - 2)
        ctx.setLineDash([])
      }
      if (selTiles && selTiles.has(t)) {
        ctx.strokeStyle = palette.accent
        ctx.lineWidth = 2
        ctx.strokeRect(i * size + 1, j * size + 1, size - 2, size - 2)
      }
    }

    ctx.strokeStyle = palette.line
    ctx.lineWidth = 1
    for (let k = 0; k <= grid; k++) {
      ctx.beginPath()
      ctx.moveTo(k * size, 0)
      ctx.lineTo(k * size, canvas.height)
      ctx.moveTo(0, k * size)
      ctx.lineTo(canvas.width, k * size)
      ctx.stroke()
    }
  }

  function update(info) {
    rows.kept.textContent = info.kept.toLocaleString('en-US') + ' of ' + TESTED_EXACT_PAIRS.toLocaleString('en-US')
    rows.lit.textContent = info.lit + ' of ' + info.lights
    rows.stand.textContent = info.stand.toLocaleString('en-US') + ' (not measured)'
    rows.selected.textContent =
      info.selected >= 0 ? 'light ' + info.selected + ', ' + info.selectedTiles + ' tiles' : 'none (click a light)'
  }

  function setTheme(name) {
    palette = THEMES[name] || THEMES.dark
  }

  function setVisible(on) {
    root.hidden = !on
  }

  function dispose() {
    root.remove()
  }

  return { update, drawTiles, setTheme, setVisible, dispose }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine -')
  const viewNode = el('span', 'b3d-status-item', 'view 1')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · click a light to select it')
  root.appendChild(engineNode)
  root.appendChild(viewNode)
  root.appendChild(hint)
  container.appendChild(root)

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    setView(n) {
      viewNode.textContent = 'view ' + n
    },
    dispose() {
      root.remove()
    }
  }
}
