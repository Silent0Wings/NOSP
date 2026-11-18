// Every measured number on this page is copied from the idea 145 full run (written once by an extract script):
//   playground/_output/145_table_vs_live_occlusion/full/
// Nothing here is a guess; percentages are computed from these ratios in ui/format.js (shown by ui/guide.js) as (1 - ratio) * 100.

// verdict.json (verdict, passed, total, mode, finished_utc, detail, provenance.hardware) and hardware_run.md
// (heading "Measured run: VALID"). seeds: 05_score/scores.json per_mesh.<mesh>.lookup_ns keys.
export const RUN = {
  "verdict": "PASS",
  "passed": 3,
  "total": 3,
  "mode": "full",
  "finished": "2026-11-17T18:17:01+00:00",
  "hardwareRecord": "VALID",
  "cpu": "AMD Ryzen 9 5900HS with Radeon Graphics",
  "gpu": "NVIDIA GeForce RTX 3080 Laptop GPU",
  "detail": "every tier must satisfy median_ratio_vs_live < 1 and ci_upper_vs_live < 1: 3/3 pass",
  "seeds": [
    1337,
    2024,
    7
  ],
  "meshes": 9,
  "viewsPerMesh": 108,
  "directions": 36
}

// Per size tier.
//   ratio, ciUpper, aa, aaHalfWidth : verdict.json key_metrics (median_ratio_vs_live_<tier>, ci_upper_vs_live_<tier>,
//                                     aa_pooled_ratio_<tier>, aa_pooled_half_width_<tier>)
//   ciLower, directions, baseline   : 05_score/scores.json units.<tier>.gate.ci_lower, .directions, .baseline
//   tableVsFull (+ CiUpper), fullVsLive, netVsLive, live16VsLive : 05_score/scores.json units.<tier>.reported.*.median
//                                     (the same numbers as 06_summary/gate_summary.md "Reported (never gated)")
// ratio = table frame cost / faster live culler frame cost (pooled over views, worst seed, median over the meshes).
export const TIERS = [
  {
    "tier": "T100k",
    "meshes": 3,
    "directions": 36,
    "ratio": 0.010543034,
    "ciLower": 0.010023,
    "ciUpper": 0.011100738,
    "aa": 0.999934144,
    "aaHalfWidth": 6.6556e-05,
    "baseline": [
      "live16"
    ],
    "tableVsFull": 0.82129,
    "tableVsFullCiUpper": 0.825853,
    "fullVsLive": 0.012837,
    "netVsLive": 0.084797,
    "live16VsLive": 0.24945
  },
  {
    "tier": "T250k",
    "meshes": 3,
    "directions": 36,
    "ratio": 0.010169901,
    "ciLower": 0.00967,
    "ciUpper": 0.010709154,
    "aa": 1.000057814,
    "aaHalfWidth": 0.000122062,
    "baseline": [
      "live16"
    ],
    "tableVsFull": 0.84462,
    "tableVsFullCiUpper": 0.852106,
    "fullVsLive": 0.011935,
    "netVsLive": 0.073002,
    "live16VsLive": 0.341723
  },
  {
    "tier": "T500k",
    "meshes": 3,
    "directions": 36,
    "ratio": 0.009726024,
    "ciLower": 0.009226,
    "ciUpper": 0.010277083,
    "aa": 0.999830234,
    "aaHalfWidth": 0.000662375,
    "baseline": [
      "live16"
    ],
    "tableVsFull": 0.7141,
    "tableVsFullCiUpper": 0.720689,
    "fullVsLive": 0.01267,
    "netVsLive": 0.078568,
    "live16VsLive": 0.363849
  }
]

