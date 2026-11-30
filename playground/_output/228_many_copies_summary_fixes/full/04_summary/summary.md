# 228_many_copies_summary_fixes - summary (full run)

Gate: Idea 228 (untimed re-score, not a win): idea 209's recorded raw rows are read by path and re-scored: the per-path win counts of the shared arm against each baseline (idea 209's summary printed a live count of 0), and the hole count of the tables arm where the recorded rows hold it. PASS means only that, on every scene size, the re-score reproduces idea 209's recorded per-seed median frame-time ratios within 0.0001, before the corrected counts are printed. Nothing is timed, trained or re-run here, and no gate of idea 209 is changed.

Decision: PASS (every scene size must satisfy reproduces_record == 1: 2/2 pass). Not a win: a PASS means only that the re-score reproduces idea 209's recorded medians.

Consistency: the re-score reproduces idea 209's recorded per-seed median ratios: 30 comparisons, largest difference 0.0000 (tolerance 0.0001).

## Per-path win counts of the shared arm (corrected)

| scene size | against | paths won | paths | idea 209's printed count |
|---|---|---:|---:|---|
| S160 | whole | 26 | 27 | 26 of 27 |
| S160 | live_frustum | 24 | 27 | 0 of 27 |
| S160 | live_hiz | 25 | 27 | not printed in 209's summary |
| S160 | per_copy | 11 | 27 | 11 of 27 |
| S160 | tables_168 | 20 | 27 | not printed in 209's summary |
| S640 | whole | 25 | 27 | 25 of 27 |
| S640 | live_frustum | 21 | 27 | 0 of 27 |
| S640 | live_hiz | 21 | 27 | not printed in 209's summary |
| S640 | per_copy | 9 | 27 | 9 of 27 |
| S640 | tables_168 | 20 | 27 | not printed in 209's summary |

Paths where the shared arm is not faster than live frustum culling (per-path median over the seed models):

- S160: mix_1_o7090, mix_4_o7090, slow_5_o6090.
- S640: fast_7_o6090, fast_8_o6090, mix_1_o7090, mix_3_o5090, mix_3_o6090, slow_5_o7090.

Idea 209's README (recorded text, by hand): faster than live frustum culling on S160 24 of 27; S640 21 of 27 paths; faster than the tables on S160 21 of 27; S640 20 of 27.

## Per-seed median ratios (shared over base, the record's statistic)

| scene size | base | seed 1337 | seed 2024 | seed 7 |
|---|---|---:|---:|---:|
| S160 | whole | 0.1920 | 0.1856 | 0.1925 |
| S160 | live_frustum | 0.4745 | 0.4547 | 0.4828 |
| S160 | live_hiz | 0.3342 | 0.3216 | 0.3255 |
| S160 | per_copy | 1.0003 | 1.0018 | 1.0030 |
| S160 | tables_168 | 0.6200 | 0.5825 | 0.5926 |
| S640 | whole | 0.1259 | 0.1196 | 0.1263 |
| S640 | live_frustum | 0.3360 | 0.3170 | 0.3478 |
| S640 | live_hiz | 0.3220 | 0.3102 | 0.3209 |
| S640 | per_copy | 1.0058 | 1.0077 | 1.0101 |
| S640 | tables_168 | 0.4487 | 0.4360 | 0.4261 |

## Holes (wrongly hidden pixels over visible pixels; reported only)

- S160 shared: hidden 16009 of visible 3219038 pixels, share 0.497 %.
- S160 per_copy: hidden 16045 of visible 3219038 pixels, share 0.498 %.
- S160 shared_fixed2: hidden 16049 of visible 3219038 pixels, share 0.499 %.
- S160 shared_old_net: hidden 19781 of visible 3219038 pixels, share 0.615 %.
- S640 shared: hidden 19074 of visible 2306898 pixels, share 0.827 %.
- S640 per_copy: hidden 18615 of visible 2306898 pixels, share 0.807 %.
- S640 shared_fixed2: hidden 18627 of visible 2306898 pixels, share 0.807 %.
- S640 shared_old_net: hidden 25257 of visible 2306898 pixels, share 1.095 %.
- tables_168: not recorded. Idea 209's holes CSVs hold no rows for the tables arm (idea 209's config says its holes were not measured). A new holes pass of the tool with the tables arm would be needed.

