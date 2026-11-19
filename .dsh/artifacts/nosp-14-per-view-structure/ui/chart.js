import { WINNER_COLORS } from '../config/constants.js'
import { ENTRANTS as REC_NAMES } from '../config/winners.js'

// Inline SVG chart (no library). X = azimuth of the view direction (degrees, page convention).
// Y = composite cost on a log10 scale. Filled dots = measured winner cost, hollow = flatbvh-sah.
// Hover a dot for its exact value (SVG title tooltip).
const W = 300
const H = 170
const PAD = { l: 46, r: 8, t: 10, b: 30 }

function el(tag, attrs, text) {
  const node = document.createElementNS('http://www.w3.org/2000/svg', tag)
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v))
  if (text !== undefined) node.textContent = text
  return node
}

function cost(v) {
  return v.toLocaleString('en-US', { maximumFractionDigits: 0 })
}

export function createAzimuthChart(container) {
  const root = document.createElement('figure')
  root.className = 'b3d-chart'
  const title = document.createElement('figcaption')
  title.className = 'b3d-chart-title'
  title.textContent = 'Cost along azimuth (measured)'
  const sub = document.createElement('div')
  sub.className = 'b3d-chart-sub'
  root.appendChild(title)
  root.appendChild(sub)
  const svg = el('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'per-view cost of the winner and of flatbvh-sah along azimuth' })
  root.appendChild(svg)
  container.appendChild(root)

  const x0 = PAD.l
  const x1 = W - PAD.r
  const y0 = PAD.t
  const y1 = H - PAD.b

  return {
    update(band) {
      svg.textContent = ''
      sub.textContent = 'elevation ' + band.e0.toFixed(1) + '° ± ' + band.halfDeg + '° · ' + band.points.length + ' recorded views'
      const pts = band.points.filter((p) => p.wcost !== null && p.scost !== null)
      if (pts.length === 0) {
        svg.appendChild(el('text', { x: W / 2, y: H / 2, 'text-anchor': 'middle', class: 'b3d-chart-axis' }, 'no costs in this band'))
        return
      }
      const logs = pts.flatMap((p) => [Math.log10(p.wcost), Math.log10(p.scost)])
      const lo = Math.floor(Math.min(...logs))
      const hi = Math.ceil(Math.max(...logs))
      const yOf = (v) => y1 - ((Math.log10(v) - lo) / (hi - lo || 1)) * (y1 - y0)
      const xOf = (az) => x0 + (az / 360) * (x1 - x0)

      for (let e = lo; e <= hi; e++) {
        const y = yOf(Math.pow(10, e))
        svg.appendChild(el('line', { x1: x0, x2: x1, y1: y, y2: y, class: 'b3d-chart-grid' }))
        svg.appendChild(el('text', { x: x0 - 5, y: y + 3, 'text-anchor': 'end', class: 'b3d-chart-axis' }, '10^' + e))
      }
      for (const a of [0, 90, 180, 270, 360]) {
        svg.appendChild(el('text', { x: xOf(a), y: y1 + 13, 'text-anchor': 'middle', class: 'b3d-chart-axis' }, a + '°'))
      }
      svg.appendChild(el('text', { x: (x0 + x1) / 2, y: H - 4, 'text-anchor': 'middle', class: 'b3d-chart-axis' }, 'azimuth of the view direction'))
      svg.appendChild(el('text', { x: 10, y: (y0 + y1) / 2, 'text-anchor': 'middle', transform: 'rotate(-90 10 ' + (y0 + y1) / 2 + ')', class: 'b3d-chart-axis' }, 'composite cost (log)'))
      svg.appendChild(el('line', { x1: x0, x2: x0, y1: y0, y2: y1, class: 'b3d-chart-axis-line' }))
      svg.appendChild(el('line', { x1: x0, x2: x1, y1: y1, y2: y1, class: 'b3d-chart-axis-line' }))

      for (const p of pts) {
        const dot = el('circle', { cx: xOf(p.az), cy: yOf(p.scost), r: 2.2, class: 'b3d-chart-sah' })
        dot.appendChild(el('title', null, 'flatbvh-sah · cost ' + cost(p.scost) + ' · view at ' + p.az.toFixed(1) + '°'))
        svg.appendChild(dot)
      }
      for (const p of pts) {
        const dot = el('circle', { cx: xOf(p.az), cy: yOf(p.wcost), r: 2.6, fill: WINNER_COLORS[p.winner] || '#fff', class: 'b3d-chart-winner' })
        dot.appendChild(
          el('title', null, (REC_NAMES[p.winner] || 'winner') + ' · cost ' + cost(p.wcost) + ' · view at ' + p.az.toFixed(1) + '°')
        )
        svg.appendChild(dot)
      }
      const mx = xOf(band.markerAz)
      svg.appendChild(el('line', { x1: mx, x2: mx, y1: y0, y2: y1, class: 'b3d-chart-marker' }))
      svg.appendChild(el('text', { x: mx + 3, y: y0 + 9, class: 'b3d-chart-axis b3d-chart-now' }, 'current view'))
    }
  }
}
