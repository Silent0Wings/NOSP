// Inline SVG charts. No library. Colours come from CSS classes (theme tokens), not attributes.
const NS = 'http://www.w3.org/2000/svg'

function node(tag, attrs, cls, text) {
  const n = document.createElementNS(NS, tag)
  for (const k of Object.keys(attrs || {})) n.setAttribute(k, String(attrs[k]))
  if (cls) n.setAttribute('class', cls)
  if (text !== undefined) n.textContent = text
  return n
}

// Ratio chart: classifier / SAH per seed with 95 % CI bars and the gate line at 1.0.
// groups: [{ label, rows: [{ label, value, lo, hi }] }]. Every number is passed in from config/dataset.js.
export function ratioChart(groups, ariaLabel) {
  const W = 340
  const H = 214
  const padL = 46
  const padR = 10
  const padT = 22
  const padB = 56
  const yMin = 0.984
  const yMax = 1.002
  const yAt = (v) => padT + ((yMax - v) / (yMax - yMin)) * (H - padT - padB)
  const svg = node('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': ariaLabel }, 'r-chart')

  for (const t of [0.985, 0.99, 0.995, 1]) {
    svg.appendChild(node('line', { x1: padL, x2: W - padR, y1: yAt(t), y2: yAt(t) }, 'r-grid'))
    svg.appendChild(node('text', { x: padL - 5, y: yAt(t) + 3, 'text-anchor': 'end' }, 'r-axis', t.toFixed(3)))
  }
  svg.appendChild(node('text', { x: padL, y: 12 }, 'r-axis', 'classifier / SAH, counted cost (lower is cheaper)'))

  const total = groups.reduce((n, g) => n + g.rows.length, 0)
  const slot = (W - padL - padR) / total
  let i = 0
  for (const g of groups) {
    const startX = padL + slot * i
    for (const r of g.rows) {
      const cx = padL + slot * (i + 0.5)
      svg.appendChild(node('line', { x1: cx, x2: cx, y1: yAt(r.lo), y2: yAt(r.hi) }, 'r-ci'))
      svg.appendChild(node('line', { x1: cx - 4, x2: cx + 4, y1: yAt(r.lo), y2: yAt(r.lo) }, 'r-ci'))
      svg.appendChild(node('line', { x1: cx - 4, x2: cx + 4, y1: yAt(r.hi), y2: yAt(r.hi) }, 'r-ci'))
      const dot = node('circle', { cx: cx, cy: yAt(r.value), r: 3.5 }, 'r-dot')
      dot.appendChild(node('title', {}, null, g.label + ' · ' + r.label + ': ' + r.value.toFixed(5) + ' (95 % CI ' + r.lo.toFixed(5) + ' to ' + r.hi.toFixed(5) + ')'))
      svg.appendChild(dot)
      svg.appendChild(node('text', { x: cx, y: yAt(r.hi) - 7, 'text-anchor': 'middle' }, 'r-val', r.value.toFixed(4)))
      svg.appendChild(node('text', { x: cx, y: H - padB + 13, 'text-anchor': 'middle' }, 'r-axis', r.label))
      i++
    }
    const endX = padL + slot * i
    svg.appendChild(node('text', { x: (startX + endX) / 2, y: H - padB + 32, 'text-anchor': 'middle' }, 'r-group', g.label))
  }

  svg.appendChild(node('line', { x1: padL, x2: W - padR, y1: yAt(1), y2: yAt(1) }, 'r-gate'))
  svg.appendChild(node('text', { x: W - padR, y: yAt(1) - 4, 'text-anchor': 'end' }, 'r-gate-label', 'gate 1.000 = SAH'))
  return svg
}

// Horizontal bar chart. rows: [{ label, count, isConst }]; total = number of views (for the percentage).
export function barChart(rows, total, ariaLabel) {
  const W = 340
  const labelW = 110
  const rowH = 22
  const barMax = W - labelW - 70
  const H = rows.length * rowH + 4
  const svg = node('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': ariaLabel }, 'r-chart')
  rows.forEach((r, k) => {
    const y = k * rowH + 4
    svg.appendChild(node('text', { x: 0, y: y + 11 }, 'r-axis', r.label))
    const w = (r.count / total) * barMax
    const bar = node('rect', { x: labelW, y: y, width: Math.max(1, w), height: 14, rx: 3 }, r.isConst ? 'r-bar r-bar-const' : 'r-bar')
    bar.appendChild(node('title', {}, null, r.label + ': ' + r.count + ' views (' + ((r.count / total) * 100).toFixed(1) + ' %)'))
    svg.appendChild(bar)
    svg.appendChild(node('text', { x: labelW + w + 5, y: y + 11 }, 'r-val', r.count + ' (' + ((r.count / total) * 100).toFixed(1) + ' %)'))
  })
  return svg
}
