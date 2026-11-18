export function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// Collapsible section (same pattern as the other example pages).
export function section(title, summary, open) {
  const d = el('details', 'b3d-section')
  d.open = !!open
  const s = el('summary', 'b3d-summary')
  s.appendChild(el('span', 'b3d-summary-title', title))
  const line = el('span', 'b3d-summary-line', summary)
  s.appendChild(line)
  d.appendChild(s)
  const body = el('div', 'b3d-section-body')
  d.appendChild(body)
  return { node: d, body, line }
}

// A row of buttons where exactly one is pressed. options: [{ value, label, title }].
export function segmented(options, onPick) {
  const row = el('div', 'b3d-seg')
  const buttons = options.map((o) => {
    const b = el('button', 'b3d-btn', o.label)
    b.type = 'button'
    if (o.title) b.title = o.title
    b.addEventListener('click', () => onPick(o.value))
    row.appendChild(b)
    return b
  })
  function set(value) {
    options.forEach((o, i) => buttons[i].setAttribute('aria-pressed', o.value === value ? 'true' : 'false'))
  }
  return { node: row, set }
}

export function table(head) {
  const t = el('table', 'b3d-table')
  const tr = el('tr')
  head.forEach((h) => tr.appendChild(el('th', '', h)))
  const thead = el('thead')
  thead.appendChild(tr)
  t.appendChild(thead)
  const body = el('tbody')
  t.appendChild(body)
  function setRows(rows) {
    body.textContent = ''
    for (const r of rows) {
      const row = el('tr', r.on ? 'b3d-tr-on' : '')
      r.cells.forEach((c, i) => row.appendChild(el('td', r.strong === i ? 'b3d-strong' : '', c)))
      body.appendChild(row)
    }
  }
  return { node: t, setRows }
}

// Percent less than the baseline, from a recorded ratio: (1 - ratio) * 100.
export function lessPct(ratio) {
  const p = (1 - ratio) * 100
  return (Math.abs(p) < 0.05 ? '0.0' : p.toFixed(1)) + ' %'
}

export function num(n) {
  return n.toLocaleString('en-US')
}
