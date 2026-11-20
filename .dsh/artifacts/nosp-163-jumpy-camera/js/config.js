// Settings of the illustration. Every number the page prints comes from js/results.js (the recorded run) or from the
// two constants marked "recorded" below; the rest only drives the picture.
export const CONFIG = {
  babylonVersion: '8.56.2',
  fov: 0.8,
  // Camera orbit: radius and height around the object (illustration).
  orbitRadius: 9,
  orbitHeight: 2.6,
  // Half-width of the cache zone, in degrees of orbit, drawn wider than the real zone so it can be seen (illustration).
  zoneHalfDeg: 15,
  partSize: 0.62
}

// Recorded speeds (degrees per frame) and jump intervals (frames; 0 = no jumps). Only these combinations were measured.
export const SPEEDS = [0.125, 0.5, 2]
export const JUMPS = [0, 16, 4]
export const JUMP_LABEL = ['No jumps', 'Jump every 16 frames', 'Jump every 4 frames']
// Size tiers: triangle counts of the meshes (100k, 250k, 500k class).
export const SIZES = ['T100k', 'T250k', 'T500k']
export const SIZE_LABEL = ['100k triangles', '250k triangles', '500k triangles']

// Cost of one network run, in microseconds. Recorded in owner_decisions.md item 143 (d) (main-session note on the
// idea 163 build, not a field of the run summary).
export const NET_RUN_US = 27

// Scene colours per theme. The CSS tokens of the page live in css/style.css (same two palettes).
export const THEMES = {
  dark: {
    clear: '#0b0c10',
    ground: '#161922',
    drawn: '#7fb2ff',
    skip: '#ffb84d',
    zone: '#58d68d',
    miss: '#ff7a59',
    anchor: '#eef1f7'
  },
  light: {
    clear: '#eef1f6',
    ground: '#d9deea',
    drawn: '#2456c4',
    skip: '#c27a10',
    zone: '#1d7a4a',
    miss: '#c23c20',
    anchor: '#141821'
  }
}

export function palette(name) {
  return THEMES[name] || THEMES.dark
}

// The guided walk. Each step sets the controls. Plain sentences.
export const STEPS = [
  {
    title: 'A slow turn: the cache pays',
    text:
      'The camera turns 0.125 degrees per frame. The stored answer covers most frames, so the faint amber parts are skipped and the zone (green) is hit again and again.',
    speed: 0.125,
    jump: 0,
    size: 'T100k'
  },
  {
    title: 'A faster turn: the cache misses more',
    text:
      'At 0.5 degrees per frame the camera leaves the zone sooner. Each miss runs the small network again, and the table has to be made again; the red flash marks a miss.',
    speed: 0.5,
    jump: 0,
    size: 'T100k'
  },
  {
    title: 'Jumps: the cache misses at once',
    text:
      'A jump moves the camera somewhere new every 4 frames. The stored answer no longer fits, so the cache loses even at the slow turn on a small mesh.',
    speed: 0.125,
    jump: 4,
    size: 'T100k'
  }
]
