# 224_drift_picker_guarded - the count (quick run; validation meshes and paths of idea 217, nothing held)

Deciding number: quick run only: wiring setting, NOT eligible, not a result.

Eligible: on every one of the three timed seed models, tree at most 0.5 % worse at the median over 2 validation meshes, at most 1.5 % on the worst mesh (idea 221's half tolerance) AND the worst single path at most 10 % worse than the growth rule's on that path (the main session's guard, not the owner's gate). Pick: among the eligible with a predicted net saving of at least 3 % (idea 221's go rule), those within half a point of the best saving are taken as equal (the validation paths may hold no poor rebuild, so the saving cannot tell the settings apart) and the most protective is picked: the smallest M, then the largest K (the one repair on record came 32 frames after the poor rebuild).

## Eligibility table (worst seed model of each column)

| M | K | R | eligible | tree median | tree worst mesh | worst path | checks | poor | retries | repaired | gave up | predicted net saving |
|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.1 | 4 | 3 | no | -1.24 % | +2.06 % | +4.12 % | 196 | 6 | 13 | 0 | 4 | 4.21 % |

Without the net (the same three models, idea 221's arm): seed 1337: median -1.78 %, worst mesh +1.55 %, worst path +4.12 %; seed 2024: median -1.27 %, worst mesh +2.01 %, worst path +3.74 %; seed 7: median -2.28 %, worst mesh +0.51 %, worst path +3.73 %

Notes: quick run only: the first setting is taken so the wiring can continue; it is NOT eligible and not a result

The predicted net saving is a model from measured parts (idea 214's 6.16 and 20.40 microseconds), not a timed result; the cost of the net's two SAH reads is not in it.