## Consistency rows

| scene size | base | seed | recorded | re-scored | difference | result |
|---|---|---|---:|---:|---:|---|
| S160 | whole | 1337 | 0.191996 | 0.191996 | 0.000000 | ok |
| S160 | whole | 2024 | 0.185555 | 0.185555 | 0.000000 | ok |
| S160 | whole | 7 | 0.192524 | 0.192524 | 0.000000 | ok |
| S160 | live_frustum | 1337 | 0.474488 | 0.474488 | 0.000000 | ok |
| S160 | live_frustum | 2024 | 0.454727 | 0.454727 | 0.000000 | ok |
| S160 | live_frustum | 7 | 0.482753 | 0.482753 | 0.000000 | ok |
| S160 | live_hiz | 1337 | 0.334220 | 0.334220 | 0.000000 | ok |
| S160 | live_hiz | 2024 | 0.321587 | 0.321587 | 0.000000 | ok |
| S160 | live_hiz | 7 | 0.325473 | 0.325473 | 0.000000 | ok |
| S160 | per_copy | 1337 | 1.000336 | 1.000336 | 0.000000 | ok |
| S160 | per_copy | 2024 | 1.001753 | 1.001753 | 0.000000 | ok |
| S160 | per_copy | 7 | 1.002957 | 1.002957 | 0.000000 | ok |
| S160 | tables_168 | 1337 | 0.620043 | 0.620043 | 0.000000 | ok |
| S160 | tables_168 | 2024 | 0.582522 | 0.582522 | 0.000000 | ok |
| S160 | tables_168 | 7 | 0.592648 | 0.592648 | 0.000000 | ok |
| S640 | whole | 1337 | 0.125933 | 0.125933 | 0.000000 | ok |
| S640 | whole | 2024 | 0.119599 | 0.119599 | 0.000000 | ok |
| S640 | whole | 7 | 0.126303 | 0.126303 | 0.000000 | ok |
| S640 | live_frustum | 1337 | 0.336027 | 0.336027 | 0.000000 | ok |
| S640 | live_frustum | 2024 | 0.317008 | 0.317008 | 0.000000 | ok |
| S640 | live_frustum | 7 | 0.347839 | 0.347839 | 0.000000 | ok |
| S640 | live_hiz | 1337 | 0.321998 | 0.321998 | 0.000000 | ok |
| S640 | live_hiz | 2024 | 0.310194 | 0.310194 | 0.000000 | ok |
| S640 | live_hiz | 7 | 0.320865 | 0.320865 | 0.000000 | ok |
| S640 | per_copy | 1337 | 1.005796 | 1.005796 | 0.000000 | ok |
| S640 | per_copy | 2024 | 1.007686 | 1.007686 | 0.000000 | ok |
| S640 | per_copy | 7 | 1.010050 | 1.010050 | 0.000000 | ok |
| S640 | tables_168 | 1337 | 0.448705 | 0.448705 | 0.000000 | ok |
| S640 | tables_168 | 2024 | 0.435995 | 0.435995 | 0.000000 | ok |
| S640 | tables_168 | 7 | 0.426139 | 0.426139 | 0.000000 | ok |

## Closed elsewhere (read, not re-run)

- Defect 2 (mixed-scene parity, 173 frames): winners/213_batched_cache_mixed_scenes (GRADUATION.md, README.md Result: batch parity 0 hash differences on both mixed scenes).
- Defect 3 (one batched call per frame): winners/211_shared_cache_non_blocking_batch (README.md Result), winners/212_batched_cache_mean_frame (GRADUATION.md: PASS 2/2), winners/213_batched_cache_mixed_scenes (README.md Result: PASS 2 of 2).

## Run time by stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.1 |
| rescore | 0.1 |
| consistency | 0.0 |

## Not verified

- Nothing is timed; the medians are the recorded ones, re-read from the recorded timing rows.
- Only the recorded runs: 27 paths and three seed models per scene size, T100k_1 single-mesh scenes.
- The mixed scene is not re-scored here (defect 2 is closed by winner 213).
- The count of paths where the tables arm is faster is taken from the recorded tables rows; no new run was made.
