// A small procedural mesh: a field of blocks. Each block is one group, drawn as one unit.
// The layout comes from a fixed seed, so every visitor sees the same scene.

// Seeded random numbers (mulberry32): the same seed gives the same sequence.
export function mulberry32(seed) {
  let a = seed >>> 0
  return function next() {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

// Returns the groups as plain data: id, box corners (min, max) in world units. The ground is y = 0.
export function buildBlocks(cfg) {
  const rnd = mulberry32(cfg.seed)
  const groups = []
  const w = cfg.spacing * 0.96
  for (let j = 0; j < cfg.rows; j++) {
    for (let i = 0; i < cfg.cols; i++) {
      const x = (i - (cfg.cols - 1) / 2) * cfg.spacing
      const z = (j - (cfg.rows - 1) / 2) * cfg.spacing
      const h = cfg.minHeight + (cfg.maxHeight - cfg.minHeight) * rnd()
      groups.push({
        id: groups.length,
        min: [x - w / 2, 0, z - w / 2],
        max: [x + w / 2, h, z + w / 2],
        size: [w, h, w],
        centre: [x, h / 2, z]
      })
    }
  }
  return groups
}

// One Babylon box per group. Returns the meshes in the same order as the groups.
export function makeBlockMeshes(scene, groups) {
  return groups.map((g) => {
    const box = BABYLON.MeshBuilder.CreateBox(
      'group_' + g.id,
      { width: g.size[0], height: g.size[1], depth: g.size[2] },
      scene
    )
    box.position = new BABYLON.Vector3(g.centre[0], g.centre[1], g.centre[2])
    box.isPickable = false
    return box
  })
}
