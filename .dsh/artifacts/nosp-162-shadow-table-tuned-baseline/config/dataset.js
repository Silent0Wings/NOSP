// Numbers of the recorded run of idea 162 (full run 2026-11-19, PASS 3 of 3, graduated unchanged).
// Source: the idea's GRADUATION.md ("Evidence") and the idea card in its README.md. Each figure is the
// percent the table is faster, one decimal, which is 1 minus the recorded frame-cost ratio (0.6726 gives 32.7 %).
// Nothing here is timed on this page.

// Each row: mesh size in triangles, the table against the tuned flat light-frustum test, and against the whole-mesh draw.
export const TIERS = [
  { triangles: '100k', vsTuned: '32.7 %', vsWhole: '45.8 %' },
  { triangles: '250k', vsTuned: '38.7 %', vsWhole: '50.6 %' },
  { triangles: '500k', vsTuned: '46.3 %', vsWhole: '58.3 %' }
]

// Other arms of the same run. Reported only, never a pass or fail. Wording as the record gives it.
export const OTHER_ARMS = [
  { name: 'Idea 146\u2019s scalar flat loop', value: '37 % to 40 % slower than the tuned flat test' },
  { name: 'Idea 146\u2019s box tree', value: '130 % to 226 % slower than the tuned flat test' },
  { name: 'The tuned flat test', value: '14 % to 22 % faster than the whole-mesh draw' },
  { name: 'Idea 146 against the untuned flat test (its own baseline)', value: '49 % to 55 % faster (range as stated in this idea\u2019s record)' },
  { name: 'Per-pose best case (not a method)', value: '48 % to 60 % cheaper than the tuned flat test' }
]

export const DEMO_NOTE =
  'This demo shows the method, not the measurement. Its table is built here in your browser from sampled light spots, using ray casts against the block boxes. Nothing on this page is timed. The numbers above come from the recorded run.'

export const WHAT_CHANGED =
  'Idea 146 compared its table against a plain light-frustum loop: scalar, branchy, about 5.4 ns per box. This idea gives the baseline a tuned loop (boxes stored as separate arrays, AVX2), and the table arm uses the same loop, so both arms get the same code. A self-check confirms the tuned and the plain test keep the same groups. The table is still faster.'

export const HOW = [
  'One machine: an RTX 3080 laptop GPU.',
  '9 meshes, each at 100k, 250k and 500k triangles, 3 seeds, held-out light poses.',
  'Frame cost counts everything: the GPU pass, the CPU decision and the CPU hand-off to the GPU.',
  'Three arms per pose: the table, the tuned flat test and the whole-mesh draw, all in the same rounds.',
  'A control that draws the same arm twice stays within 0.06 % of itself.',
  'The tuned test has no setting tuned on held-out poses.'
]

export const CAVEATS = [
  'The comparison is against a stronger baseline than idea 146 used. The table\u2019s margin here is over the tuned test.',
  'Synthetic light poses on two distance shells. The table covers those shells only.',
  'The training labels and poses come from idea 146\u2019s run (same code path and meshes).',
  'One machine and one GPU: an RTX 3080 laptop.',
  'Only 9 meshes.',
  'Where a box sits exactly on a plane, the tuned test can differ from idea 146\u2019s test by a rounding step. This is reported, not counted.'
]
