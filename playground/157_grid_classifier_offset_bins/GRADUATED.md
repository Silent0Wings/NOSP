# Graduated: 157_grid_classifier_offset_bins

This idea graduated to the winning ideas on 2026-11-19 (commit `ec77adc0251f94db999f5094bda8cd99f8528f63`).

- **Frozen copy:** [`winning_ideas/157_grid_classifier_offset_bins/`](../../winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md), with its full-run data in `winning_ideas/_output/157_grid_classifier_offset_bins/full/`
- **Verdict:** PASS 3/3; integrity REVIEW
- **Evidence:** Confirmation run 2026-11-19 PASS 3/3 seeds (1337, 2024, 7), worst seed decides, hardware record VALID, quiet machine: the grid classifier with the offset as 21 x 25 bin logits gives a split cost 0.9 % below AA-SAH (ratio 0.9910, 95 % upper 0.9934) and 3.9 % below the PCA baseline (ratio 0.9612, upper 0.9632) on every seed (seed spread 0.9909 to 0.9910); decision time 1.5 microseconds mean, 2.0 at the 99th percentile (limits 100 and 20), by a hand-written AVX2 network on the CPU, where its answer is used (accepted by the owner); trained on the GPU. It beats its ablation (the plain 21 x 25 grid) on the same views for every seed; the gap to the exhaustive search (the label source, not a method) is 0.24 %. The first run of 2026-11-18 on one seed gave the same 0.9 % (kept as full_1seed_2026-11-18). Gate accepted as proposed and declared by the owner, who chose 'Confirm on 3 seeds first' (owner_decisions items 126, 138, 150). The gain is small (0.9 %) and is a counted cost, not a measured frame time.

This folder stays the runnable one: re-run the idea here. Nothing was removed.
