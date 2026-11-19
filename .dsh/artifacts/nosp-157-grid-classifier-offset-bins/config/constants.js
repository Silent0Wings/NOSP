// Settings of the demo scene. The numbers the page prints come from config/recorded.js (the recorded run).
// The values here only drive the illustration.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Blocks scattered over the ground. Each block is one box in the illustration.
  blocks: { count: 36, seed: 157, spread: 9 },
  // Candidate directions of the cut (the page shows 21, spread evenly over the sphere; not the idea's exact set)
  // and the 25 measured positions along each direction.
  directions: 21,
  bins: 25,
  // Seconds for one sweep of the cut position when Play is pressed.
  playSeconds: 24,
  start: { dir: 11, bin: 13 }
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
// front: blocks on the near side of the cut. behind: blocks on the far side. crossed: blocks the cut goes through.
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

// The three steps of the guided tour. `dir` and `bin` are the slider values the step opens with (bin is 1 to 25).
export const STEPS = [
  {
    title: 'One cut splits the scene',
    text:
      'A search tree is built by cutting the scene in two, again and again, so that whole groups of blocks can be skipped. Here one cut is shown as a yellow plane. Blue blocks are on its near side, grey on the far side, and amber blocks are crossed by it.',
    tryIt: 'Drag the scene to look around.',
    dir: 11,
    bin: 13
  },
  {
    title: 'The idea chooses the cut',
    text:
      'The network picks the cut from a short list: one of 21 directions, then one of 25 measured positions along it. The cut always lands on a position that was measured, never between two of them.',
    tryIt: 'Move the two sliders. Press Play to sweep the position.',
    dir: 11,
    bin: 13
  },
  {
    title: 'The result',
    text:
      'In the recorded run the cut cost 0.9 % less than the standard rule (AA-SAH) and 3.9 % less than PCA, on each of the 3 test seeds. The gain is small. Open Details for the numbers and the limits.',
    tryIt: 'Open Details below.',
    dir: 11,
    bin: 13
  }
]
