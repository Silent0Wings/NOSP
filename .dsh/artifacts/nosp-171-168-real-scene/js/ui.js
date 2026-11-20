// Writes the recorded numbers into the page. Every percentage is (1 - ratio) x 100, rounded; the ratios and the
// frame times come from js/results.js only.
import {
  GATE_171,
  GATE_168,
  PIXELS_171_S10,
  PIXELS_168,
  WALK_171,
  WALK_168,
  GATE_174,
  SRC_171,
  SRC_168,
  SRC_174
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

// Third result: winner 174. The condition comes first, then the numbers from GATE_174 (line 13 to 15 and 23 to 25 of its summary).
export function renderThird(root) {
  const g = (size) => GATE_174.find((r) => r.size === size)
  const f = [10, 40, 160].map((s) => faster(g(s).medFrustum))
  const fc = [10, 40, 160].map((s) => faster(g(s).upFrustum))
  root.appendChild(el('p', { class: 'third-cond' }, 'It pays only in large scenes.'))
  root.appendChild(el('p', {}, 'Winner 174 keeps winner 168\'s stored table per object. The triangles of each kept group are sorted into bins by the way they face, and one pass on the graphics card per frame switches off the bins that face away from the camera. The processor does no work per bin.'))
  root.appendChild(el('p', {}, 'Against per-object frustum culling it is about ' + f.join(' %, ') + ' % faster at 10, 40 and 160 objects (careful ends: ' + fc.join(' %, ') + ' %).'))
  root.appendChild(el('p', {}, 'Against winner 168\'s stored table alone it is about ' + compare(g(10).medT145) + ' at 10 objects, about ' + compare(g(40).medT145) + ' at 40 objects (not certain: the careful end is ' + compare(g(40).upT145) + ') and about ' + compare(g(160).medT145) + ' at 160 objects.'))
  root.appendChild(el('p', { class: 'second-fail' }, 'An earlier arm with the same bins, tested on the processor, failed in the scene (see the second result above).'))
}

export function renderDetails(root) {
  root.appendChild(el('h4', {}, 'How the numbers were made'))
  root.appendChild(el('p', { class: 'details-lead' },
    'Frame time is all the work of one frame, every cost inside it. Each size is measured on the walk-through path set (four paths). ' +
    'Winner 171 has three cache arms; each is judged apart and passes when, at all three sizes, its frame time is below both frustum culling and drawing everything (median, and the 95 % range, over three seeds). ' +
    'The check of the baseline against itself stayed within 0.1 %. Result: 3 of 3 cache arms passed. Winner 168: 1 of 2 table arms passed (t145 passed, t147 failed). ' +
    'Winner 174: the GPU bin arm passed at all three sizes (PASS 3 of 3), graduated by the owner as a conditional win.'))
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

  root.appendChild(el('h4', {}, 'Winner 174, the GPU bin test (walk-through mix, median and careful end)'))
  root.appendChild(table(
    ['Size', 'vs frustum culling', 'vs the table alone (168)'],
    GATE_174.map((r) => [
      r.size + ' objects',
      compare(r.medFrustum) + ' (careful end ' + compare(r.upFrustum) + ')',
      compare(r.medT145) + ' (careful end ' + compare(r.upT145) + ')'
    ])
  ))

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
  dl.appendChild(el('dt', {}, 'Winner 174'))
  dl.appendChild(el('dd', {}, SRC_174))
  root.appendChild(dl)
}
