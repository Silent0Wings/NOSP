// The recorded numbers of winner 147 (one mesh, table, normal bins). Nothing here is measured on this page.
// Sources (repo paths):
//   winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md  line 4 (verdict), line 7 (evidence: faster %, slow
//     end of the 95 % interval, the GPU-plus-host counting, idea 145's plain table), line 10 (the gate).
//   winning_ideas/147_one_mesh_table_normal_bins/README.md      line 26 (ratios, A/A control), line 62 (lookup, idea 121's
//     network cost is in line 5).
//   winning_ideas/147_one_mesh_table_normal_bins/configs/table_normal_bins.json  line 26 (renderer).
// Signed values: positive = faster than the whole mesh, negative = slower.

export const RECORD = {
  verdict: 'PASS 3/3',
  finished: '2026-11-18',
  hardware: 'VALID',
  meshes: 9,
  viewsPerMesh: 108,
  seeds: 3,
  renderer: 'RTX 3080',
  lookupNs: 55,
  parentNetworkUs: '60 to 115',
  aaRatio: '1.0000 to 1.0001',
  aaHalfWidth: '0.0001944 to 0.0002935'
}

export const TIERS = [
  {
    name: 'T100k',
    ratio: 0.818,
    ciUpper: 0.8318,
    fasterPct: 18.2,
    slowEndPct: 16.8,
    addedPct: -51.8,
    table145Pct: 0.5
  },
  {
    name: 'T250k',
    ratio: 0.776,
    ciUpper: 0.7877,
    fasterPct: 22.4,
    slowEndPct: 21.2,
    addedPct: -47.9,
    table145Pct: -7.4
  },
  {
    name: 'T500k',
    ratio: 0.6664,
    ciUpper: 0.671,
    fasterPct: 33.4,
    slowEndPct: 32.9,
    addedPct: -29.3,
    table145Pct: -4.3
  }
]
