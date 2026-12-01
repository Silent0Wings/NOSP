# 210_denser_stored_views - summary (quick run)

gate: variant gate, faster or equal: for every mesh of winner 81's gate that idea 208 stored a denser view set for (three of its 26 meshes), on the held-out test views of idea 208: the denser-table arm's pooled median time ratio against winner 81's arm is at most 1.015, and the upper end of its 95 % bootstrap range over whole test directions is at most 1.015. Each arm's time counts its pick or lookup time inside the timed number. The forest arm is judged with the same function and reported. The A/A pair (two copies of the default SAH tree, sah_b over sah) is checked as validity. Store size and store build time are measured and stated, not criteria.

Fixed before any run (README, configs/denser.json). The variant gate is faster or equal with a 1.5 % allowance. Validity: the pins match, the tool's rejected planes equal the stored costs, the A/A pair (sah_b over sah) is clean, and the refit picks equal the stored picks.

## Deciding numbers per mesh

Time ratio of the denser-table arm over winner 81's arm, pooled medians with pick or lookup time counted; the upper end is of the 95 % bootstrap range over whole test directions.

| mesh | dense / w81 | upper 95 % | gate | forest / w81 (reported) | A/A sah_b / sah |
|---|---:|---:|---|---:|---:|
| high_depth_complexity | 1.0389 | 1.0411 | fail | 1.0755 (upper 1.0767) | 1.0000 |

Reported only, each arm against the default SAH tree (point ratios of pooled medians):

| mesh | plain / sah | w81 / sah | dense / sah | forest / sah |
|---|---:|---:|---:|---:|
| high_depth_complexity | 1.0068 | 0.8982 | 0.9331 | 0.9660 |

## Validity

- Pins: 31 pinned files matched.
- Stored picks: the recomputed kNN picks equal idea 208's stored picks on every mesh: high_depth_complexity True.
- Forest picks: the refit equals idea 208's stored forest picks: high_depth_complexity True.
- Rejected planes: the tool agrees with the stored costs on every arm and view (checked in the time stage).
- A/A pair (two copies of the default SAH tree, sah_b over sah): clean on every mesh (checked in the score stage).
- Leak check (idea 208): high_depth_complexity passed.

## Store size and build cost (measured, not criteria)

- high_depth_complexity: kNN table 1.642 MB at gap 13, 2.085 MB at gap 9 (1.27 times), 720 extra stored views; forest at gap 9: 13136 nodes, fit 1.72 s on the CPU.
- Counting the extra views for all nine meshes (idea 208, idea 188's tool): 219.5 s. Store build is that counting cost; the kNN table has no separate build step to time.

## Time by part

| part | seconds | share of the timed parts |
|---|---:|---:|
| pins | 0.0 | 0.2 % |
| build | 0.1 | 0.4 % |
| inputs | 0.0 | 0.1 % |
| pick_time | 1.3 | 9.6 % |
| forest_time | 2.3 | 17.1 % |
| time | 9.0 | 68.0 % |
| score | 0.6 | 4.6 % |

Timed parts total 13.2 s. Inside the time stage, idea 80's tool times traversal on the CPU, one thread; a tree is built before its timed loop and the builds are outside the timed numbers.
No neural network is trained or run here: the table is a kNN and the forest is fitted and predicted on the CPU, where their answers are used. The GPU is not used.

## Gate

Quick run: one mesh and 5 timed rounds, wiring only, never a verdict.