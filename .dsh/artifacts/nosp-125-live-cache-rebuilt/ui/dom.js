// Small DOM and number helpers shared by the panel and the readout.
export function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

export function button(text, title, onClick) {
  const b = el('button', 'b3d-btn', text)
  b.type = 'button'
  b.title = title
  b.addEventListener('click', onClick)
  return b
}

// A cost ratio against the whole mesh, said as a plain percent: 0.8431 -> "15.7 % faster".
export function fasterText(ratio) {
  if (!isFinite(ratio)) return '-'
  if (ratio <= 1) return ((1 - ratio) * 100).toFixed(1) + ' % faster'
  return ((ratio - 1) * 100).toFixed(1) + ' % slower'
}

export function pct(share, digits) {
  return (share * 100).toFixed(digits === undefined ? 1 : digits) + ' %'
}

export function micro(ns) {
  const us = ns / 1000
  return (us >= 100 ? us.toFixed(0) : us >= 10 ? us.toFixed(1) : us.toFixed(2)) + ' µs'
}

export function count(n) {
  return Math.round(n).toLocaleString('en-US')
}
