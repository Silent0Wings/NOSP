// Numbers of the recorded run of idea 164 (full run 2026-11-19, PASS 3 of 3, pass unearned). Shown as % faster,
// rounded to one decimal, as the owner asked. Sources (winning_ideas/164_tiled_lights_wide_pose_table/):
//   GRADUATION.md line 4   verdict PASS 3/3, full run finished 2026-11-19
//   GRADUATION.md line 7   the % values, the 3.6 to 3.8 times, served shares, zero missed pairs, table MiB,
//                          the A/A control, the reported arms, the 9 meshes, 108 views, 3 seeds, 128 lights
//   GRADUATION.md line 12  "PASS UNEARNED" with the table lists' extra pairs per tier (359.4, 374.5, 378.5 %)
//   doc/ideas/catalog.json, entry 164: gate_note: the median and CI ratios (kept for tracing; not shown as ratios)
// "Derived" values are 100 % minus a recorded ratio; they are labelled on the page.

export const STATUS =
  'Status: PASS 3 of 3 in the full run of 2026-11-19, recorded as unearned (see below). Graduated by the owner\'s decision of 2026-11-19.'

export const RUN = {
  // catalog.json entry 164, gate_note: median_ratio_vs_binned, ci_upper_vs_binned, median_ratio_vs_plain,
  // ci_upper_vs_plain (kept as the recorded ratios so the page's % can be traced).
  ratios: {
    T100k: { binned: 0.562, binnedUpper: 0.6098, plain: 0.13, plainUpper: 0.141 },
    T250k: { binned: 0.5754, binnedUpper: 0.6213, plain: 0.1333, plainUpper: 0.1443 },
    T500k: { binned: 0.5798, binnedUpper: 0.6317, plain: 0.1351, plainUpper: 0.147 }
  }
}

// Per size: % faster (GRADUATION.md line 7), served share (line 7), table lists vs exact pairs (line 12).
export const TIERS = [
  { triangles: '100k', vsBinned: '43.8 %', vsPlain: '87.0 %', served: '98.5 %', listsMore: '359.4 %', boundBinned: '39.0 %', boundPlain: '85.9 %' },
  { triangles: '250k', vsBinned: '42.5 %', vsPlain: '86.7 %', served: '98.5 %', listsMore: '374.5 %', boundBinned: '37.9 %', boundPlain: '85.6 %' },
  { triangles: '500k', vsBinned: '42.0 %', vsPlain: '86.5 %', served: '97.8 %', listsMore: '378.5 %', boundBinned: '36.8 %', boundPlain: '85.3 %' }
]

export const DEMO_NOTE =
  'This is an illustration. Its scene has 40 lights (the recorded run uses 128) and 8 by 8 tiles. Its table is a stand-in built in your browser from 9 sample poses per cell and grown by one ring of tiles. Nothing here is timed: the checks counted are list entries, not milliseconds. The "Demo" figures on the counter come from this scene only.'

// Derived from the recorded upper ends of the 95 % range (catalog.json gate_note): 100 % minus the upper ratio.
export const BOUNDS =
  'Derived, not separately recorded: at the upper end of the 95 % range (10 000 resamples over whole directions), the wide table is at least 39.0 % / 37.9 % / 36.8 % faster than the binned lists and at least 85.9 % / 85.6 % / 85.3 % faster than no tiling, at 100k / 250k / 500k.'

export const GATE = [
  'Per size, the median over its 3 meshes is faster than the binned lists AND faster than no tiling, with the upper end of the 95 % range also faster than each.',
  'Each mesh counts at its worst of 3 draw-order seeds.',
  'Zero missed light-tile pairs on the held-out views (no light that reaches a tile is left off its list).',
  'The table serves at least half of the held-out views, else the result is incomplete. It serves 97.8 % to 98.5 %.'
]

export const HOW = [
  'One machine: a laptop with an RTX 3080 (the gate requires that renderer). The hardware record is valid and the machine was quiet.',
  '9 meshes, each at 100k, 250k and 500k triangles, 3 draw-order seeds, 128 point lights, 108 held-out views per mesh.',
  'Every arm runs the per-tile light loop inside its timed work, so the longer lists are paid for. The binned build and the table arm run on the CPU (one thread, AVX2). The hand-off to the GPU is counted.',
  'A control that times the same binned build twice agrees within 0.05 % of 1.',
  'The table takes 401 to 431 MiB per mesh (the limit is 512 MiB).'
]

export const REPORTED = [
  'The 16 x 4 x 4 layout: 6 % to 9 % slower than the wide table.',
  'Idea 148\'s narrow table: 49 % to 53 % slower than the wide table.',
  'No reported arm is faster than the wide table.'
]

export const CAVEATS = [
  'The record marks the pass unearned in all three sizes: the table lists hold more than 10 % more pairs than the exact lists (359 % to 379 % more). Growth above 10 % makes a pass unearned.',
  'The per-tile loop stands in for shading: one weight per light summed per tile, not the renderer\'s shading.',
  'The gated timing reuses one view\'s cell (a warm cache).',
  'The table is conservative by its cell bound and by counting on held-out views, not by a proof over every pose.',
  'Views whose pole cell has an exactly vertical view axis are not filled; the binned build serves them.',
  'One machine and one GPU; 9 meshes.'
]
