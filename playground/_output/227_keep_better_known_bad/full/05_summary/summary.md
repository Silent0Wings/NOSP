# 227_keep_better_known_bad - summary (full run)

Deciding number: keep-better holds the tree leg (worst of 3 seed models: median at most 1 % worse and no mesh more than 3 % worse) on 3 of 4 gated draws (all must). draw 217: median -4.43 %, worst mesh -1.48 %; draw 221: median -9.99 %, worst mesh -1.84 %; draw 225A: median -3.75 %, worst mesh -0.42 %; draw 225C: median -9.38 %, worst mesh +8.17 %.

gate: Idea 227 (decision 375): idea 226's drift picker with keep-better is replayed UNTIMED, with idea 226's tool, on the held meshes and held motion files of the draws where the plain picker broke the tree limit (read by path, pinned by sha256 of the mesh files): idea 217's held draw, idea 221's held draw, idea 225's draw A and idea 225's draw C. PASS when on every draw of the 4 draws the tree cost (SAH sum over the 400 frames of every held path) of the picker with keep-better against the growth rule (growth:2.5), worst of the three seed models (the largest median and the largest worst mesh, each on its own), is at most 1.0 % worse at the median over the draw's 12 meshes and has no mesh more than 3.0 % worse. A pass graduates idea 226, confirmed by idea 227; a fail leaves idea 226 a recorded pass that is not a winner. Idea 224's draw and idea 225's draw B, and the plain picker and the retry net on every draw, are reported with the same reading and never decide. Before anything is judged, the replayed tree cost of the plain picker and of the retry net must reproduce the per-mesh numbers on record in ideas 221, 224 and 225 within 0.01 points of percent (idea 217 has no record for this picker family and is skipped there). A mismatch, an empty pin, a replay that produced no row, or a keep arm that judged no rebuild on a mesh ends the run INCOMPLETE or ERROR, never FAIL. Nothing is timed.

Tree leg of gate C (decision 358) with idea 226's keep-better picker, replayed untimed on the 4 draws where the plain picker broke the tree limit; nothing is trained, picked or timed here.

## Tree cost against the growth rule, per draw (worst of the three seed models; the seed model that gives each number in brackets)

| draw | gated | plain picker: median | plain picker: worst mesh | retry net: median | retry net: worst mesh | keep-better: median | keep-better: worst mesh | keep-better |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 217 (idea 217 held draw) | GATED | -1.83 % (s7) | +0.42 % (s1337) | -1.83 % (s7) | +0.02 % (s1337) | -4.43 % (s7) | -1.48 % (s7) | pass |
| 221 (idea 221 held draw) | GATED | -2.15 % (s1337) | +5.04 % (s2024) | -2.15 % (s1337) | +0.84 % (s1337) | -9.99 % (s2024) | -1.84 % (s2024) | pass |
| 224 (idea 224 held draw) | no | -2.06 % (s1337) | +0.08 % (s2024) | -1.83 % (s1337) | +0.08 % (s2024) | -7.79 % (s2024) | -1.02 % (s2024) | reported only |
| 225A (idea 225 draw A) | GATED | -1.13 % (s1337) | +6.04 % (s1337) | -1.13 % (s1337) | +0.84 % (s1337) | -3.75 % (s1337) | -0.42 % (s7) | pass |
| 225B (idea 225 draw B) | no | -1.45 % (s1337) | +1.55 % (s1337) | -1.42 % (s1337) | +1.55 % (s1337) | -8.27 % (s2024) | -1.14 % (s2024) | reported only |
| 225C (idea 225 draw C) | GATED | -2.70 % (s1337) | +16.97 % (s7) | -2.40 % (s1337) | +10.30 % (s7) | -9.38 % (s7) | +8.17 % (s7) | fail |

Decision: FAIL (every draw must satisfy tree_median_within == 1 and tree_mesh_within == 1: 3/4 pass).

Verdict: FAIL. What it means: a pass graduates idea 226, confirmed by idea 227; a fail leaves idea 226 a recorded pass that is not a winner.

The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the picker is mlp_ratio_h8_k0 at 0.4055, three seed models; the retry net is idea 224's (M = 0.1, K = 32, R = 3). Nothing is trained, picked or timed here: the time of keep-better was gated on fresh draws in idea 226 (5.4 to 6.5 % faster on three draws) and is not measured or claimed on these.

## Draw 217 (idea 217 held draw; 12 meshes; held path ids 124 to 139)

### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)

