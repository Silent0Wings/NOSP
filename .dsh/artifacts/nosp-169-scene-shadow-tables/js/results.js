// Recorded measurements of winner 169 (full run, PASS 3 of 3). Nothing here is computed by the page except the
// percentages, which are (1 - ratio) x 100. Sources (repo paths):
//   winning_ideas/_output/169_scene_shadow_tables/full/07_summary/gate_summary.md
//     declared gate table: lines 13 to 15 (median and upper ends); fixed-sun rows: lines 32, 44, 56 (t_sun),
//     29, 41, 53 (shadow_all) for the triangle counts; moving-sun rows: lines 33 to 40, 45 to 52, 57 to 64.
//   winning_ideas/_output/169_scene_shadow_tables/full/03_tool/shadow_pixels_S10.log (lines 1 to 9)
//   winning_ideas/_output/169_scene_shadow_tables/full/03_tool/mixed_check.log (line 1)
//   winning_ideas/169_scene_shadow_tables/GRADUATION.md (gate, verdict)

export const RECORDED = {
  // Ratios of the table arm's shadow pass to the baseline, fixed sun, worst of three suns (gate_summary.md 13 to 15).
  // trianglesDrawn / trianglesAll: fixed sun, gate_summary.md rows 32/29, 44/41, 56/53.
  sizes: [
    {
      objects: 10,
      vsAll: 0.7148,
      vsFrustum: 0.5667,
      trianglesDrawn: 1471210,
      trianglesAll: 2258560
    },
    {
      objects: 40,
      vsAll: 0.733,
      vsFrustum: 0.5802,
      trianglesDrawn: 6086700,
      trianglesAll: 9174380
    },
    {
      objects: 160,
      vsAll: 0.7339,
      vsFrustum: 0.5801,
      trianglesDrawn: 25270300,
      trianglesAll: 38146900
    }
  ],
  // Moving sun, reported only (gate_summary.md lines 33 to 40, 45 to 52, 57 to 64), ratio to all casters.
  moving: [0.7114, 0.7243, 0.7287, 0.7258, 0.7222, 0.7285],
  // A/A control: the same arm timed twice (gate_summary.md 21 to 23): largest error 0.18 %, limit 0.25 %.
  aaErrorMax: 0.0018,
  aaLimit: 0.0025
}

export const pct = (ratio) => (1 - ratio) * 100

// Plain percentage text with one decimal, e.g. 28.5 %.
export function pctText(value) {
  return value.toFixed(1) + ' %'
}

function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

export function renderHeadlines(root) {
  const s = RECORDED.sizes
  const allLow = Math.min(...s.map((x) => pct(x.vsAll)))
  const allHigh = Math.max(...s.map((x) => pct(x.vsAll)))
  const frLow = Math.min(...s.map((x) => pct(x.vsFrustum)))
  const frHigh = Math.max(...s.map((x) => pct(x.vsFrustum)))
  const triLow = Math.min(...s.map((x) => (100 * x.trianglesDrawn) / x.trianglesAll))
  const triHigh = Math.max(...s.map((x) => (100 * x.trianglesDrawn) / x.trianglesAll))
  const cards = [
    [Math.round(allLow) + ' % to ' + Math.round(allHigh) + ' %', 'faster shadow pass than drawing all casters, at 10, 40 and 160 objects.'],
    [Math.round(frLow) + ' % to ' + Math.round(frHigh) + ' %', 'faster than a tuned light-frustum test. That test is the weaker baseline here, because a sun over the whole scene keeps every group.'],
    [Math.round(triLow) + ' % to ' + Math.round(triHigh) + ' %', 'of the triangles are drawn into the shadow map.']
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
      'Condition: this is with a fixed sun. Then each object keeps one stored list, and the lookup does work only when the sun moves. With a sun that moves 0.1 or 1 degree per frame, the gain is about the same (reported only).'
    )
  )
}

export function renderDetails(root) {
  root.replaceChildren()

  root.append(el('h4', '', 'Table per scene size (recorded, fixed sun)'))
  const wrap = el('div', 'tbl-wrap')
  const table = el('table', 'tbl')
  const head = el('tr')
  for (const h of ['Objects', 'Faster than all casters', 'Faster than tuned frustum', 'Triangles drawn']) head.append(el('th', '', h))
  const thead = el('thead')
  thead.append(head)
  const tbody = el('tbody')
  for (const x of RECORDED.sizes) {
    const row = el('tr')
    row.append(
      el('td', '', String(x.objects)),
      el('td', '', pctText(pct(x.vsAll))),
      el('td', '', pctText(pct(x.vsFrustum))),
      el('td', '', pctText((100 * x.trianglesDrawn) / x.trianglesAll))
    )
    tbody.append(row)
  }
  table.append(thead, tbody)
  wrap.append(table)
  root.append(wrap)
  root.append(
    el(
      'p',
      'details-note',
      'Faster = (1 - ratio) x 100 %, with the ratio of the median shadow pass time. Triangles drawn = triangles of the table arm divided by all triangles of the casters, fixed sun.'
    )
  )

  root.append(el('h4', '', 'The gate'))
  root.append(
    el(
      'p',
      'details-lead',
      'Declared by the owner: with a fixed sun, the table must beat both drawing all casters and the tuned frustum test at 10, 40 and 160 objects, for the worst of three suns. The full run passed 3 of 3. The control (the same arm timed twice) differed by at most 0.18 %, limit 0.25 %.'
    )
  )

  root.append(el('h4', '', 'Conditions'))
  root.append(
    list([
      'Fixed sun: each object keeps one stored list. Nothing is looked up again while the sun stays in its row.',
      'Moving sun at 0.1 and 1 degree per frame: the gain is about 27 % to 29 % again. Reported only, it decides nothing.',
      'A moving sun at 160 objects shows a few wrongly dropped groups in one run (0.25, as the summary reports them). Reported only.'
    ])
  )

  root.append(el('h4', '', 'Checks'))
  root.append(
    list([
      'Small scene (10 objects): the table arm writes the same shadow map as the full scene, 0 differing texels, 0 wrongly dropped casters, for all three suns.',
      'Mixed meshes: every object reads its own table row, 0 differing.',
      'Stored tables, 200 random sun directions per mesh: between 0 and 23 groups wrongly dropped per mesh. Reported only, not a criterion.'
    ])
  )

  root.append(el('h4', '', 'Limits'))
  root.append(
    list([
      'The 3D scene is an illustration: one block of parts per object, one simple rule. The numbers are the idea\'s own tool on real meshes.',
      'Measured on an NVIDIA RTX 3080 Laptop GPU, OpenGL 4.3. The time counts the table lookup and the draw hand-off as well.',
      'One far sun only in the gate. Winners 146 and 162 are not changed.'
    ])
  )

  root.append(el('p', 'details-note', 'Sources: winning_ideas/169_scene_shadow_tables/GRADUATION.md and winning_ideas/_output/169_scene_shadow_tables/full/07_summary/gate_summary.md.'))
}

function list(items) {
  const ul = el('ul', 'plain-list')
  for (const t of items) ul.append(el('li', '', t))
  return ul
}
