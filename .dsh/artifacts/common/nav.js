// Shared by every example page: tooltips and a return button to the dashboard.
// Classic script (works from file:// too): adds a fixed "All examples" link back to the hub and a hover tooltip
// (title) to every control that has none. Load it last: <script src="../common/nav.js" defer></script>.
(function () {
  'use strict'

  var TIPS = [
    [/dark|light|theme|☾|☀/i, 'Switch between the dark and the light theme (remembered).'],
    [/show cells|hide cells|cells/i, 'Draw the spatial cells for the current view; they redraw as you orbit.'],
    [/reset view/i, 'Put the camera back to its starting position.'],
    [/prev/i, 'Previous stage of the pipeline (or the Left arrow key).'],
    [/next/i, 'Next stage of the pipeline (or the Right arrow key).'],
    [/play recorded|recorded views/i, 'Fly the camera through the recorded view directions; the readout and graph follow.'],
    [/^\s*(play|pause|stop)\b/i, 'Step through the stages automatically, one every few seconds.'],
    [/snap/i, 'Move the camera to the nearest recorded view.'],
    [/pick best/i, 'Select the mesh with the best measured result.'],
    [/depth/i, 'Tree depth used for the drawn cells (illustration).'],
    [/auto/i, 'Back to the recorded / automatic value.'],
    [/clear/i, 'Clear the picked item.'],
    [/local|global/i, 'Show the local (per-view) or the global split.'],
    [/limits/i, 'What this page does not show, and why.']
  ]

  function labelFor(el) {
    if (el.id) {
      var l = document.querySelector('label[for="' + el.id + '"]')
      if (l && l.textContent.trim()) return l.textContent.trim()
    }
    var p = el.closest('label')
    if (p && p.textContent.trim()) return p.textContent.trim()
    return (el.getAttribute('aria-label') || el.textContent || el.value || '').trim()
  }

  function tipFor(el) {
    var text = labelFor(el)
    if (/^[1-9]$/.test(text)) return 'Go to stage ' + text + ' of the pipeline.'
    if (el.matches('input[type="range"]')) return (text ? text + ': ' : '') + 'drag to change; illustration only, measured numbers do not change.'
    for (var i = 0; i < TIPS.length; i++) if (TIPS[i][0].test(text)) return TIPS[i][1]
    if (el.matches('summary')) return 'Open or close this section' + (text ? ': ' + text.slice(0, 50) : '') + '.'
    if (text && text.length <= 60) return text
    return ''
  }

  function addTips(root) {
    var els = (root || document).querySelectorAll('button, input, select, summary, a[href], [role="button"]')
    for (var i = 0; i < els.length; i++) {
      var el = els[i]
      if (el.hasAttribute('title') || el.dataset.navTip) continue
      var t = tipFor(el)
      if (t) { el.setAttribute('title', t); el.dataset.navTip = '1' }
    }
  }

  function addBackLink() {
    var old = document.getElementById('nosp-back')
    if (old) {
      // Placed fixed because the title did not exist yet: move it into the flow once the page has built its title.
      if (old.dataset.fixed && (document.querySelector('h1') || document.querySelector('h2'))) { old.remove() } else return
    }
    var a = document.createElement('a')
    a.id = 'nosp-back'
    a.href = '../index.html'
    a.textContent = '← All examples'
    a.title = 'Back to the list of example pages (the hub).'
    a.setAttribute('style', [
      'position:fixed', 'left:12px', 'top:12px', 'z-index:2147483000', 'padding:6px 12px', 'border-radius:999px',
      'font:600 13px/1.2 system-ui,sans-serif', 'text-decoration:none', 'background:rgba(20,24,32,.88)', 'color:#f2f4f8',
      'border:1px solid rgba(255,255,255,.25)', 'box-shadow:0 2px 8px rgba(0,0,0,.35)'
    ].join(';'))
    a.addEventListener('focus', function () { a.style.outline = '2px solid #6aa8ff' })
    a.addEventListener('blur', function () { a.style.outline = '' })
    // In the page flow just above the page title, so it covers nothing; fixed in the corner only if there is no title.
    var title = document.querySelector('h1') || document.querySelector('h2')
    if (title && title.parentNode) {
      // A title inside a flex / grid row (e.g. the 75 page's panel head): go above the whole row, not beside it.
      var anchor = title
      var pd = getComputedStyle(title.parentNode).display
      if ((pd.indexOf('flex') >= 0 || pd.indexOf('grid') >= 0) && title.parentNode.parentNode) anchor = title.parentNode
      a.style.position = 'static'
      a.style.display = 'table'
      a.style.margin = '0 0 10px 0'
      a.style.boxShadow = 'none'
      anchor.parentNode.insertBefore(a, anchor)
    } else {
      a.dataset.fixed = '1'
      document.body.appendChild(a)
    }
  }

  // What each idea actually runs (from the inference audit).
  var RUNS = {
    'nosp-winning-ideas': {
      model: 'No network: a cost-averaged nearest-view lookup (kNN over about 1,224 recorded views)',
      runtime: 'numpy (Python), float64, brute force, one batch',
      when: 'Offline, before the timing stage',
      counted: 'No. About 90 us per view in Python (3-5 us in C++, idea 83) against about 11 us saved per 4,096-ray view'
    },
    'nosp-09-recursive-node-wise': {
      model: 'Recursive step MLP (2 layers, 64 hidden) with split heads',
      runtime: 'ONNX Runtime, C++, 1 thread, 4 runs per depth-4 tree',
      when: 'At tree build time, per view',
      counted: 'No: the gate is counted traversal cost. Latency p99 304 us against a 200 us target (open)'
    },
    'nosp-14-per-view-structure': {
      model: 'No model: every structure is measured on each view and the cheapest is kept',
      runtime: 'C++ counting kernel, offline, once; results stored in structures.nospstruct',
      when: 'Offline (an in-sample best case, not a picker)',
      counted: 'n/a: nothing is predicted'
    },
    'nosp-47-hybrid-split': {
      model: "Idea 09's recursive step MLP below a fixed root",
      runtime: 'ONNX Runtime from Python, CPU, one call per view per level',
      when: 'Offline rollout, per view',
      counted: 'No: the gate is counted traversal cost'
    },
    'nosp-56-classifier-vs-sah': {
      model: 'MLP classifier, 2 x 40 hidden, 153 outputs (about 8k parameters)',
      runtime: 'ONNX Runtime from Python, CPU, 1 thread, one view per call',
      when: 'Per view (offline in the run)',
      counted: 'No. About 16 us per pick = 2.5-2.9 % of traversal, more than the 0.2-0.5 % gain (idea 58)'
    },
    'nosp-106-tiled-light-lists': {
      model: 'MLP 7 -> 128 -> 128 -> 128 per tile row (256 tiles, 128 lights)',
      runtime: 'PyTorch (CPU), batched, offline; no ONNX',
      when: 'Offline probs stage; the C++ tool reads the probabilities',
      counted: 'No, never measured (estimate 0.3-1 ms per view against a 30-70 us build). Idea 140 counts it'
    },
    'nosp-119-reflection-probes': {
      model: 'MLP 5 -> 64 -> 64 -> 8 (about 5k parameters)',
      runtime: 'Trained in PyTorch; runs with ONNX Runtime from Python (CPU), one batched call',
      when: 'Offline, per view; choices written to a file',
      counted: 'No: the gate is image quality; GPU time is the same as the blend'
    }
  }

  function addRunsCard() {
    if (document.getElementById('nosp-runs')) return
    var parts = location.pathname.split('/').filter(Boolean)
    var info = RUNS[parts[parts.length - 2]]
    if (!info) return
    var rowsIn = [['Model', info.model], ['Runs with', info.runtime], ['When', info.when], ['Inference in the result?', info.counted]]
    // Guided pages (common/nosp.css shell): a folded section in the guide column, never a card over the text.
    var side = document.querySelector('main.side')
    if (side) {
      var det = document.createElement('details')
      det.id = 'nosp-runs'
      det.className = 'details'
      var inner = '<summary>How it runs</summary><dl class="sources">'
      for (var k = 0; k < rowsIn.length; k++) inner += '<dt>' + rowsIn[k][0] + '</dt><dd>' + rowsIn[k][1] + '</dd>'
      inner += '</dl><p class="details-note">From the inference audit, 2026-11-16.</p>'
      det.innerHTML = inner
      var before = side.querySelector('details.details, .details')
      if (before) side.insertBefore(det, before)
      else side.appendChild(det)
      return
    }
    var box = document.createElement('aside')
    box.id = 'nosp-runs'
    box.setAttribute('aria-label', 'How it runs')
    box.setAttribute('style', [
      'position:fixed', 'right:12px', 'bottom:12px', 'z-index:2147482999', 'max-width:340px', 'padding:10px 12px',
      'border-radius:10px', 'font:12.5px/1.4 system-ui,sans-serif', 'background:rgba(20,24,32,.9)', 'color:#e8ebf2',
      'border:1px solid rgba(255,255,255,.22)', 'box-shadow:0 2px 10px rgba(0,0,0,.4)'
    ].join(';'))
    var rows = [['Model', info.model], ['Runs with', info.runtime], ['When', info.when], ['Inference in the result?', info.counted]]
    var html = '<div style="font-weight:700;margin-bottom:6px">How it runs</div>'
    for (var i = 0; i < rows.length; i++) {
      html += '<div style="margin:3px 0"><span style="color:#9aa4b5">' + rows[i][0] + ':</span> ' + rows[i][1] + '</div>'
    }
    html += '<div style="color:#9aa4b5;margin-top:6px;font-size:11.5px">From the inference audit, 2026-11-16.</div>'
    box.innerHTML = html
    var close = document.createElement('button')
    close.textContent = 'x'
    close.title = 'Hide this card'
    close.setAttribute('style', 'position:absolute;top:4px;right:6px;background:none;border:0;color:#9aa4b5;cursor:pointer;font-size:13px')
    close.addEventListener('click', function () { box.remove() })
    box.appendChild(close)
    document.body.appendChild(box)
  }

  // Scrollbars follow the page theme. Pages default to
  // dark and set data-theme="light" for light mode.
  function addThemeScrollbars() {
    if (document.getElementById('nosp-scroll-theme')) return
    var s = document.createElement('style')
    s.id = 'nosp-scroll-theme'
    s.textContent = [
      ':root{color-scheme:dark}',
      ':root[data-theme="light"]{color-scheme:light}',
      '*{scrollbar-color:#4a5262 transparent;scrollbar-width:thin}',
      ':root[data-theme="light"] *{scrollbar-color:#b4bccb transparent}',
      '::-webkit-scrollbar{width:10px;height:10px;background:transparent}',
      '::-webkit-scrollbar-thumb{background:#4a5262;border-radius:6px;border:2px solid transparent;background-clip:padding-box}',
      '::-webkit-scrollbar-thumb:hover{background:#626c7f;background-clip:padding-box}',
      ':root[data-theme="light"] ::-webkit-scrollbar-thumb{background:#b4bccb;background-clip:padding-box}',
      '::-webkit-scrollbar-track,::-webkit-scrollbar-corner{background:transparent}',
      // Key / value lists (results, readouts): the old "1fr auto" grid let long values squeeze the labels into a
      // narrow, large-type column. Balanced columns, smaller type, row lines.
      '.b3d-kv{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)!important;column-gap:12px!important;row-gap:0!important;font-size:13px!important;line-height:1.35!important}',
      '.b3d-kv dt,.b3d-kv dd{padding:5px 0!important;border-bottom:1px solid rgba(127,127,127,.16);overflow-wrap:anywhere}',
      '.b3d-kv dd{text-align:right!important}',
      // Room for the collapse button so it never covers a card title.
      '[data-nav-collapse]{padding-right:40px!important}',
      '#nosp-runs[data-nav-collapse]{padding-right:56px!important}'
    ].join('\n')
    document.head.appendChild(s)
  }

  // Every floating card over the 3-D stage (readouts, inspectors, "How it runs") gets a collapse button that keeps
  // only its title row. The state is kept per card for the session.
  function addCollapsers() {
    var cards = document.querySelectorAll('aside, [class*="readout"], [class*="overlay"], [class*="inspector"], #nosp-runs')
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i]
      if (card.dataset.navCollapse || card.children.length < 2) continue
      var pos = getComputedStyle(card).position
      if (pos !== 'absolute' && pos !== 'fixed') continue
      if (card.closest('[data-nav-collapse]') && card.closest('[data-nav-collapse]') !== card) continue
      card.dataset.navCollapse = '1'
      if (getComputedStyle(card).position === 'static') card.style.position = 'relative'
      var btn = document.createElement('button')
      btn.type = 'button'
      btn.className = 'nosp-collapse'
      btn.textContent = '−'
      btn.title = 'Collapse this card (keep its title)'
      btn.setAttribute('aria-expanded', 'true')
      btn.setAttribute('style', 'position:absolute;top:6px;right:' + (card.id === 'nosp-runs' ? '26px' : '8px') +
        ';width:22px;height:22px;line-height:18px;padding:0;border-radius:6px;border:1px solid rgba(255,255,255,.25);' +
        'background:rgba(255,255,255,.06);color:inherit;cursor:pointer;font:600 14px system-ui,sans-serif;z-index:2')
      ;(function (card, btn) {
        btn.addEventListener('click', function (ev) {
          ev.stopPropagation()
          var open = btn.getAttribute('aria-expanded') === 'true'
          var kids = card.children
          for (var k = 1; k < kids.length; k++) {
            if (kids[k] === btn || kids[k].classList.contains('nosp-keep')) continue
            kids[k].style.display = open ? 'none' : ''
          }
          btn.setAttribute('aria-expanded', open ? 'false' : 'true')
          btn.textContent = open ? '+' : '−'
          btn.title = open ? 'Expand this card' : 'Collapse this card (keep its title)'
        })
      })(card, btn)
      card.appendChild(btn)
      btn.classList.add('nosp-keep')
    }
  }

  function start() {
    addThemeScrollbars()
    addBackLink()
    addRunsCard()
    addCollapsers()
    setTimeout(function () { addBackLink(); addCollapsers() }, 1500)  // titles and cards some pages add after start
    addTips()
    // Pages build parts of their panel after load (stages, inspectors): tag new controls as they appear.
    new MutationObserver(function (list) {
      for (var i = 0; i < list.length; i++) if (list[i].addedNodes.length) { addTips(); break }
    }).observe(document.body, { childList: true, subtree: true })
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start)
  else start()
})()