| mesh | plain picker | retry net | keep-better |
|---|---:|---:|---:|
| H1_T100k_2 | -1.79 % | -1.79 % | -1.79 % |
| H1_T100k_3 | -3.71 % | -3.71 % | -3.61 % |
| H2_T100k_1 | -0.71 % | -0.71 % | -1.48 % |
| H2_T100k_2 | -2.10 % | -2.10 % | -1.96 % |
| H3_T100k_2 | -2.37 % | -2.37 % | -6.14 % |
| H3_T100k_3 | -1.27 % | -1.27 % | -6.40 % |
| H4_T100k_1 | -1.86 % | -1.86 % | -5.25 % |
| H4_T100k_2 | -0.39 % | -0.40 % | -15.87 % |
| H4_T100k_3 | -1.64 % | -1.64 % | -1.57 % |
| HS1_T100k_2 | -3.18 % | -3.20 % | -2.81 % |
| HS2_T100k_1 | -2.35 % | -2.44 % | -9.09 % |
| HS2_T100k_2 | +0.42 % | +0.02 % | -7.67 % |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| family | worst path | seed model | mesh | path index | paths over the guard |
|---|---:|---|---|---:|---:|
| plain picker (no suffix) | +33.80 % | nonet_s1337 | H3_T100k_3 | 9 | 12 |
| retry net | +33.80 % | net_s1337 | H3_T100k_3 | 9 | 12 |
| keep-better | +33.77 % | keep_s1337 | H3_T100k_3 | 9 | 9 |

## Draw 221 (idea 221 held draw; 12 meshes; held path ids 146 to 161)

### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)

| mesh | plain picker | retry net | keep-better |
|---|---:|---:|---:|
| H1_T100k_1 | +0.78 % | +0.78 % | -1.84 % |
| H1_T100k_2 | -1.88 % | -1.90 % | -8.93 % |
| H1_T100k_3 | -0.85 % | -1.06 % | -11.43 % |
| H2_T100k_1 | +0.81 % | +0.84 % | -10.22 % |
| H2_T100k_2 | +5.04 % | -0.40 % | -2.81 % |
| H2_T100k_3 | -2.36 % | -2.36 % | -2.53 % |
| H3_T100k_2 | -4.11 % | -4.20 % | -15.29 % |
| H4_T100k_1 | -1.22 % | -1.13 % | -10.87 % |
| H4_T100k_2 | -3.71 % | -3.71 % | -9.32 % |
| H4_T100k_3 | -5.48 % | -5.48 % | -17.51 % |
| HS1_T100k_1 | -1.90 % | -1.90 % | -2.41 % |
| HS1_T100k_3 | -7.03 % | -6.70 % | -23.53 % |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| family | worst path | seed model | mesh | path index | paths over the guard |
|---|---:|---|---|---:|---:|
| plain picker (no suffix) | +140.57 % | nonet_s7 | H2_T100k_2 | 3 | 7 |
| retry net | +52.56 % | net_s2024 | H2_T100k_1 | 3 | 7 |
| keep-better | +15.01 % | keep_s2024 | H1_T100k_1 | 13 | 2 |

## Draw 225A (idea 225 draw A; 12 meshes; held path ids 180 to 195)

### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)

| mesh | plain picker | retry net | keep-better |
|---|---:|---:|---:|
| HA1_T100k_1 | +0.08 % | -0.18 % | -0.42 % |
| HA1_T100k_2 | -1.07 % | -1.07 % | -2.98 % |
| HA1_T100k_3 | -0.64 % | -0.64 % | -12.44 % |
| HA2_T100k_1 | -0.99 % | -0.99 % | -8.74 % |
| HA2_T100k_2 | +6.04 % | +0.20 % | -3.67 % |
| HA3_T100k_2 | -8.21 % | -8.24 % | -14.76 % |
| HA3_T100k_3 | -1.65 % | -1.65 % | -1.72 % |
| HA4_T100k_1 | -2.76 % | -2.76 % | -3.24 % |
| HAS1_T100k_1 | -2.72 % | -2.72 % | -2.84 % |
| HAS1_T100k_2 | -0.52 % | -0.57 % | -9.55 % |
| HAS1_T100k_3 | +0.88 % | +0.84 % | -0.51 % |
| HAS2_T100k_1 | -0.97 % | -0.97 % | -4.85 % |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| family | worst path | seed model | mesh | path index | paths over the guard |
|---|---:|---|---|---:|---:|
| plain picker (no suffix) | +52.58 % | nonet_s1337 | HA2_T100k_2 | 12 | 9 |
| retry net | +52.58 % | net_s1337 | HA2_T100k_2 | 12 | 8 |
| keep-better | +39.85 % | keep_s1337 | HA2_T100k_2 | 12 | 6 |

