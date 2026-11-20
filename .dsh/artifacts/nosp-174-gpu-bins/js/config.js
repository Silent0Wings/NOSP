// Settings of the illustration. The numbers the page prints come from js/results.js (the recorded runs); these values
// only drive the picture.
export const CONFIG = {
  babylonVersion: '8.56.2',
  // Vertical field of view of the camera, in radians (the same in the culling test).
  fov: 0.8,
  // Radians per second when Play is pressed (about 40 seconds for one turn).
  spin: 0.16,
  // Radius of one object (the ball of the illustration) and the distance between neighbours.
  radius: 0.9,
  spacing: 3.0,
  // Object grid per scene size: columns and rows.
  layout: { 10: [5, 2], 40: [8, 5], 160: [20, 8] },
  // Camera distance from the middle of the grid, per scene size, and its height angle.
  distance: { 10: 13, 40: 24, 160: 42 },
  pitch: 0.5,
  dragRadiansPerPixel: 0.006
}

// Scene colours per theme. The CSS tokens of the page live in css/style.css (the same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    bins: ['#7fb2ff', '#58d68d', '#ffb84d', '#ff7a59', '#c792ea', '#4fd1d9']
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    bins: ['#2456c4', '#1d7a4a', '#b8731a', '#c23c20', '#7b3fb0', '#11808a']
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The three ways of the switch. Plain names; the meter shows the recorded frame time of each.
export const METHODS = {
  table: { label: 'Table alone', short: 'Table only', bins: false },
  processor: { label: 'Bins on the processor', short: 'Bins on the processor', bins: true },
  gpu: { label: 'Bins in one GPU pass', short: 'Bins in one GPU pass', bins: true }
}

// The guided demo: each step sets the switch. Plain sentences.
export const STEPS = [
  {
    title: 'The table alone',
    text:
      'A stored table keeps only the groups that can face the camera from where it stands. Every triangle of those groups is sent to the graphics card.',
    method: 'table'
  },
  {
    title: 'Bins on the processor',
    text:
      'Each group is split into bins: triangles that face the same way. A bin that faces away is switched off. The processor checks every bin itself, and in the scene test that check cost more than it saved.',
    method: 'processor'
  },
  {
    title: 'Bins in one GPU pass',
    text:
      'One pass on the graphics card decides every bin each frame. The picture hardly changes from step 2; what changes is the cost, shown on the meter.',
    method: 'gpu'
  }
]
