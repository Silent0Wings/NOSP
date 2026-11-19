// The recorded measurements of idea 81. Every number the page prints comes from here, and each one names the
// line of the record it was copied from (paths relative to the repository root). Nothing is measured in the page.
// Values are copied as written in the record and only shortened for display (for example 0.840 is shown as 16 %
// faster, that is 1 - 0.840).

export const RECORD = {
  // winning_ideas/81_root_bvh_time_wider/GRADUATION.md line 4 (Verdict) and line 8 (Evidence).
  verdictText: 'PASS 26 of 26 meshes',
  meshesPassed: 26,
  meshesTotal: 26,

  // winning_ideas/81_root_bvh_time_wider/README.md line 39 (Outcome): median time of the picked root divided by
  // the default SAH tree, by scene type. Each type has only 3 or 4 meshes (same line).
  // "fasterPct" is 1 minus the recorded ratio, shown as a whole percent.
  sceneTypes: [
    { id: 'architecture', label: 'Architecture', ratio: '0.840', fasterPct: '16 %' },
    { id: 'clutter', label: 'Clutter', ratio: '0.858', fasterPct: '14 %' },
    { id: 'interior', label: 'Interior', ratio: '0.932', fasterPct: '7 %' },
    { id: 'organic', label: 'Organic', ratio: '0.952', fasterPct: '5 %' },
    { id: 'thin', label: 'Thin', ratio: '0.971', fasterPct: '3 %' },
    { id: 'low-poly', label: 'Low-poly', ratio: '0.979', fasterPct: '2 %' }
  ],

  // README.md line 39 (Outcome): the single mesh with the lowest and the highest ratio (the time of the picked root
  // divided by the default SAH tree). 0.133 is shown as 86.7 % faster, 0.986 as 1.4 % faster.
  rangeLow: '0.133',
  rangeHigh: '0.986',
  rangeFasterMax: '86.7 %',
  rangeFasterMin: '1.4 %',

  // README.md line 39 (Outcome): the A/A control (two copies of the default tree), ratio range and widest CI.
  aaRatioLow: '0.999',
  aaRatioHigh: '1.002',
  aaHalfWidthMax: '0.32 %',

  // README.md line 39 (Outcome): against plain bvh-index (reported, not gated), median by scene type.
  // Shown as the percent faster of the picked root over plain bvh-index.
  vsPlain: [
    { label: 'Interior', ratio: '0.945', fasterPct: '5.5 %' },
    { label: 'Architecture', ratio: '0.978', fasterPct: '2.2 %' },
    { label: 'Clutter', ratio: '0.978', fasterPct: '2.2 %' },
    { label: 'Organic', ratio: '0.984', fasterPct: '1.6 %' },
    { label: 'Low-poly', ratio: '0.986', fasterPct: '1.4 %' },
    { label: 'Thin', ratio: '0.989', fasterPct: '1.1 %' }
  ],
  // README.md line 39: below 1 on 25 of 26 meshes against plain bvh-index; its CI upper is below 1 on 24.
  vsPlainBelowOne: '25 of 26',
  vsPlainCiBelowOne: '24 of 26',

  // README.md line 39: the mesh at 0.133 is where the default SAH tree is poor; plain bvh-index is almost as fast
  // there (pick / plain 0.960). Recorded as a limit.
  poorSahMeshPickVsPlain: '0.960',

  // GRADUATION.md line 11 (Gate): every mesh needs ratio < 1 and a CI upper bound below 1, on held-out directions.
  // GRADUATION.md line 11: the A/A check needs a CI half-width of at most 0.5 %.
  gateAaHalfWidth: '0.5 %',
  gateAaRatioWithin: '0.25 %'
}
