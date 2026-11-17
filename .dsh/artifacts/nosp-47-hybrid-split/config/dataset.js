// Every number on this page is copied from a recorded run. Each entry names the file and key
// it came from. Nothing here is computed or estimated.
//
// Costs are ratios: a pooled counted traversal cost divided by another arm's cost on the same
// held-out views. Below 1.000 means cheaper. The gate for both ideas (declared in
// winning_ideas/_output/*/full/verdict.json key `gate`) is:
//   for every seed: H1 / H0 <= 1.0 (ratio_vs_node_wise) and H1 / heuristic < 1.0 (ratio_vs_heuristic)
// H1 is the fixed root plus node-wise prediction below it; H0 is fully node-wise; H2 uses each
// view's own label root (an oracle choice, reported only); heuristic is the longest-axis rule.

export const GATE = {
  h1VsH0Max: 1.0,        // gate: ratio_vs_node_wise <= 1
  h1VsHeuristicMax: 1.0  // gate: ratio_vs_heuristic < 1 (strict)
}

// Recorded runs. Source of every value: winning_ideas/_output/<idea>/full/verdict.json
// (keys named in the comments) and winning_ideas/_output/<idea>/full/10_summary/gate_summary.md
// (held-out view counts, fixed root axis and t, training view counts).
export const IDEAS = [
  {
    id: '47',
    title: 'Idea 47 · hybrid global/local split',
    shortTitle: 'Idea 47',
    // gate_summary.md, "dataset:" line (bunny_v240_r64_seed1337_fixed); "held-out views: 60"
    dataset: 'bunny_v240_r64_seed1337_fixed',
    heldOutViews: 60,         // gate_summary.md, "held-out views: 60"
    trainingViews: 180,       // gate_summary.md, "fixed root: ... (from 180 training views)"
    verdict: 'PASS',          // verdict.json key `verdict`
    passed: 3,                // verdict.json key `passed`
    total: 3,                 // verdict.json key `total`
    fixedRootAxis: 1,         // verdict.json key `fixed_root_axis` (1.0), gate_summary.md "axis 1"
    fixedRootT: 0.44,         // verdict.json key `fixed_root_t`
    regretTrain: 1.00683,     // verdict.json key `fixed_root_regret_train`
    regretHeldout: 1.00735,   // verdict.json key `fixed_root_regret_heldout`
    heuristicVsSah: 1.02724,  // verdict.json key `heuristic_vs_sah`
    parityRays: 81920,        // verdict.json key `parity_rays`
    parityHits: 12170,        // verdict.json key `parity_hits`
    parityMismatches: 0,      // verdict.json key `parity_mismatches`
    seeds: {
      1337: {
        h1VsH0: 0.99001,        // ratio_vs_node_wise_seed1337
        h1VsHeuristic: 0.98431, // ratio_vs_heuristic_seed1337
        h1VsSah: 1.01112,       // h1_vs_sah_seed1337
        h0VsSah: 1.02132,       // h0_vs_sah_seed1337
        h2VsSah: 1.00416,       // h2_vs_sah_seed1337
        h2VsH0: 0.98319,        // h2_vs_h0_seed1337
        labelsH1VsH0: 0.999,    // h1_labels_vs_h0_labels_seed1337
        axisAccH0: 0.65,        // h0_holdout_axis_accuracy_seed1337
        axisAccH1: 0.75         // h1_holdout_axis_accuracy_seed1337
      },
      7: {
        h1VsH0: 0.99198,        // ratio_vs_node_wise_seed7
        h1VsHeuristic: 0.98224, // ratio_vs_heuristic_seed7
        h1VsSah: 1.00899,       // h1_vs_sah_seed7
        h0VsSah: 1.01715,       // h0_vs_sah_seed7
        h2VsSah: 1.00645,       // h2_vs_sah_seed7
        h2VsH0: 0.98948,        // h2_vs_h0_seed7
        labelsH1VsH0: 0.999,    // h1_labels_vs_h0_labels_seed7
        axisAccH0: 0.64286,     // h0_holdout_axis_accuracy_seed7
        axisAccH1: 0.75714      // h1_holdout_axis_accuracy_seed7
      },
      42: {
        h1VsH0: 0.98935,        // ratio_vs_node_wise_seed42
        h1VsHeuristic: 0.98170, // ratio_vs_heuristic_seed42
        h1VsSah: 1.00844,       // h1_vs_sah_seed42
        h0VsSah: 1.01930,       // h0_vs_sah_seed42
        h2VsSah: 1.00487,       // h2_vs_sah_seed42
        h2VsH0: 0.98584,        // h2_vs_h0_seed42
        labelsH1VsH0: 0.999,    // h1_labels_vs_h0_labels_seed42
        axisAccH0: 0.64524,     // h0_holdout_axis_accuracy_seed42
        axisAccH1: 0.75476      // h1_holdout_axis_accuracy_seed42
      }
    }
  },
  {
    id: '61',
    title: 'Idea 61 · confirmation of idea 47',
    shortTitle: 'Idea 61',
    // gate_summary.md, "dataset:" line (bunny_v1024_r64_seed1337_fixed)
    dataset: 'bunny_v1024_r64_seed1337_fixed',
    heldOutViews: 256,        // gate_summary.md, "held-out views: 256"
    trainingViews: 768,       // gate_summary.md, "fixed root: ... (from 768 training views)"
    verdict: 'PASS',          // verdict.json key `verdict`
    passed: 3,
    total: 3,
    fixedRootAxis: 1,         // verdict.json key `fixed_root_axis`
    fixedRootT: 0.44,         // verdict.json key `fixed_root_t`
    regretTrain: 1.00657,     // verdict.json key `fixed_root_regret_train`
    regretHeldout: 1.00671,   // verdict.json key `fixed_root_regret_heldout`
    heuristicVsSah: 1.02974,  // verdict.json key `heuristic_vs_sah`
    parityRays: 81920,        // verdict.json key `parity_rays`
    parityHits: 11630,        // verdict.json key `parity_hits`
    parityMismatches: 0,      // verdict.json key `parity_mismatches`
    seeds: {
      1337: {
        h1VsH0: 0.98987,        // ratio_vs_node_wise_seed1337
        h1VsHeuristic: 0.98103, // ratio_vs_heuristic_seed1337
        h1VsSah: 1.01020,       // h1_vs_sah_seed1337
        h0VsSah: 1.02055,       // h0_vs_sah_seed1337
        h2VsSah: 1.00331,       // h2_vs_sah_seed1337
        h2VsH0: 0.98311,        // h2_vs_h0_seed1337
        labelsH1VsH0: 1.00043,  // h1_labels_vs_h0_labels_seed1337
        axisAccH0: 0.68415,     // h0_holdout_axis_accuracy_seed1337
        axisAccH1: 0.74386      // h1_holdout_axis_accuracy_seed1337
      },
      7: {
        h1VsH0: 0.99177,        // ratio_vs_node_wise_seed7
        h1VsHeuristic: 0.98193, // ratio_vs_heuristic_seed7
        h1VsSah: 1.01114,       // h1_vs_sah_seed7
        h0VsSah: 1.01952,       // h0_vs_sah_seed7
        h2VsSah: 1.00557,       // h2_vs_sah_seed7
        h2VsH0: 0.98632,        // h2_vs_h0_seed7
        labelsH1VsH0: 1.00043,  // h1_labels_vs_h0_labels_seed7
        axisAccH0: 0.67578,     // h0_holdout_axis_accuracy_seed7
        axisAccH1: 0.74163      // h1_holdout_axis_accuracy_seed7
      },
      42: {
        h1VsH0: 0.99081,        // ratio_vs_node_wise_seed42
        h1VsHeuristic: 0.98197, // ratio_vs_heuristic_seed42
        h1VsSah: 1.01117,       // h1_vs_sah_seed42
        h0VsSah: 1.02055,       // h0_vs_sah_seed42
        h2VsSah: 1.00378,       // h2_vs_sah_seed42
        h2VsH0: 0.98357,        // h2_vs_h0_seed42
        labelsH1VsH0: 1.00043,  // h1_labels_vs_h0_labels_seed42
        axisAccH0: 0.67578,     // h0_holdout_axis_accuracy_seed42
        axisAccH1: 0.74777      // h1_holdout_axis_accuracy_seed42
      }
    }
  }
]

export const SEEDS = [1337, 7, 42]

// Dataset-wide constants the illustration uses. Both runs fix the root at the same plane.
export const SHARED = {
  seedsSource: 'verdict.json key `h1_vs_sah_seed*` etc.; seeds 1337, 7, 42 (gate_summary.md "seeds:")',
  // gate_summary.md, "gate:" line and 47 README "Owner note": thresholds confirmed as written.
  thresholdsNote: 'Thresholds confirmed by the owner as written (playground README, 2026-11-10 note).',
  // 47 verdict.json key `detail` and gate_summary.md: the SAH comparison is reported, not gated.
  sahNote: 'The gate does not compare against SAH. H1 costs more than a plain SAH tree on every seed of both runs.'
}