// Per mesh: 05_score/scores.json per_mesh.<mesh> (mean_frame_ns, drawn_group_share, holes_per_view_table, lookup_ns);
// the same rows as 06_summary/gate_summary.md "Per mesh". Arrays are per seed, in the order of RUN.seeds.
// *Ns = mean frame cost per view in nanoseconds = max(GPU, CPU) per draw + decision time.
export const MESHES = [
  {
    "mesh": "T100k_1",
    "tier": "T100k",
    "triangles": 92507,
    "groups": 1464,
    "views": 108,
    "fullNs": 12413.0,
    "liveNs": 3929194.6,
    "live16Ns": 980138.8,
    "tableNs": [
      12450.0,
      12408.5,
      12021.1
    ],
    "netNs": [
      83112.6,
      81633.6,
      81387.7
    ],
    "drawnLive": 0.6484,
    "drawnLive16": 0.9951,
    "drawnTable": [
      0.9998,
      0.9966,
      0.9616
    ],
    "holes": [
      0.0,
      0.0,
      0.028
    ],
    "lookupNs": [
      43.0,
      43.0,
      43.4
    ]
  },
  {
    "mesh": "T100k_2",
    "tier": "T100k",
    "triangles": 120414,
    "groups": 1902,
    "views": 108,
    "fullNs": 16028.3,
    "liveNs": 4522192.7,
    "live16Ns": 1248589.0,
    "tableNs": [
      12905.8,
      12829.9,
      13163.9
    ],
    "netNs": [
      96762.6,
      95573.6,
      93778.7
    ],
    "drawnLive": 0.8198,
    "drawnLive16": 1.0,
    "drawnTable": [
      0.7249,
      0.7191,
      0.7456
    ],
    "holes": [
      1.009,
      1.343,
      0.657
    ],
    "lookupNs": [
      43.4,
      47.3,
      43.8
    ]
  },
  {
    "mesh": "T100k_3",
    "tier": "T100k",
    "triangles": 86431,
    "groups": 1372,
    "views": 108,
    "fullNs": 10587.3,
    "liveNs": 3238198.2,
    "live16Ns": 560958.4,
    "tableNs": [
      5096.6,
      5101.8,
      5506.6
    ],
    "netNs": [
      137730.9,
      80255.4,
      75836.1
    ],
    "drawnLive": 0.4031,
    "drawnLive16": 0.7589,
    "drawnTable": [
      0.4374,
      0.4329,
      0.4833
    ],
    "holes": [
      0.102,
      0.111,
      0.056
    ],
    "lookupNs": [
      43.8,
      87.1,
      47.7
    ]
  },
  {
    "mesh": "T250k_1",
    "tier": "T250k",
    "triangles": 210815,
    "groups": 3315,
    "views": 108,
    "fullNs": 29622.5,
    "liveNs": 7020582.2,
    "live16Ns": 2421326.2,
    "tableNs": [
      25019.7,
      24811.4,
      24500.9
    ],
    "netNs": [
      159162.7,
      162565.9,
      154471.4
    ],
    "drawnLive": 0.7303,
    "drawnLive16": 0.9974,
    "drawnTable": [
      0.814,
      0.8028,
      0.7913
    ],
    "holes": [
      0.537,
      0.556,
      0.639
    ],
    "lookupNs": [
      58.2,
      49.2,
      54.7
    ]
  },
  {
    "mesh": "T250k_2",
    "tier": "T250k",
    "triangles": 208739,
    "groups": 3284,
    "views": 108,
    "fullNs": 27929.7,
    "liveNs": 6858959.3,
    "live16Ns": 2343861.4,
    "tableNs": [
      22976.4,
      23470.2,
      23117.8
    ],
    "netNs": [
      147147.5,
      209397.3,
      165098.4
    ],
    "drawnLive": 0.7002,
    "drawnLive16": 0.9716,
    "drawnTable": [
      0.8073,
      0.8285,
      0.8116
    ],
    "holes": [
      0.315,
      0.278,
      0.324
    ],
    "lookupNs": [
      78.5,
      66.8,
      85.2
    ]
  },
  {
    "mesh": "T250k_3",
    "tier": "T250k",
    "triangles": 202027,
    "groups": 3177,
    "views": 108,
    "fullNs": 27386.5,
    "liveNs": 6877863.7,
    "live16Ns": 2294541.3,
    "tableNs": [
      22979.7,
      22968.5,
      23335.3
    ],
    "netNs": [
      143294.0,
      137831.4,
      167505.1
    ],
    "drawnLive": 0.7012,
    "drawnLive16": 0.9775,
    "drawnTable": [
      0.8197,
      0.8164,
      0.835
    ],
    "holes": [
      0.204,
      0.204,
      0.176
    ],
    "lookupNs": [
      48.4,
      47.7,
      45.7
    ]
  },
  {
    "mesh": "T500k_1",
    "tier": "T500k",
    "triangles": 403068,
    "groups": 6318,
    "views": 108,
    "fullNs": 63730.6,
    "liveNs": 12860298.0,
    "live16Ns": 4679204.0,
    "tableNs": [
      45510.0,
      45433.3,
      42223.8
    ],
    "netNs": [
      302621.8,
      306811.1,
      312374.0
    ],
    "drawnLive": 0.6448,
    "drawnLive16": 0.9203,
    "drawnTable": [
      0.7281,
      0.7266,
      0.6782
    ],
    "holes": [
      0.583,
      0.648,
      0.944
    ],
    "lookupNs": [
      75.8,
      80.1,
      55.5
    ]
  },
  {
    "mesh": "T500k_2",
    "tier": "T500k",
    "triangles": 439678,
    "groups": 6889,
    "views": 108,
    "fullNs": 64847.2,
    "liveNs": 14023468.1,
    "live16Ns": 5297290.8,
    "tableNs": [
      53762.0,
      52325.5,
      51955.8
    ],
    "netNs": [
      364676.7,
      354193.8,
      417600.5
    ],
    "drawnLive": 0.7515,
    "drawnLive16": 0.9974,
    "drawnTable": [
      0.8184,
      0.7914,
      0.7846
    ],
    "holes": [
      0.472,
      0.741,
      0.667
    ],
    "lookupNs": [
      58.6,
      88.7,
      80.5
    ]
  },
  {
    "mesh": "T500k_3",
    "tier": "T500k",
    "triangles": 402375,
    "groups": 6308,
    "views": 108,
    "fullNs": 52686.8,
    "liveNs": 12223727.9,
    "live16Ns": 4158339.0,
    "tableNs": [
      36255.5,
      36756.7,
      36139.3
    ],
    "netNs": [
      276339.0,
      299005.7,
      326713.4
    ],
    "drawnLive": 0.6065,
    "drawnLive16": 0.9076,
    "drawnTable": [
      0.6292,
      0.6392,
      0.6269
    ],
    "holes": [
      0.602,
      0.37,
      0.676
    ],
    "lookupNs": [
      77.0,
      94.5,
      64.1
    ]
  }
]

