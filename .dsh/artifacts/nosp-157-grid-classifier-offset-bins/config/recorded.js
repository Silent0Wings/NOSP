// The recorded measurements of idea 157. Every number the page prints comes from here, and each one names the
// line of the record it was copied from (paths relative to the repository root). Nothing is measured in the page.
// Values are copied as written in the record and only shortened for display (for example 1 - 0.9910 is shown as 0.9 %).

export const RECORD = {
  // winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md line 7 (Evidence): PASS 3/3 seeds, worst seed decides.
  seeds: [1337, 2024, 7],
  verdict: 'PASS 3 of 3 seeds',

  // GRADUATION.md line 7: cost ratio on the worst seed, 0.9910 vs AA-SAH and 0.9612 vs PCA.
  gainVsAaSah: '0.9 %',
  gainVsPca: '3.9 %',
  // GRADUATION.md line 7: "95 % upper 0.9934" (AA-SAH) and "0.9632" (PCA), worst seed.
  upperAaSah: '0.9934',
  upperPca: '0.9632',
  // GRADUATION.md line 7: gap to the exhaustive search (the label source, not a method).
  gapToBest: '0.24 %',
  // GRADUATION.md line 7: "1.5 microseconds mean, 2.0 at the 99th percentile" (worst seed).
  decisionMeanUs: '1.5',
  decisionP99Us: '2.0',
  // GRADUATION.md line 12 (Detail): the limits of the gate.
  limitMeanUs: '100',
  limitP99Us: '20',

  // GRADUATION.md line 12 (Detail), per seed: the cost ratios as percent gains, and the decision times in microseconds.
  rows: [
    { seed: 1337, aa: '0.9 %', pca: '3.9 %', mean: '1.29', p99: '1.52' },
    { seed: 2024, aa: '0.9 %', pca: '3.9 %', mean: '1.51', p99: '1.99' },
    { seed: 7, aa: '0.9 %', pca: '3.9 %', mean: '1.27', p99: '1.68' }
  ],

  // README.md line 79 (Network): about 91 k weights; one decision reads about 26 k of them.
  weights: '91 k',
  weightsRead: '26 k'
}
