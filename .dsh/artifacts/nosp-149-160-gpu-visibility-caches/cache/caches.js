// The four ways of getting a visibility answer each frame. Every variant gets the same `net(pose)` function,
// which stands in for the small network, and returns { answer, fresh }:
//   answer: Uint8Array, 1 = draw the part, 0 = skip it.
//   fresh:  true when the network ran this frame, false when a stored answer was reused.
// A pose is { a, b }: camera orbit angles in degrees (a = around, b = from the top).

// Smallest signed difference of two angles in degrees, in -180..180.
function wrap(d) {
  return ((((d + 180) % 360) + 360) % 360) - 180
}

// True while the pose is inside the zone of an anchor: within `zone` degrees in both angles.
function inZone(pose, anchor, zone) {
  return Math.abs(wrap(pose.a - anchor.a)) < zone && Math.abs(pose.b - anchor.b) < zone
}

// V1: the network runs on every frame.
export class EveryFrame {
  decide(pose, net) {
    return { answer: net(pose), fresh: true }
  }
  anchors() {
    return []
  }
  stored() {
    return 0
  }
  reset() {}
}

// V2: one anchor. The stored answer is reused while the camera stays inside its zone; outside, the network runs
// and its answer becomes the new anchor.
export class Onion {
  constructor(zone) {
    this.zone = zone
    this.anchor = null
  }
  decide(pose, net) {
    if (this.anchor && inZone(pose, this.anchor.pose, this.zone)) {
      return { answer: this.anchor.answer, fresh: false }
    }
    const answer = net(pose)
    this.anchor = { pose: { a: pose.a, b: pose.b }, answer }
    return { answer, fresh: true }
  }
  anchors() {
    return this.anchor ? [this.anchor.pose] : []
  }
  stored() {
    return this.anchor ? 1 : 0
  }
  reset() {
    this.anchor = null
  }
}

// Tuned onion: up to `max` anchors. A pose inside any anchor's zone reuses that anchor's answer. A miss runs the
// network and keeps the new answer as an anchor; the oldest anchor is dropped when the list is full.
export class TunedOnion {
  constructor(zone, max) {
    this.zone = zone
    this.max = max
    this.list = []
  }
  decide(pose, net) {
    for (const an of this.list) {
      if (inZone(pose, an.pose, this.zone)) return { answer: an.answer, fresh: false }
    }
    const answer = net(pose)
    this.list.push({ pose: { a: pose.a, b: pose.b }, answer })
    if (this.list.length > this.max) this.list.shift()
    return { answer, fresh: true }
  }
  anchors() {
    return this.list.map((an) => an.pose)
  }
  stored() {
    return this.list.length
  }
  reset() {
    this.list = []
  }
}

// V3: a table of stored answers, one per cell of `cellDeg` degrees. A hit reuses the stored answer; a miss runs the
// network and stores its answer. The table keeps at most `capacity` cells and drops the least recently used one.
export class Table {
  constructor(cellDeg, capacity) {
    this.cell = cellDeg
    this.capacity = capacity
    this.map = new Map()
  }
  key(pose) {
    const a = (((pose.a % 360) + 360) % 360) / this.cell
    const b = pose.b / this.cell
    return Math.floor(a) + ',' + Math.floor(b)
  }
  decide(pose, net) {
    const k = this.key(pose)
    if (this.map.has(k)) {
      const answer = this.map.get(k)
      // Move the hit to the back of the queue: it is the most recently used.
      this.map.delete(k)
      this.map.set(k, answer)
      return { answer, fresh: false }
    }
    const answer = net(pose)
    this.map.set(k, answer)
    if (this.map.size > this.capacity) {
      const oldest = this.map.keys().next().value
      this.map.delete(oldest)
    }
    return { answer, fresh: true }
  }
  anchors() {
    return []
  }
  stored() {
    return this.map.size
  }
  reset() {
    this.map.clear()
  }
}
