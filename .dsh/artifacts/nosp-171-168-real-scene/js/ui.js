// Writes the recorded numbers into the page. Every percentage is (1 - ratio) x 100, rounded; the ratios and the
// frame times come from js/results.js only.
import {
  GATE_171,
  GATE_168,
  PIXELS_171_S10,
  PIXELS_168,
  WALK_171,
  WALK_168,
  SRC_171,
  SRC_168
} from './results.js'

const faster = (ratio) => Math.round((1 - ratio) * 100)

// "31 to 35" from a list of whole numbers (the smallest and the largest).
function span(values) {
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  return lo === hi ? String(lo) : lo + ' to ' + hi
}

// Plain text of one comparison: "36 % faster", or "62 % slower" when the ratio is above 1.
function compare(ratio) {
  if (ratio === null || ratio === undefined) return '-'
  if (ratio < 1) return faster(ratio) + ' % faster'
  return Math.round((ratio - 1) * 100) + ' % slower'
}

function el(tag, attrs, text) {
  const node = document.createElement(tag)
  for (const k of Object.keys(attrs || {})) node.setAttribute(k, attrs[k])
  if (text !== undefined) node.textContent = text
  return node
}

function card(big, lead, extra) {
  const box = el('div', { class: 'headline-card' })
  box.appendChild(el('div', { class: 'headline-num' }, big))
  box.appendChild(el('div', { class: 'headline-text' }, lead))
  if (extra) box.appendChild(el('div', { class: 'headline-extra' }, extra))
  return box
}

function table(headers, rows) {
  const wrap = el('div', { class: 'tbl-wrap' })
  const t = el('table', { class: 'tbl' })
  const thead = el('thead')
  const hr = el('tr')
  for (const h of headers) hr.appendChild(el('th', { scope: 'col' }, h))
  thead.appendChild(hr)
  t.appendChild(thead)
  const tbody = el('tbody')
  for (const row of rows) {
    const tr = el('tr')
    for (const cell of row) tr.appendChild(el('td', {}, cell))
    tbody.appendChild(tr)
  }
  t.appendChild(tbody)
  wrap.appendChild(t)
  return wrap
}

export function renderHeadlines(root) {
  const pctFrustum = GATE_171.map((g) => faster(g.medFrustum))
  const pctCareful = GATE_171.map((g) => faster(g.upFrustum))
  const pctDraw = GATE_171.map((g) => faster(g.medDraw))
  const pix = PIXELS_171_S10.map((p) => p.pixels.toFixed(1))
  root.appendChild(
    card(
      span(pctFrustum) + ' %',
      'faster than per-object frustum culling (the scene size where it does least)',
      'Careful end of the 95 % range: ' + span(pctCareful) + ' %'
    )
  )
  root.appendChild(card(span(pctDraw) + ' %', 'faster than drawing everything'))
  root.appendChild(
    card(
      Math.min(...pix.map(Number)).toFixed(1) + ' to ' + Math.max(...pix.map(Number)).toFixed(1) + ' %',
      'of visible pixels wrongly hidden, on the small scene (the cache answers)'
    )
  )
}

export function renderSecond(root) {
  const t145 = GATE_168.find((g) => g.arm === 't145')
  const pix = PIXELS_168.map((p) => p.pixels)
  root.appendChild(el('p', {}, 'Winner 168 stores a table per object (no network at all). Against frustum culling it is about ' +
    faster(t145.medFrustum) + ' % faster, with a careful end of about ' + faster(t145.upFrustum) + ' %. It wrongly hides ' +
    Math.min(...pix).toFixed(1) + ' to ' + Math.max(...pix).toFixed(1) + ' % of visible pixels. On the same walk-through, the caches of 171 were faster.'))
  root.appendChild(el('p', { class: 'second-fail' }, 'Its second arm, winner 147\'s table with bins, failed in the scene and is not used.'))
}

