// Recorded measurements of winner 175 (full run, PASS 2 of 2). The page computes only percentages: (1 - ratio) x 100.
// Source (repo path): winning_ideas/_output/175_scene_combined/full/06_summary/gate_summary.md
//   Gate table "Gate: one verdict per combined arm"; table "walk_through" (frame time and "vs plain" / "vs all_all"
//   per size and arm); table "Is the whole more than its best part?"; table "Wrongly hidden parts and pixels";
//   section "Limits". Also winning_ideas/175_scene_combined/GRADUATION.md.
// Frame = the sun's shadow pass plus the shaded camera pass, every cost inside. Walk-through mix, fixed sun.

export const SIZES = [10, 40, 160]

// Frame time in microseconds per size and arm, and each arm's ratio to plain (the "vs plain" column).
export const WALK = {
  10: {
    plain: { us: 482.4 }, only_169: { us: 392.5, vsPlain: 0.8122 }, only_171: { us: 428.4, vsPlain: 0.8815 },
    comb_a: { us: 337.1, vsPlain: 0.6932, vsAll: 0.5947 }, comb_b: { us: 365.8, vsPlain: 0.76, vsAll: 0.6498 }
  },
  40: {
    plain: { us: 1763.2 }, only_169: { us: 1421.7, vsPlain: 0.8062 }, only_171: { us: 1552.0, vsPlain: 0.878 },
    comb_a: { us: 1210.9, vsPlain: 0.6804, vsAll: 0.5598 }, comb_b: { us: 1325.4, vsPlain: 0.7518, vsAll: 0.6127 }
  },
  160: {
    plain: { us: 6531.4 }, only_169: { us: 5105.4, vsPlain: 0.7838 }, only_171: { us: 5942.7, vsPlain: 0.9077 },
    comb_a: { us: 4524.1, vsPlain: 0.6852, vsAll: 0.5218 }, comb_b: { us: 4883.5, vsPlain: 0.7485, vsAll: 0.564 }
  }
}

// Gate table: worst size, median and 95 % upper end of the ratio.
export const GATE = {
  comb_a: { medPlain: 0.6998, hiPlain: 0.7261, medAll: 0.6065, hiAll: 0.6249 },
  comb_b: { medPlain: 0.7629, hiPlain: 0.7681, medAll: 0.6516, hiAll: 0.6795 }
}

// "Is the whole more than its best part?" (median of the ratio, per size 10, 40, 160).
export const WHOLE = {
  comb_a: { only_171: [0.7964, 0.7843, 0.7662], only_169: [0.8533, 0.8495, 0.8825] },
  comb_b: { only_171: [0.8673, 0.8638, 0.8255], only_169: [0.9367, 0.9382, 0.9556] }
}

// Wrongly hidden visible pixels (share of visible pixels), reported only.
export const HIDDEN_PIXELS = { comb_a: 0.089, comb_b: 5.207 }

export const faster = (ratio) => (1 - ratio) * 100
const round = (v) => Math.round(v)
const one = (v) => v.toFixed(1)

export const ARM_LABEL = {
  plain: 'Plain',
  only_169: 'Sun table only',
  only_171: 'Cache only',
  comb_a: 'Both (caches + sun table)',
  comb_b: 'Stored table + sun table'
}
export const METER_ORDER = ['plain', 'only_169', 'only_171', 'comb_a', 'comb_b']

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

function span(values) {
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  return lo === hi ? String(lo) : lo + ' to ' + hi
}

function list(items) {
  const ul = el('ul', 'plain-list')
  for (const t of items) ul.append(el('li', '', t))
  return ul
}

function fmtMs(us) {
  return us >= 1000 ? (us / 1000).toFixed(2) + ' ms' : Math.round(us) + ' µs'
}

export function renderHeadlines(root) {
  const a = SIZES.map((s) => round(faster(WALK[s].comb_a.vsPlain)))
  const b = SIZES.map((s) => round(faster(WALK[s].comb_b.vsPlain)))
  const all = SIZES.map((s) => round(faster(WALK[s].comb_a.vsAll)))
  const cards = [
    [round(faster(GATE.comb_a.medPlain)) + ' %', 'faster frame than the plain pipeline with both savings, at 10, 40 and 160 objects (' + span(a) + ' % per size). Careful end: ' + round(faster(GATE.comb_a.hiPlain)) + ' %.'],
    [round(faster(GATE.comb_b.medPlain)) + ' %', 'faster than plain with a stored table instead of the caches (' + span(b) + ' % per size).'],
    [round(faster(GATE.comb_a.medAll)) + ' %', 'faster than drawing everything in both passes (' + span(all) + ' % per size).'],
    [span(WHOLE.comb_a.only_169.map((r) => round(faster(r)))) + ' %', 'faster than the sun table alone, and ' + span(WHOLE.comb_a.only_171.map((r) => round(faster(r)))) + ' % faster than the caches alone. Together beats the best part.']
  ]
  root.replaceChildren()
  for (const [num, text] of cards) {
    const card = el('div', 'headline-card')
    card.append(el('div', 'headline-num', num), el('div', 'headline-text', text))
    root.append(card)
  }
  root.append(
    el(
      'p',
      'condition',
      'Condition: a camera walking through the objects with a fixed sun, the whole frame timed (sun pass plus shaded camera pass). Wrongly hidden visible pixels with the caches: ' + HIDDEN_PIXELS.comb_a.toFixed(2) + ' %.'
    )
  )
}

