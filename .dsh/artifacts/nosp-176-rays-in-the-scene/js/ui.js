// Text and tables from the recorded counts (js/results.js). Nothing here is measured in the browser.
import { RESULTS } from './results.js'
import { ARMS, SIZES } from './config.js'

export function caseKey(size, sunIndex) {
  return 'S' + size + '_sun' + (sunIndex + 1)
}

export function caseOf(size, sunIndex) {
  return RESULTS.cases[caseKey(size, sunIndex)]
}

// A gain in % of the cost: positive = the rule is cheaper. Plain words.
export function gainWords(g) {
  const v = Math.abs(g).toFixed(2)
  if (g > 0) return v + ' % cheaper'
  if (g < 0) return v + ' % dearer'
  return 'the same'
}

function fixed(v, n) {
  return Number(v).toFixed(n)
}

export function renderHeadlines(el) {
  const p = RESULTS.pooled
  const r1 = p.range.sah_default
  const r2 = p.range.best_panel
  el.innerHTML = ''
  const cards = [
    {
      num: fixed(p.gainTotal.best_panel, 2).replace('-', '') + ' %',
      text:
        'MORE shadow-ray cost than the best fixed tree for each mesh, the strongest baseline (range ' +
        fixed(-r2[1], 2) + ' to ' + fixed(-r2[0], 2) + ' %). Not cheaper: the topic rests.',
      extra: null
    },
    {
      num: fixed(p.gainTotal.sah_default, 2) + ' %',
      text:
        'cheaper than the default tree (range ' + fixed(r1[0], 2) + ' to ' + fixed(r1[1], 2) +
        ' %). Against the best fixed tree, that gain is gone.',
      extra: null
    }
  ]
  for (const c of cards) {
    const card = document.createElement('div')
    card.className = 'headline-card'
    const n = document.createElement('div')
    n.className = 'headline-num'
    n.textContent = c.num
    const t = document.createElement('div')
    t.className = 'headline-text'
    t.textContent = c.text
    card.appendChild(n)
    card.appendChild(t)
    el.appendChild(card)
  }
}

// The counter for one size, sun and tree arm. Box tests are the recorded counts; the cost line is the record's cost
// (box tests plus triangle tests times 1.2); the gain is the rule's recorded gain against the chosen tree.
export function counterValues(size, sunIndex, armKey) {
  const c = caseOf(size, sunIndex)
  const rows = ARMS.map((a) => ({
    key: a.key,
    label: a.label,
    box: c.arms[a.key].box,
    cost: c.arms[a.key].cost
  }))
  const chosen = rows.find((r) => r.key === armKey)
  let line
  if (armKey === 'rule75_sun') {
    line = 'This is the rule itself.'
  } else {
    const g = c.gain[armKey]
    line = 'The rule is ' + gainWords(g) + ' than this tree (recorded, cost).'
  }
  return { rows, chosen, line, hitShare: c.hitShare, occluded: c.occluded, key: caseKey(size, sunIndex) }
}

export function renderDetails(el) {
  const p = RESULTS.pooled
  const rows = [
    ['Default tree (SAH)', 'sah_default'],
    ['Plain tree (bvh-index)', 'bvh_index'],
    ['Best fixed tree per mesh', 'best_panel']
  ]
  let html = ''
  html += '<h4>Pooled over the nine cases: the rule against each tree</h4>'
  html += '<p class="details-lead">Gain of the cost per ray, in %. Positive = the rule is cheaper. The range is a 95 % bootstrap range (rays resampled inside each case, 1000 draws).</p>'
  html += '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Tree the rule is compared with</th><th>Gain, total %</th><th>Gain, inside meshes %</th><th>Range, total %</th></tr></thead><tbody>'
  for (const [label, key] of rows) {
    html += '<tr><td>' + label + '</td><td>' + fixed(p.gainTotal[key], 2) + '</td><td>' + fixed(p.gainInside[key], 2) +
      '</td><td>' + fixed(p.range[key][0], 2) + ' to ' + fixed(p.range[key][1], 2) + '</td></tr>'
  }
  html += '</tbody></table></div>'
  html += '<p class="details-note">Against the best fixed tree the rule loses in 8 of the 9 cases (only S10, sun 3 is cheaper, by 0.11 %).</p>'

  html += '<h4>Box tests per ray, recorded (60,000 rays per case)</h4>'
  html += '<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Case</th><th>Default</th><th>Plain</th><th>Best fixed</th><th>Rule 75/81</th><th>Rule vs best fixed, cost %</th></tr></thead><tbody>'
  for (const size of SIZES) {
    for (let s = 0; s < 3; s++) {
      const c = caseOf(size, s)
      const best = c.gain.best_panel
      html += '<tr><td>S' + size + ', sun ' + (s + 1) + '</td>' +
        '<td>' + fixed(c.arms.sah_default.box, 2) + '</td>' +
        '<td>' + fixed(c.arms.bvh_index.box, 2) + '</td>' +
        '<td>' + fixed(c.arms.best_panel.box, 2) + '</td>' +
        '<td>' + fixed(c.arms.rule75_sun.box, 2) + '</td>' +
        '<td>' + fixed(best, 2) + '</td></tr>'
    }
  }
  html += '</tbody></table></div>'
  html += '<p class="details-note">Box tests per ray: the number of boxes a ray tests, in the whole two-level tree. The last column is the rule against the best fixed tree in the record cost (box tests plus triangle tests times 1.2); a negative value means the rule costs more.</p>'

  html += '<h4>What was checked</h4><ul class="plain-list">' +
    '<li>Idea 75\'s own outputs for its bunny are reproduced byte for byte.</li>' +
    '<li>Every tree gives the same shadow answer for every ray: 0 of 60,000 differ.</li>' +
    '<li>The check has teeth: swapping two meshes\' trees changes 3,961 of 60,000 rays.</li>' +
    '<li>The re-count replaced the first figures (item 207) with hash-seeded draws (item 208). The conclusion did not change.</li>' +
    '</ul>'

  html += '<h4>Limits</h4><ul class="plain-list">' +
    '<li>The count used its own tree walk for all four trees, not the engine\'s traversal.</li>' +
    '<li>The rule\'s fit views were generated here, not taken from idea 72.</li>' +
    '<li>One layout per scene size (10, 40, 160 objects).</li>' +
    '<li>CPU only; counts, not timings. Nothing was timed, and no timed build is made.</li>' +
    '<li>The rule picks its cut once per object and sun, so it has no per-frame cost. Camera rays: no room (pre-check estimate: picking a cut for every view costs about as much as it saves).</li>' +
    '</ul>'

  html += '<h4>About the winners</h4><p class="details-note">The winners keep their records: they were measured against the default tree and the plain tree, and the count agrees with them there. This page does not change them.</p>' +
    '<p class="details-note"><a href="../nosp-75-root-split-bvh/index.html">Idea 75: a root split for each view</a> and <a href="../nosp-81-root-bvh-time-wider/index.html">idea 81: a faster first cut for the search tree</a>.</p>'

  el.innerHTML = html
}
