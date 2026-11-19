// The configurable onion cache. It keeps up to `max` stored answers (anchors). Each anchor has a zone: a ball of
// `zone` degrees around the camera spot where its answer was made. A camera spot inside the zone of any anchor is a
// hit and reuses that anchor's answer. A miss runs the network and keeps its answer as a new anchor; when the list is
// full the oldest anchor is dropped. The search goes in the order the anchors were stored, so the first valid one wins.
//
// The answer is returned as { answer, fresh }: answer is a Uint8Array (1 = draw the part, 0 = skip it), fresh is
// true on a miss (the network ran) and false on a hit (a stored answer was reused).
import { cameraPos } from '../world/visibility.js'

// Unit direction from the hill's centre to the camera spot of a pose { a, b } (degrees).
function directionOf(pose) {
  return cameraPos(pose.a, pose.b, 1, [0, 0, 0])
}

// Angle between two unit vectors, in degrees.
function angleDeg(u, v) {
  const d = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
  return (Math.acos(Math.min(1, Math.max(-1, d))) * 180) / Math.PI
}

export class ConfigurableOnion {
  constructor(max, zone) {
    this.max = max
    this.zone = zone
    this.list = []
  }

  // A change of the anchor count or the zone clears the stored answers: they were made under the old settings.
  setSettings(max, zone) {
    this.max = max
    this.zone = zone
    this.list = []
  }

  decide(pose, net) {
    const dir = directionOf(pose)
    for (const an of this.list) {
      if (angleDeg(dir, an.dir) < this.zone) return { answer: an.answer, fresh: false }
    }
    const answer = net(pose)
    this.list.push({ dir, pose: { a: pose.a, b: pose.b }, answer })
    while (this.list.length > this.max) this.list.shift()
    return { answer, fresh: true }
  }

  // The camera spots of the stored answers, for drawing their zones.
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
