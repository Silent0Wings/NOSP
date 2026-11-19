export const CONFIG = {
  babylonVersion: '8.56.2',
  // Outside view at start: distance from the mesh centre in mesh units, and the field of view in radians.
  camera: { alpha: -2.2, beta: 1.15, radius: 4.6, fov: 0.8 },
  // "Through the camera" puts the viewer at the recorded distance and narrows the lens so the mesh fills this share
  // of the view (same viewpoint as the run, only magnified).
  snapFill: 0.8,
  // The run's camera is drawn as a marker this far from the mesh centre (display only; the real one is farther away).
  markerRadius: 2.3,
  // The slider moves the run's camera along a spiral over the cap of recorded directions (angles from straight up).
  path: { fromAngle: 0.1, toAngle: 0.74, turns: 3 },
  // Seen through the camera, the viewer may orbit only inside that cap.
  capAngle: 0.78,
  // Seconds for one automatic pass along the whole path.
  playSeconds: 40
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// drawn: parts sent to the GPU. skipped: parts the table leaves out (faint). onlyLive: drawn although hidden from the
// camera (whole mesh mode). onlyTable and picked are layers of world/mesh.js this page does not use.
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    drawn: '#9fb4d6',
    skipped: '#565d70',
    onlyLive: '#ff7a59',
    onlyTable: '#9fb4d6',
    picked: '#ffe66b',
    dot: '#4d5567',
    dotOn: '#58d68d',
    marker: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    drawn: '#6f84ab',
    skipped: '#a3acbf',
    onlyLive: '#d9482b',
    onlyTable: '#6f84ab',
    picked: '#b8860b',
    dot: '#9aa3b5',
    dotOn: '#1d7a4a',
    marker: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The three steps of the tour. `arm` and `through` are applied to the scene when the step opens; `play` starts the
// camera moving by itself. "{headline}" is replaced by the number worked out from config/dataset.js. The other
// numbers (43 to 95 ns, 0 to 1.3 parts) are from README.md and GRADUATION.md of the idea.
export const STEPS = [
  {
    title: 'The problem',
    text:
      'From one spot, a camera sees only part of a mesh. The orange parts are hidden from the yellow camera, yet the whole mesh is still drawn. The usual fix, asking the GPU every frame which parts are hidden, is slow.',
    tryIt: 'Drag the slider: the orange parts change with the camera.',
    arm: 'whole',
    through: false,
    play: false
  },
  {
    title: 'What we do',
    text:
      'Before the run, a network worked out which parts each camera region needs, and its answers were saved in a table. Each frame, the camera position picks one row (about 43 to 95 ns, by mesh size) and the GPU draws only those parts. No network runs.',
    tryIt: 'Watch parts appear and disappear when the camera enters a new region. Click a row to jump there.',
    arm: 'ours',
    through: false,
    play: true
  },
  {
    title: 'The result',
    text:
      '{headline} faster than live GPU culling. You now look through the camera: the picture should look the same, with far fewer parts drawn. The catch: 0 to 1.3 parts per view are wrongly missing. Those are the network’s mistakes, replayed from the table.',
    tryIt: 'Flip between Ours and Whole mesh: the counter changes, the picture barely does.',
    arm: 'ours',
    through: true,
    play: false
  }
]
