// Settings of the illustration. The numbers the page prints come from js/results.js (the recorded counts of idea 176);
// these values only drive the drawing.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Shadow rays drawn per batch (a picture, not the 60,000 per case of the record).
  raysDrawn: 60,
  // Length of a drawn ray, in scene units.
  rayLength: 40
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    object: '#2b3446',
    box: '#7fb2ff',
    plane: '#ffb84d',
    free: '#a3acbd',
    hit: '#ff7a59'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    object: '#b9c3d6',
    box: '#2456c4',
    plane: '#c27a10',
    free: '#4a5366',
    hit: '#c23c20'
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The four tree arms of the record, in the order of the switch.
export const ARMS = [
  { key: 'sah_default', label: 'Default tree', title: 'The default tree: its first cut is the middle of the object.' },
  { key: 'bvh_index', label: 'Plain tree', title: 'The plain tree (bvh-index), with no cut chosen for the sun.' },
  { key: 'best_panel', label: 'Best fixed tree', title: 'The best fixed tree for each mesh, picked from a panel of six trees.' },
  { key: 'rule75_sun', label: 'Winners 75/81 rule', title: 'The rule of winners 75 and 81: the first cut is picked once per object for this sun.' }
]

// The three fixed suns (the three of idea 169). The directions are drawn for the picture, not measured.
export const SUNS = [
  { dir: [-0.55, 0.7, 0.45], label: 'Sun 1' },
  { dir: [0.6, 0.55, -0.5], label: 'Sun 2' },
  { dir: [0.15, 0.4, 0.9], label: 'Sun 3' }
]

export const SIZES = [10, 40, 160]

// The guided tour: each step sets the switches. Plain sentences.
export const STEPS = [
  {
    title: 'Shadow rays',
    text:
      'Rays go from points on the ground and on the sunny sides of the objects towards the sun. A ray that meets an object is in its shadow (red).',
    try: 'Press Fire rays to draw a new batch. Drag the scene to turn it.'
  },
  {
    title: 'One tree per object',
    text:
      'Each object has a search tree. Its first cut is one plane (orange). The default tree cuts in the middle; the rule of winners 75 and 81 picks the cut once for this sun.',
    try: 'Switch between the trees and watch the cut move.'
  },
  {
    title: 'Counting the box tests',
    text:
      'Every box a ray tests is counted. The counter shows the recorded number of box tests per ray for the chosen size and sun. Against the best fixed tree, the rule is not cheaper.',
    try: 'Change the scene size and the sun. The counter follows the record.'
  }
]