export function renderDetails(root) {
  root.appendChild(el('h4', {}, 'How the numbers were made'))
  root.appendChild(el('p', { class: 'details-lead' },
    'Frame time is all the work of one frame, every cost inside it. Each size is measured on the walk-through path set (four paths). ' +
    'Winner 171 has three cache arms; each is judged apart and passes when, at all three sizes, its frame time is below both frustum culling and drawing everything (median, and the 95 % range, over three seeds). ' +
    'The check of the baseline against itself stayed within 0.1 %. Result: 3 of 3 cache arms passed. Winner 168: 1 of 2 table arms passed (t145 passed, t147 failed).'))
  root.appendChild(el('p', { class: 'details-note' },
    'The percentages in these tables are per size; the headline above uses the gate medians, so they can differ by a point or two.'))

  for (const size of [10, 40, 160]) {
    root.appendChild(el('h4', {}, size + ' objects'))
    const rows171 = WALK_171[size]
    root.appendChild(el('p', { class: 'details-note' }, 'Winner 171, summary lines ' + rows171[0].line + ' to ' + rows171[rows171.length - 1].line))
    root.appendChild(table(
      ['Arm', 'Frame time (µs)', 'vs frustum culling', 'vs draw everything'],
      rows171.map((r) => [
        r.arm,
        r.us.toFixed(1),
        r.vsFrustum !== undefined ? compare(r.vsFrustum) : '-',
        r.vsDraw !== undefined ? compare(r.vsDraw) : '-'
      ])
    ))
    root.appendChild(el('p', { class: 'details-note' }, 'Winner 168 (summary lines ' + WALK_168[size][0].line + ' to ' + WALK_168[size][WALK_168[size].length - 1].line + ')'))
    root.appendChild(table(
      ['Arm', 'Frame time (µs)', 'vs frustum culling', 'vs draw everything'],
      WALK_168[size].map((r) => [
        r.arm,
        r.us.toFixed(1),
        r.vsFrustum !== undefined ? compare(r.vsFrustum) : '-',
        r.vsDraw !== undefined ? compare(r.vsDraw) : '-'
      ])
    ))
  }

  root.appendChild(el('h4', {}, 'Visible pixels wrongly hidden'))
  root.appendChild(table(
    ['Winner and arm', 'Scene size', 'Share of visible pixels'],
    [
      ...PIXELS_171_S10.map((p) => ['171, ' + p.arm, '10', p.pixels.toFixed(1) + ' %']),
      ...PIXELS_168.map((p) => ['168, t145', String(p.size), p.pixels.toFixed(1) + ' %'])
    ]
  ))

  root.appendChild(el('h4', {}, 'Limits'))
  const list = el('ul', { class: 'plain-list' })
  for (const text of [
    'The 3D scene is an illustration: simple boxes made of parts, not the real renderer or the real models. The counters follow the scene; they are not timings.',
    'No timing is taken on this page. Every frame time shown is from the recorded runs.',
    'The network of the cache arms is not run here; a miss is only counted.',
    'Only the walk-through path set is shown. The record has other path sets (slow, fast, in place) where the same arms also beat both baselines.',
    'Wrongly hidden parts and pixels are reported only; they do not decide any result.',
    'The recorded runs used an RTX 3080. Other machines will give other times.',
    'An earlier attempt (idea 167) was invalid because of a tool fault. Its numbers are not used here.'
  ]) {
    list.appendChild(el('li', {}, text))
  }
  root.appendChild(list)

  root.appendChild(el('h4', {}, 'Sources'))
  const dl = el('dl', { class: 'sources' })
  dl.appendChild(el('dt', {}, 'Winner 171'))
  dl.appendChild(el('dd', {}, SRC_171))
  dl.appendChild(el('dt', {}, 'Winner 168'))
  dl.appendChild(el('dd', {}, SRC_168))
  root.appendChild(dl)
}
