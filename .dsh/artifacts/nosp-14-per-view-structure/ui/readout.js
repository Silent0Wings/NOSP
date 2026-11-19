import { RUN, ENTRANTS } from '../config/dataset.js'
import { ENTRANTS as REC_NAMES, COUNTED, WINNERS, COSTS } from '../config/winners.js'

// The SAH reference tree among the counted entrants (flatbvh-sah).
const SAH_K = COUNTED.findIndex((e) => REC_NAMES[e] === 'flatbvh-sah')

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Overlay on the 3-D stage. It reports the live camera direction, the nearest recorded pose,
// and says plainly what the recorded data can and cannot answer for that one view.
export function createReadout(container) {
  const root = el('aside', 'b3d-readout')
  root.appendChild(el('div', 'b3d-readout-title', 'This view'))

  const rows = {}
  const dl = el('dl', 'b3d-kv')
  for (const [key, label] of [
    ['az', 'Azimuth'],
    ['el', 'Elevation'],
    ['pose', 'Nearest pose'],
    ['off', 'Off by'],
    ['win', 'Winner here'],
    ['wcost', 'Winner cost'],
    ['scost', 'SAH tree cost'],
    ['gain', 'Winner vs SAH']
  ]) {
    dl.appendChild(el('dt', '', label))
    const dd = el('dd', '', '—')
    dl.appendChild(dd)
    rows[key] = dd
  }
  root.appendChild(dl)

  root.appendChild(
    el(
      'p',
      'b3d-caveat',
      'Measured for the nearest recorded view (winner and costs from config/winners.js). SAH tree = flatbvh-sah.'
    )
  )

  const shares = el('div', 'b3d-legend')
  shares.appendChild(el('span', 'b3d-legend-title', 'Winners across all ' + RUN.poses.toLocaleString('en-US') + ' views'))
  for (const e of ENTRANTS.filter((x) => x.wins > 0).sort((a, b) => b.wins - a.wins)) {
    shares.appendChild(el('span', 'b3d-legend-item', e.name + ' ' + e.share.toFixed(2) + ' %'))
  }
  root.appendChild(shares)

  container.appendChild(root)

  return {
    update(data) {
      rows.az.textContent = data.azimuth.toFixed(1) + '°'
      rows.el.textContent = data.elevation.toFixed(1) + '°'
      rows.pose.textContent = data.index === null ? '—' : '#' + data.index
      rows.off.textContent = data.angleDeg === null ? '—' : data.angleDeg.toFixed(2) + '°'
      if (data.index === null || data.index === undefined || data.index >= WINNERS.length) {
        rows.win.textContent = rows.wcost.textContent = rows.scost.textContent = rows.gain.textContent = '—'
        return
      }
      const w = WINNERS[data.index]
      const costs = COSTS[data.index]
      const wk = COUNTED.indexOf(w)
      const wc = wk >= 0 ? costs[wk] : null
      const sc = SAH_K >= 0 ? costs[SAH_K] : null
      rows.win.textContent = REC_NAMES[w]
      rows.wcost.textContent = wc === null ? '—' : wc.toLocaleString('en-US', { maximumFractionDigits: 0 })
      rows.scost.textContent = sc === null ? '—' : sc.toLocaleString('en-US', { maximumFractionDigits: 0 })
      rows.gain.textContent = wc === null || sc === null ? '—' : ((1 - wc / sc) * 100).toFixed(1) + ' % cheaper'
    },
    dispose() {
      root.remove()
    }
  }
}

export function createStatusBar(container) {
  const root = el('div', 'b3d-status')
  const engineNode = el('span', 'b3d-status-item', 'engine —')
  const fpsNode = el('span', 'b3d-status-item', '— fps')
  const hint = el('span', 'b3d-status-hint', 'drag to orbit · scroll to zoom · dots = recorded view directions')
  root.appendChild(engineNode)
  root.appendChild(fpsNode)
  root.appendChild(hint)
  container.appendChild(root)

  let frames = 0
  let last = performance.now()

  return {
    setEngine(text) {
      engineNode.textContent = 'engine ' + text
    },
    tick() {
      frames += 1
      const now = performance.now()
      if (now - last >= 1000) {
        fpsNode.textContent = Math.round((frames * 1000) / (now - last)) + ' fps'
        frames = 0
        last = now
      }
    },
    dispose() {
      root.remove()
    }
  }
}
