// Numbers of the recorded runs. Each figure is "faster than drawing the whole mesh" unless the text says otherwise.
// Rounded to whole percent. Nothing on this page is timed; these are the recorded numbers.

// Headline numbers per variant: the value at 100k, 250k and 500k triangles.
// `slower` means slower than drawing the whole mesh at every size.
export const HEADLINE = {
  every: { slower: true },
  onion: { pct: [16, 29, 45] },
  table: { pct: [37, 37, 52] },
  tuned: { pct: [42, 40, 52] },
  tunedTravel: { pct: [47, 43, 53] }
}

// The camera-speed limit of the table, against the whole mesh, per mesh size.
// Degrees per frame below which the cache pays, and the same as degrees per second at 60 frames per second.
export const LIMIT = [
  { size: '100k', degFrame: 0.3, degSecond: 17 },
  { size: '250k', degFrame: 0.7, degSecond: 41 },
  { size: '500k', degFrame: 1.8, degSecond: 106 }
]

export const DEMO_NOTE =
  'This demo shows the method, not the measurement. The cache logic runs in your browser on the T100k mesh the idea ran on, reduced from 92,507 to 25,228 triangles for the browser and cut into 512 parts. Where the network would answer, the demo works out the exact visible parts from the camera spot. The numbers come from the recorded runs.'

export const VARIANT_ROWS = [
  ['Network every frame (V1)', 'slower', 'slower', 'slower'],
  ['Onion cache (V2)', '16 %', '29 %', '45 %'],
  ['Table + network on a miss (V3)', '37 %', '37 %', '52 %'],
  ['Tuned onion, 4 anchors, 4-degree zone', '42 %', '40 %', '52 %'],
  ['Tuned onion, cache kept while travelling', '47 %', '43 %', '53 %'],
  ['Network for occlusion only (V4)', 'slower', 'slower', 'slower']
]

export const SPEED_ROWS = [
  ['0.125 degrees per frame', '31 % faster', '37 % faster', '46 % faster'],
  ['0.5 degrees per frame', '23 % slower', '13 % faster', '32 % faster'],
  ['2 degrees per frame', '148 % slower', '47 % slower', '3 % slower']
]

export const HOW = [
  'One machine: an RTX 3080 laptop GPU.',
  '9 meshes of one object each, at 100k, 250k and 500k triangles. Not a full scene.',
  'Smooth test paths in the main runs.',
  'Every cost of a cache is counted inside the timed number: the network or table lookup, the cache upkeep and the draw.',
  'One network run costs about 27 microseconds, whatever the mesh size.'
]

export const EXTRA = [
  'The live graphics-card culling these caches replace costs about 45 microseconds per frame on the small mesh. Drawing everything costs about 12. The caches are 62 % to 83 % faster than the live culling.',
  'The tuned onion is 31 %, 15 % and 12 % faster than the plain onion at 100k, 250k and 500k triangles.',
  'Parts wrongly skipped: about 1 % of the visible parts for the onion and the table, and 0.4 % to 0.6 % for the tuned onion. These are reported only, never a pass or fail. The read-out on this page counts them the same way.'
]

export const CAVEATS = [
  'One machine: an RTX 3080 laptop.',
  'Only 9 meshes of one object each, not a full scene.',
  'The main runs used smooth test paths. A fast or jerky camera is the honest limit, shown above.',
  'The tuned onion, and one confirmation run, had hardware records disturbed by background programs. Those records are not yet accepted as final.',
  'The zone and table sizes in this demo are set for display. They are not the recorded settings, except the 4-degree zone of the tuned onion.'
]