## Draw 225C (idea 225 draw C; 12 meshes; held path ids 212 to 227)

### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)

| mesh | plain picker | retry net | keep-better |
|---|---:|---:|---:|
| HC1_T100k_1 | -8.69 % | -8.69 % | -18.74 % |
| HC1_T100k_2 | +1.21 % | +1.21 % | +0.03 % |
| HC1_T100k_3 | -1.55 % | -1.55 % | -1.92 % |
| HC2_T100k_1 | -2.30 % | -2.13 % | -20.65 % |
| HC2_T100k_2 | -8.64 % | -8.51 % | -24.06 % |
| HC2_T100k_3 | +16.97 % | +10.30 % | +8.17 % |
| HC3_T100k_1 | +6.31 % | +6.32 % | +0.01 % |
| HC3_T100k_2 | -4.49 % | -4.49 % | -9.42 % |
| HC3_T100k_3 | -3.65 % | -3.65 % | -4.09 % |
| HC4_T100k_1 | -3.51 % | -3.51 % | -11.70 % |
| HC4_T100k_2 | -2.27 % | -2.27 % | -9.34 % |
| HC4_T100k_3 | -2.90 % | -2.25 % | -13.47 % |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| family | worst path | seed model | mesh | path index | paths over the guard |
|---|---:|---|---|---:|---:|
| plain picker (no suffix) | +133.14 % | nonet_s2024 | HC3_T100k_1 | 0 | 30 |
| retry net | +133.14 % | net_s2024 | HC3_T100k_1 | 0 | 27 |
| keep-better | +133.15 % | keep_s2024 | HC3_T100k_1 | 0 | 23 |

## The keep counters per draw (summed over the draw's meshes and paths; from the untimed replay)

| draw | arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | share of all rebuilt nodes |
|---|---|---:|---:|---:|---:|---:|
| 217 (gated) | keep_s1337 | 3283 | 269 | 8.2 % | 383007 | 12.1 % |
| 217 (gated) | keep_s2024 | 3203 | 245 | 7.6 % | 353061 | 11.3 % |
| 217 (gated) | keep_s7 | 3239 | 219 | 6.8 % | 318721 | 10.3 % |
| 221 (gated) | keep_s1337 | 3606 | 378 | 10.5 % | 544068 | 17.2 % |
| 221 (gated) | keep_s2024 | 3560 | 379 | 10.6 % | 530855 | 16.8 % |
| 221 (gated) | keep_s7 | 3559 | 373 | 10.5 % | 547987 | 17.5 % |
| 224 | keep_s1337 | 3010 | 295 | 9.8 % | 533677 | 17.2 % |
| 224 | keep_s2024 | 2935 | 291 | 9.9 % | 531385 | 17.5 % |
| 224 | keep_s7 | 2960 | 311 | 10.5 % | 547769 | 18.1 % |
| 225A (gated) | keep_s1337 | 3260 | 229 | 7.0 % | 325777 | 10.9 % |
| 225A (gated) | keep_s2024 | 3153 | 211 | 6.7 % | 324011 | 10.9 % |
| 225A (gated) | keep_s7 | 3235 | 214 | 6.6 % | 288064 | 9.7 % |
| 225B | keep_s1337 | 3857 | 319 | 8.3 % | 467043 | 14.4 % |
| 225B | keep_s2024 | 3766 | 309 | 8.2 % | 456113 | 14.3 % |
| 225B | keep_s7 | 3875 | 319 | 8.2 % | 464153 | 14.5 % |
| 225C (gated) | keep_s1337 | 3287 | 309 | 9.4 % | 524969 | 16.1 % |
| 225C (gated) | keep_s2024 | 3208 | 279 | 8.7 % | 491023 | 15.2 % |
| 225C (gated) | keep_s7 | 3257 | 276 | 8.5 % | 481284 | 15.0 % |

## Consistency: the replay against what is on record (tolerance 0.01 points of percent per mesh)

