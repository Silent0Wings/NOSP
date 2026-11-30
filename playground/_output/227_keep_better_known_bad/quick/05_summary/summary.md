# 227_keep_better_known_bad - summary (quick run)

Deciding number: keep-better holds the tree leg (worst of 3 seed models: median at most 1 % worse and no mesh more than 3 % worse) on 1 of 1 gated draws (all must). draw 225C: median -9.38 %, worst mesh +0.03 %.

gate: Idea 227 (decision 375): idea 226's drift picker with keep-better is replayed UNTIMED, with idea 226's tool, on the held meshes and held motion files of the draws where the plain picker broke the tree limit (read by path, pinned by sha256 of the mesh files): idea 217's held draw, idea 221's held draw, idea 225's draw A and idea 225's draw C. PASS when on every draw of the 4 draws the tree cost (SAH sum over the 400 frames of every held path) of the picker with keep-better against the growth rule (growth:2.5), worst of the three seed models (the largest median and the largest worst mesh, each on its own), is at most 1.0 % worse at the median over the draw's 12 meshes and has no mesh more than 3.0 % worse. A pass graduates idea 226, confirmed by idea 227; a fail leaves idea 226 a recorded pass that is not a winner. Idea 224's draw and idea 225's draw B, and the plain picker and the retry net on every draw, are reported with the same reading and never decide. Before anything is judged, the replayed tree cost of the plain picker and of the retry net must reproduce the per-mesh numbers on record in ideas 221, 224 and 225 within 0.01 points of percent (idea 217 has no record for this picker family and is skipped there). A mismatch, an empty pin, a replay that produced no row, or a keep arm that judged no rebuild on a mesh ends the run INCOMPLETE or ERROR, never FAIL. Nothing is timed.

Tree leg of gate C (decision 358) with idea 226's keep-better picker, replayed untimed on the 4 draws where the plain picker broke the tree limit; nothing is trained, picked or timed here.

## Tree cost against the growth rule, per draw (worst of the three seed models; the seed model that gives each number in brackets)

| draw | gated | plain picker: median | plain picker: worst mesh | retry net: median | retry net: worst mesh | keep-better: median | keep-better: worst mesh | keep-better |
|---|---|---:|---:|---:|---:|---:|---:|---|
| 225C (idea 225 draw C) | GATED | -3.80 % (s2024) | +1.21 % (s2024) | -3.80 % (s2024) | +1.21 % (s2024) | -9.38 % (s2024) | +0.03 % (s2024) | pass |

Decision: not judged (quick run: wiring only, the first 2 meshes of idea 225's draw C, never a result).

Verdict: not judged. What it means: a pass graduates idea 226, confirmed by idea 227; a fail leaves idea 226 a recorded pass that is not a winner.

The rule: keep-better has no parameter (plain comparison of the subtree's SAH sum before and after the rebuild); the picker is mlp_ratio_h8_k0 at 0.4055, three seed models; the retry net is idea 224's (M = 0.1, K = 32, R = 3). Nothing is trained, picked or timed here: the time of keep-better was gated on fresh draws in idea 226 (5.4 to 6.5 % faster on three draws) and is not measured or claimed on these.

## Draw 225C (idea 225 draw C; 2 meshes; held path ids 212 to 227)

### Tree cost per mesh against the growth rule (worst of the three seed models on that mesh)

| mesh | plain picker | retry net | keep-better |
|---|---:|---:|---:|
| HC1_T100k_1 | -8.69 % | -8.69 % | -18.74 % |
| HC1_T100k_2 | +1.21 % | +1.21 % | +0.03 % |

### Worst single path (percent worse than the growth rule's tree on that path), per family

| family | worst path | seed model | mesh | path index | paths over the guard |
|---|---:|---|---|---:|---:|
| plain picker (no suffix) | +81.17 % | nonet_s1337 | HC1_T100k_2 | 8 | 5 |
| retry net | +81.17 % | net_s1337 | HC1_T100k_2 | 8 | 5 |
| keep-better | +81.00 % | keep_s1337 | HC1_T100k_2 | 8 | 5 |

## The keep counters per draw (summed over the draw's meshes and paths; from the untimed replay)

| draw | arm | rebuilds judged | rejected | share rejected | nodes of rejected rebuilds | share of all rebuilt nodes |
|---|---|---:|---:|---:|---:|---:|
| 225C (gated) | keep_s1337 | 573 | 42 | 7.3 % | 81068 | 12.1 % |
| 225C (gated) | keep_s2024 | 538 | 31 | 5.8 % | 59057 | 9.0 % |
| 225C (gated) | keep_s7 | 552 | 32 | 5.8 % | 65114 | 10.1 % |

## Consistency: the replay against what is on record (tolerance 0.01 points of percent per mesh)

| draw | arm | on record as | meshes | median replayed | median on record | largest difference | result |
|---|---|---|---:|---:|---:|---:|---|
| 225C | nonet_s1337 | nonet_s1337 | 2 | -4.67 % | -4.67 % | 0.0000 | ok |
| 225C | nonet_s2024 | nonet_s2024 | 2 | -3.80 % | -3.80 % | 0.0000 | ok |
| 225C | nonet_s7 | nonet_s7 | 2 | -4.43 % | -4.43 % | 0.0000 | ok |
| 225C | net_s1337 | picker_s1337 | 2 | -4.67 % | -4.67 % | 0.0000 | ok |
| 225C | net_s2024 | picker_s2024 | 2 | -3.80 % | -3.80 % | 0.0000 | ok |
| 225C | net_s7 | picker_s7 | 2 | -4.48 % | -4.48 % | 0.0000 | ok |

## Time

Nothing is timed here: the tree cost is a deterministic count, replayed once per mesh. The time of keep-better was gated on fresh draws in idea 226 (5.4 to 6.5 % faster than the growth rule on three draws); it is not measured on these draws.

## Run time by stage (seconds)

| stage | seconds |
|---|---:|
| source | 0.0 |
| replay | 4.7 |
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