// What one frame cost contains (gate text in verdict.json; README.md of the idea).
export const COUNTED = [
  'GPU time and CPU time of one draw of the view; the larger of the two is the frame cost.',
  'A depth clear at the start of every draw.',
  'Table arm: the recorded lookup time of the table, added to every frame.',
  'Live arms: the depth pre-pass, every box query and the conditional draws.',
  'Hardware back-face culling is on for every arm.'
]

// 06_summary/gate_summary.md "What this does not say", README.md and GRADUATED.md of the idea.
export const CAVEATS = [
  'One isolated view of one resident mesh with hot caches; not a game frame.',
  'The live cullers use box queries on idea 79’s groups. An engine with Hi-Z or a GPU-driven culling pass may be faster than both; that was not measured.',
  'The whole mesh with back-face culling only is also about 99 % faster than the live cullers. The harder comparison is table against whole mesh: 15.5 to 28.6 % faster.',
  'The table can remove a visible group (a hole): 0 to 1.3 groups per view. Reported, never gated; accepted by the owner.',
  'The table answers come from idea 132’s training views; the held-out views are unseen directions served by the nearest bucket.',
  'The lookup time is a recorded value added per frame, not re-timed in this run.',
  'One laptop and one GPU model (RTX 3080 Laptop). Far views only.',
  'Integrity mark of the idea: BROKEN, overridden by the owner at graduation (GRADUATED.md).',
  'This page does no timing. The browser draw only displays the recorded masks.'
]

export const SOURCES = [
  ['Verdict and gate', 'playground/_output/145_table_vs_live_occlusion/full/verdict.json'],
  ['Tier and mesh tables', 'playground/_output/145_table_vs_live_occlusion/full/05_score/scores.json and 06_summary/gate_summary.md'],
  ['Hardware record', 'playground/_output/145_table_vs_live_occlusion/full/hardware_run.md'],
  ['Mesh in the scene', 'playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj'],
  ['Table mask (seed 1337)', 'playground/_output/145_table_vs_live_occlusion/full/03_masks/T100k_3/table_seed1337.bin'],
  ['Live visible groups', 'playground/_output/145_table_vs_live_occlusion/full/04_timing/T100k_3/run_visible_live.bin and run_visible_live16.bin'],
  ['Per-view times', 'playground/_output/145_table_vs_live_occlusion/full/04_timing/T100k_3/run_draw.csv'],
  ['Camera positions', 'playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_3/poses.csv'],
  ['Grouping rule', 'playground/79_view_culled_imposter_buckets/cpp/src/x79_groups.cpp, re-applied to the OBJ and checked against playground/_output/100_occlusion_node_pruning/full/03_tree/T100k_3/tree.npz (group count, sizes, centroids)']
]
