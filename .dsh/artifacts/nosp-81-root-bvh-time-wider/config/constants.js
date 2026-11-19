// Settings of the demo scene. The numbers the page prints come from config/recorded.js (the recorded run).
// The values here only drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Boxes standing on the ground. Each box is one piece of the scene in the illustration.
  boxes: { count: 30, seed: 81, spread: 8 },
  // Candidate cuts: 4 directions times 5 positions = 20. The default cut is shown separately.
  directions: 4,
  positions: [0.3, 0.4, 0.5, 0.6, 0.7],
  start: { candidate: 10 }
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// front: boxes on the near side of the cut. behind: boxes on the far side. crossed: boxes the cut goes through.
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    front: '#7fb2ff',
    behind: '#3b4152',
    crossed: '#ffb84d',
    cut: '#ffe66b'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    front: '#2456c4',
    behind: '#b4bccb',
    crossed: '#c27a10',
    cut: '#b8860b'
  }
}

// Unknown theme names fall back to the dark palette, so a bad value cannot crash the scene.
export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The three steps of the guided tour. `candidate` is the slider value the step opens with (1 to 20).
export const STEPS = [
  {
    title: 'One cut splits the scene',
    text:
      'A search tree is built by cutting the scene in two, again and again, so that whole groups of boxes can be skipped. Here one cut is a yellow wall. Blue boxes are on its near side, grey on the far side, and amber boxes are crossed by it.',
    tryIt: 'Drag the scene to look around. Press Default cut to see the cut the page starts from.',
    mode: 'default',
    candidate: 10
  },
  {
    title: 'The idea picks the cut',
    text:
      'For each view, the idea picks a root cut for the tree. This page uses a simple stand-in rule: the cut that crosses the fewest boxes and splits the rest most evenly. The real idea chooses from prebuilt trees with a lookup.',
    tryIt: 'Press Picked cut, then move the Candidate cut slider.',
    mode: 'custom',
    candidate: 10
  },
  {
    title: 'The result',
    text:
      'In the recorded timing run the picked cut was faster than the default tree on every test mesh in the set. The gain depends on the scene type, and it is small on some types. The numbers are in the headline; open Details for the method and the limits.',
    tryIt: 'Pick a scene type below the number, or open Details.',
    mode: 'picked',
    candidate: 10
  }
]
