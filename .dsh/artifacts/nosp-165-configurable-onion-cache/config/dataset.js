// Numbers of the recorded runs, from winning_ideas/165_configurable_onion_cache/GRADUATION.md (full run 2026-11-19,
// PASS 3/3) and README.md. Percentages are rounded to whole percent. Nothing on this page is timed.

export const SIZES = ['100k', '250k', '500k']

// Faster than drawing the whole mesh, per size (100k, 250k, 500k triangles).
export const HEADLINE = {
  per_view: { label: 'one view at a time', pct: [42, 40, 52] },
  tour: { label: 'kept while the camera travels between views', pct: [47, 43, 53] }
}

export const DEMO_NOTE =
  'This page shows the method, not the measurement. The cache logic runs in your browser on the T100k mesh the idea ran on, reduced from 92,507 to 25,228 triangles for the browser and cut into 512 parts. Where the network would answer, the demo works out the exact visible parts from the camera spot. The demo measures no time. The numbers are the recorded measurements from the full run.'

export const RECORDED_ROWS = [
  ['Faster than drawing the whole mesh, one view at a time (the gate)', '42 %', '40 %', '52 %'],
  ['Faster than winner 160’s setting (V2), one view at a time', '31 %', '15 %', '12 %'],
  ['Faster than drawing the whole mesh, kept while travelling (reported beside the gate)', '47 %', '43 %', '53 %'],
  ['Parts wrongly skipped, of the visible parts (reported only)', '0.43 %', '0.59 %', '0.41 %']
]

export const CONDITION = [
  'The record’s condition: the gains hold for a slow camera. The record reads this idea with idea 163, which measures the caches at six camera settings (0.125, 0.5 and 2 degrees per frame, and jumps every 16 or 4 frames).',
  'The catalog entry for idea 163 gives no break-even camera speed, so this page gives none. Where the gain ends is not measured for this idea.'
]

export const PRECHECK = [
  'Kept while travelling, 16 stored answers, a 2-degree zone, bucketed search: about 17 % / 9 % / 6 % of the frame (100k / 250k / 500k).',
  'One view at a time, one stored answer, a 4-degree zone: about 15 % / 8 % / 5 %, with about twice the wrongly reused parts.',
  'Stacked layers and adaptive zone sizes: under 2 % over one zone at equal fault.'
]

export const HOW = [
  'The network is idea 149’s trained network, read and not retrained. It runs on the graphics card only on a miss.',
  'Nine meshes (idea 96’s merged meshes), 108 held-out views each, 3 seeds; the worst seed of each mesh counts.',
  'Gate (declared): for each size, the median over the meshes is below winner 160’s setting and below the whole mesh, and the upper end of the 95 % range is below 1 against each.',
  'The settings were tuned on 24 separate tuning views and frozen before the held-out timing.',
  'The A/A control stayed within 0.15 % of 1. Every cost of the cache is counted inside the timed frame.',
  'The gate requires the RTX 3080 renderer.'
]

export const RECORD_STATUS = [
  'Graduated on 2026-11-19 by my decision (the choice ‘Graduate 165 now’). It did not pass the clean-pass rule.',
  'Performance hiccup: one CPU load sample of about 70 read 8.5 % against an 8 % limit, during the stage timing (OneDrive sync). Extra load can only slow the method, and it still passed.',
  'I accepted it because idea 149’s run in the same tool gave results within 0.5 % under foreign load and on a quiet machine.'
]

export const LIMITS = [
  'One machine and one object: nine meshes, not a full scene.',
  'Only the tuned setting (four stored answers, a 4-degree zone) is the recorded one. The sliders on this page are for display.',
  'The integrity check at graduation gave a review note: 108 views per mesh, under the 256 the check asks for.',
  'Wrongly skipped parts are reported only, never a pass or fail.'
]
