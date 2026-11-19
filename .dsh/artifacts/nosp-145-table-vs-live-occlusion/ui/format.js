export function el(tag, cls, text) {
  const node = document.createElement(tag)
  if (cls) node.className = cls
  if (text !== undefined) node.textContent = text
  return node
}

// 0.0105 -> '98.9 % faster', 1.05 -> '5.0 % slower' (ratio = ours / other), as the gate summary of the run prints it.
export function faster(ratio) {
  const d = (1 - ratio) * 100
  return Math.abs(d).toFixed(1) + ' % ' + (d >= 0 ? 'faster' : 'slower')
}

// Nanoseconds to a short microsecond text: 5096.6 -> '5.1 µs', 3238198 -> '3,238 µs'.
export function micros(ns) {
  const us = ns / 1000
  if (us >= 100) return Math.round(us).toLocaleString('en-US') + ' µs'
  return us.toFixed(1) + ' µs'
}

export function int(n) {
  return n.toLocaleString('en-US')
}

export function pct(share) {
  return (share * 100).toFixed(1) + ' %'
}
