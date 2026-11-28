# 224_drift_picker_guarded - the count (full run; validation meshes and paths of idea 217, nothing held)

Deciding number: picked (M, K) = (0.1, 32), R = 3; predicted net saving 7.63 % of the update; worst validation path +6.52 % (guard 10 %).

Eligible: on every one of the three timed seed models, tree at most 0.5 % worse at the median over 8 validation meshes, at most 1.5 % on the worst mesh (idea 221's half tolerance) AND the worst single path at most 10 % worse than the growth rule's on that path (the main session's guard, not the owner's gate). Pick: among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild).

## Eligibility table (worst seed model of each column)

| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | predicted net saving |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 4 | 3 | yes | -2.02 % | -0.01 % | +6.52 % | 3109 | 56 | 119 | 4 | 35 | 7.10 % |
| 0.1 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3068 | 56 | 90 | 4 | 26 | 7.63 % |
| 0.1 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3057 | 56 | 81 | 4 | 20 | 7.61 % |
| 0.25 | 4 | 3 | yes | -2.00 % | -0.01 % | +6.52 % | 3079 | 31 | 79 | 1 | 25 | 7.35 % |
| 0.25 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3062 | 31 | 75 | 1 | 24 | 7.63 % |
| 0.25 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3051 | 31 | 69 | 1 | 18 | 7.61 % |
| 0.5 | 4 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3076 | 26 | 73 | 0 | 24 | 7.30 % |
| 0.5 | 16 | 3 | yes | -2.08 % | -0.01 % | +6.52 % | 3063 | 26 | 72 | 0 | 24 | 7.53 % |
| 0.5 | 32 | 3 | yes | -2.08 % | +0.00 % | +6.52 % | 3051 | 26 | 66 | 0 | 18 | 7.61 % |

Without the net (the same three models, idea 221's arm): seed 1337: median -2.20 %, worst mesh -0.42 %, worst path +4.12 %; seed 2024: median -2.15 %, worst mesh -0.01 %, worst path +6.52 %; seed 7: median -2.08 %, worst mesh -0.40 %, worst path +3.73 %

Notes: none

The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result; the cost of the net's two SAH reads is not in it.