// The bar meter: recorded frame times for one scene size; the chosen arm is highlighted.
export function renderMeter(root, size, recordedArm) {
  const data = WALK[size]
  const max = Math.max(...METER_ORDER.map((k) => data[k].us))
  root.replaceChildren()
  for (const key of METER_ORDER) {
    const d = data[key]
    const row = el('div', 'meter-row' + (key === recordedArm ? ' on' : ''))
    const track = el('div', 'meter-track')
    const bar = el('span', 'meter-bar')
    bar.style.width = ((100 * d.us) / max).toFixed(1) + '%'
    const val = el('span', 'meter-val', fmtMs(d.us) + (d.vsPlain ? ' · ' + round(faster(d.vsPlain)) + ' % faster' : ''))
    track.append(bar, val)
    row.append(el('div', 'meter-name', ARM_LABEL[key]), track)
    root.append(row)
  }
}

export function renderDetails(root) {
  root.replaceChildren()

  root.append(el('h4', '', 'Per scene size (recorded, walk-through, fixed sun)'))
  const wrap = el('div', 'tbl-wrap')
  const t = el('table', 'tbl')
  const hr = el('tr')
  for (const h of ['Objects', 'Arm', 'Frame time', 'Faster than plain']) hr.append(el('th', '', h))
  const thead = el('thead')
  thead.append(hr)
  const tbody = el('tbody')
  for (const s of SIZES) {
    for (const key of METER_ORDER) {
      const d = WALK[s][key]
      const row = el('tr')
      row.append(el('td', '', String(s)), el('td', '', ARM_LABEL[key]), el('td', '', fmtMs(d.us)), el('td', '', d.vsPlain ? one(faster(d.vsPlain)) + ' %' : '-'))
      tbody.append(row)
    }
  }
  t.append(thead, tbody)
  wrap.append(t)
  root.append(wrap)
  root.append(el('p', 'details-note', 'Faster = (1 - ratio) x 100 %, with the ratio from the summary column "vs plain". Frame time is the median of the summary.'))

  root.append(el('h4', '', 'Is the whole more than its best part?'))
  const wrap2 = el('div', 'tbl-wrap')
  const t2 = el('table', 'tbl')
  const h2 = el('tr')
  for (const h of ['Combined arm', 'Compared with', '10 objects', '40 objects', '160 objects']) h2.append(el('th', '', h))
  const th2 = el('thead')
  th2.append(h2)
  const tb2 = el('tbody')
  for (const [arm, label] of [['comb_a', 'Both (caches + sun table)'], ['comb_b', 'Stored table + sun table']]) {
    for (const [single, sl] of [['only_169', 'sun table alone'], ['only_171', 'caches alone']]) {
      const row = el('tr')
      row.append(el('td', '', label), el('td', '', sl))
      for (const r of WHOLE[arm][single]) row.append(el('td', '', one(faster(r)) + ' % faster'))
      tb2.append(row)
    }
  }
  t2.append(th2, tb2)
  wrap2.append(t2)
  root.append(wrap2)
  root.append(el('p', 'details-note', 'Reported only; it is not part of the gate. Median of the frame time ratio, walk-through, fixed sun.'))

  root.append(el('h4', '', 'The gate'))
  root.append(
    el(
      'p',
      'details-lead',
      'Declared by the owner: a combined arm passes when, at 10, 40 and 160 objects, its whole frame is below both the plain pipeline and drawing everything in both passes, median and 95 % upper end, worst of three suns. Both arms passed (2 of 2). Worst size: with the caches, ' +
        one(faster(GATE.comb_a.medPlain)) + ' % faster than plain (careful end ' + one(faster(GATE.comb_a.hiPlain)) + ' %) and ' + one(faster(GATE.comb_a.medAll)) + ' % faster than drawing everything (careful end ' + one(faster(GATE.comb_a.hiAll)) + ' %). With the stored table, ' +
        one(faster(GATE.comb_b.medPlain)) + ' % faster than plain (careful end ' + one(faster(GATE.comb_b.hiPlain)) + ' %). The control (plain timed twice) differed by at most 0.04 % (limit 0.25 %).'
    )
  )

  root.append(el('h4', '', 'Checks'))
  root.append(
    list([
      'Wrongly hidden visible pixels: ' + HIDDEN_PIXELS.comb_a.toFixed(2) + ' % with the caches, ' + HIDDEN_PIXELS.comb_b.toFixed(1) + ' % with the stored table. Reported only, not a criterion.',
      'The sun list does not depend on the camera: 0 differing, and 1,356 off-screen object-frames were still drawn into the shadow map (small scene).',
      'Camera lists and sun casters of every arm match their own references: 0 differing.'
    ])
  )

  root.append(el('h4', '', 'Limits'))
  root.append(
    list([
      'The shadow bias is a constant and not tuned, the same for every arm, so the picture shows some self-shadowing. It does not change which arm is faster.',
      'The sun is fixed in the gate (one sun per seed). A moving sun is not in this gate.',
      'The stored table (winner 168) wrongly hides far more visible pixels than the caches (winner 171).',
      'Only the whole frame is timed, not each pass; GPU memory is not measured.',
      'Measured on an NVIDIA RTX 3080 Laptop GPU. The 3D scene here is an illustration with one simple rule per list; the bars use recorded times.'
    ])
  )
  root.append(el('p', 'details-note', 'Sources: winning_ideas/175_scene_combined/GRADUATION.md and winning_ideas/_output/175_scene_combined/full/06_summary/gate_summary.md.'))
}
