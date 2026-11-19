import { palette } from '../config/constants.js'
import { TREE_LEVELS } from './data_groups.js'

// The recorded tree's inner nodes at one depth, as wire boxes. A box bounds the centres of the groups under the node
// (tree.npz box_min / box_max). The network gives one keep score per node; a node below the threshold drops its subtree.
const EDGES = [
  [0, 1], [1, 3], [3, 2], [2, 0],
  [4, 5], [5, 7], [7, 6], [6, 4],
  [0, 4], [1, 5], [2, 6], [3, 7]
]

export function buildTree(scene) {
  const cache = {}
  let depth = 0
  let theme = 'dark'

  function make(d) {
    const flat = TREE_LEVELS[String(d)]
    const lines = []
    for (let o = 0; o < flat.length; o += 6) {
      const lo = [flat[o], flat[o + 1], flat[o + 2]]
      const hi = [flat[o + 3], flat[o + 4], flat[o + 5]]
      const corner = []
      for (let k = 0; k < 8; k++) {
        corner.push(new BABYLON.Vector3(k & 1 ? hi[0] : lo[0], k & 2 ? hi[1] : lo[1], k & 4 ? hi[2] : lo[2]))
      }
      for (const [a, b] of EDGES) lines.push([corner[a], corner[b]])
    }
    const mesh = BABYLON.MeshBuilder.CreateLineSystem('tree_' + d, { lines }, scene)
    mesh.isPickable = false
    mesh.color = BABYLON.Color3.FromHexString(palette(theme).tree)
    return mesh
  }

  function setDepth(d) {
    depth = d
    for (const key of Object.keys(cache)) cache[key].setEnabled(false)
    if (d < 1 || !TREE_LEVELS[String(d)]) return 0
    if (!cache[d]) cache[d] = make(d)
    cache[d].setEnabled(true)
    return TREE_LEVELS[String(d)].length / 6
  }

  function setTheme(name) {
    theme = name
    for (const key of Object.keys(cache)) cache[key].color = BABYLON.Color3.FromHexString(palette(name).tree)
  }

  return { setDepth, setTheme, maxDepth: Object.keys(TREE_LEVELS).length, getDepth: () => depth }
}