| draw | arm | on record as | meshes | median replayed | median on record | largest difference | result |
|---|---|---|---:|---:|---:|---:|---|
| 217 | - | - | - | - | - | - | skipped: Idea 217 gated another picker family (its gated arm was not the plain mlp picker): there is no record of this picker's per-mesh tree cost on these meshes. The consistency stage skips this draw. |
| 221 | nonet_s1337 | picker_s1337 | 12 | -2.15 % | -2.15 % | 0.0000 | ok |
| 221 | nonet_s2024 | picker_s2024 | 12 | -2.43 % | -2.43 % | 0.0000 | ok |
| 221 | nonet_s7 | picker_s7 | 12 | -2.34 % | -2.34 % | 0.0000 | ok |
| 224 | nonet_s1337 | nonet_s1337 | 12 | -2.06 % | -2.06 % | 0.0000 | ok |
| 224 | nonet_s2024 | nonet_s2024 | 12 | -2.42 % | -2.42 % | 0.0000 | ok |
| 224 | nonet_s7 | nonet_s7 | 12 | -2.20 % | -2.20 % | 0.0000 | ok |
| 224 | net_s1337 | picker_s1337 | 12 | -1.83 % | -1.83 % | 0.0000 | ok |
| 224 | net_s2024 | picker_s2024 | 12 | -2.22 % | -2.22 % | 0.0000 | ok |
| 224 | net_s7 | picker_s7 | 12 | -1.94 % | -1.94 % | 0.0000 | ok |
| 225A | nonet_s1337 | nonet_s1337 | 12 | -1.13 % | -1.13 % | 0.0000 | ok |
| 225A | nonet_s2024 | nonet_s2024 | 12 | -2.10 % | -2.10 % | 0.0000 | ok |
| 225A | nonet_s7 | nonet_s7 | 12 | -1.90 % | -1.90 % | 0.0000 | ok |
| 225A | net_s1337 | picker_s1337 | 12 | -1.13 % | -1.13 % | 0.0000 | ok |
| 225A | net_s2024 | picker_s2024 | 12 | -2.04 % | -2.04 % | 0.0000 | ok |
| 225A | net_s7 | picker_s7 | 12 | -1.78 % | -1.78 % | 0.0000 | ok |
| 225B | nonet_s1337 | nonet_s1337 | 12 | -1.45 % | -1.45 % | 0.0000 | ok |
| 225B | nonet_s2024 | nonet_s2024 | 12 | -1.51 % | -1.51 % | 0.0000 | ok |
| 225B | nonet_s7 | nonet_s7 | 12 | -1.48 % | -1.48 % | 0.0000 | ok |
| 225B | net_s1337 | picker_s1337 | 12 | -1.42 % | -1.42 % | 0.0000 | ok |
| 225B | net_s2024 | picker_s2024 | 12 | -1.44 % | -1.44 % | 0.0000 | ok |
| 225B | net_s7 | picker_s7 | 12 | -1.50 % | -1.50 % | 0.0000 | ok |
| 225C | nonet_s1337 | nonet_s1337 | 12 | -2.70 % | -2.70 % | 0.0000 | ok |
| 225C | nonet_s2024 | nonet_s2024 | 12 | -3.04 % | -3.04 % | 0.0000 | ok |
| 225C | nonet_s7 | nonet_s7 | 12 | -2.74 % | -2.74 % | 0.0000 | ok |
| 225C | net_s1337 | picker_s1337 | 12 | -2.40 % | -2.40 % | 0.0000 | ok |
| 225C | net_s2024 | picker_s2024 | 12 | -2.65 % | -2.65 % | 0.0000 | ok |
| 225C | net_s7 | picker_s7 | 12 | -2.42 % | -2.42 % | 0.0000 | ok |

## Time

Nothing is timed here: the tree cost is a deterministic count, replayed once per mesh. The time of keep-better was gated on fresh draws in idea 226 (5.4 to 6.5 % faster than the growth rule on three draws); it is not measured on these draws.

## Run time by stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| replay | 132.6 |
| consistency | 0.0 |
| score | 0.0 |

## Not verified

- Time: nothing is timed; see above.
- Rays: none are traced. The tree cost (SAH sum) stands in for traversal cost, as in ideas 205, 214, 217, 221, 224, 225 and 226.
- Drift only, synthetic translation; T100k meshes only; larger meshes not run.
- These draws are not fresh: they are the known-bad ones on purpose, so a pass says keep-better bounds the tree where the plain picker did not, not that it holds on meshes nobody has looked at.
- The held motion files are read by path and checked against each idea's state file; they are not pinned by sha256 (only the mesh trees are).
- Idea 217 has no record of this picker family's tree cost on its meshes, so its replay is not cross-checked against a record.
- The worst-model rule takes the largest median and the largest worst mesh over the three seed models, each on its own.
