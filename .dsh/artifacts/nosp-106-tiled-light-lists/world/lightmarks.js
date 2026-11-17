// One marker sphere per point light. Lit = the exact test keeps the light on at least one tile
// of the current view. The selected light is drawn larger and in the accent colour.
const COLORS = { lit: '#ffd479', idle: '#3a4150', selected: '#7fb2ff' }

export function createLightMarks(scene, lights) {
  const mats = {}
  for (const key of Object.keys(COLORS)) {
    const mat = new BABYLON.StandardMaterial('lightMat' + key, scene)
    mat.emissiveColor = BABYLON.Color3.FromHexString(COLORS[key])
    mat.diffuseColor = BABYLON.Color3.Black()
    mat.disableLighting = true
    mats[key] = mat
  }

  const meshes = lights.map((light) => {
    const sphere = BABYLON.MeshBuilder.CreateSphere('light' + light.index, { diameter: light.radius * 1.2, segments: 6 }, scene)
    sphere.material = mats.idle
    sphere.metadata = { index: light.index }
    return sphere
  })

  function place(points) {
    points.forEach((p, i) => meshes[i].position.copyFromFloats(p[0], p[1], p[2]))
  }

  function paint(lit, selected) {
    meshes.forEach((m, i) => {
      const isSel = i === selected
      m.material = isSel ? mats.selected : lit[i] ? mats.lit : mats.idle
      m.scaling.setAll(isSel ? 1.8 : 1)
    })
  }

  function setVisible(on) {
    meshes.forEach((m) => m.setEnabled(on))
  }

  function dispose() {
    meshes.forEach((m) => m.dispose())
    Object.values(mats).forEach((m) => m.dispose())
  }

  return { place, paint, setVisible, dispose }
}
