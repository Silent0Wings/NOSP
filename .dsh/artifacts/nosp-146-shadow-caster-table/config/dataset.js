// Numbers of the recorded run (full run 2026-11-18, PASS 3 of 3). Rounded to whole percent.
// Each row: mesh size in triangles, and how much faster the table is than each baseline.
export const TIERS = [
  { triangles: '100k', vsFlat: '49 %', vsTree: '67 %', vsWhole: '41 %' },
  { triangles: '250k', vsFlat: '51 %', vsTree: '71 %', vsWhole: '44 %' },
  { triangles: '500k', vsFlat: '55 %', vsTree: '81 %', vsWhole: '52 %' }
]

// Share of the groups that should cast a shadow and were skipped by the table (reported, never a pass or fail).
export const SKIPPED = '0.2 % to 0.8 %'

export const DEMO_NOTE =
  'This demo shows the method, not the measurement. Its table is built here in your browser from 6 sampled light spots in each of 48 cells (16 directions around the mesh, 3 heights), using ray casts against the block boxes. The recorded run used 8192 training light poses per seed. Nothing on this page is timed. The numbers above come from the recorded run.'

export const HOW = [
  'One machine: an RTX 3080 laptop GPU.',
  '9 meshes, each at 100k, 250k and 500k triangles, 3 seeds, held-out light poses.',
  'Frame cost counts everything: the GPU pass, the CPU decision (frustum planes, table lookup, box tests) and the CPU hand-off to the GPU.',
  'A control that draws the same mesh from two uploads stays within 0.02 % of itself.',
  'The table takes 0.4 MB to 2.7 MB per mesh.'
]

export const CAVEATS = [
  'Plain frustum culling is itself 9 % to 18 % slower than drawing the whole mesh on these meshes. The frustum test alone does not pay here.',
  'One machine and one GPU: an RTX 3080 laptop.',
  'Only 9 meshes.',
  'The strength of the plain light-frustum loop, the baseline of every number above, is being audited.',
  'The table skips 0.2 % to 0.8 % of the groups that should cast a shadow. These misses are reported, not counted as a pass or fail.'
]
