# 148_tiled_lights_binned_baseline - gate summary (quick run)

gate: for every size tier of idea 95 (T100k, T250k, T500k), on each of idea 96's 9 merged meshes with idea 106's synthetic light set (128 point lights), on that mesh's held-out far cap views with idea 106's seeded per-view light offsets (the scenes, lights, views and offsets idea 140 ran, read from its recorded run and pinned): the median over the tier's meshes of the pooled sum over views of the CPU time per view of the table arm (the pose key of the view, then the cell's conservative per-tile light lists copied to the hand-off buffers; on a miss the binned build; then the upload of the tile grid and the light index list to two GL buffers) / the same of the binned build (the view's boundary planes, every light tested against them, the per-tile lists from column and row bit sets, the same upload; its own time counted) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the table arm misses no (tile, light) pair of the exact lists on any held-out view of the tier. The table has no seed (one per mesh); the second arm (a miss runs idea 140's small native network) takes each mesh's worst of 3 seeds and is reported, never gated. Per tier, a pooled A/A control (the binned build timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, if the table serves fewer than half of a tier's held-out views, or if a table passes its memory limit, the verdict is INCOMPLETE, recorded BLOCKED. A pre-check runs first: the brute-force build (idea 140's baseline), the binned build and an oracle (the finished lists only copied and uploaded) are timed on the same views; if the room, 1 - oracle / binned pooled per tier, is under 2 % in any tier, the flow ends INCOMPLETE with that reading. A PASS is recorded unearned when a tier's table lists hold more than 10 % more pairs than the exact lists (the shading of the extra pairs is not timed), or when its table arm, timed as single calls with the cell evicted from the CPU cache before each call, is not faster than the binned build timed as single calls. The hit rate, the table memory, the list growth, the phases, the brute-force ratio and the second arm are reported only.

DECLARED 2026-11-17 before any run (owner request: idea 140 rebuilt against a strong baseline, with a table that covers the views); the owner's to confirm (plan_tiled_lights_binned_baseline.md section 2).

Decision: PASS UNEARNED: quick (the table lists hold 420.7 % more pairs than the exact lists).

## Part A: the room over the binned baseline (pre-check)

| tier | brute us | binned us | oracle us | brute / binned | oracle / binned | room | room us | A/A |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| quick | 61.31 | 2.65 | 0.72 | 23.1215 | 0.2720 | 72.80 % | 1.93 | 0.9994 |

## Part B: the table arm against the binned build (the gate)

| tier | meshes | table / binned | CI lower | CI upper | missed pairs | hits | list growth | table MB | cold / binned | A/A | A/A half-width | gate | unearned |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| quick | 1 | 0.6779 | 0.5902 | 0.7673 | 0 | 56.48 % | 420.69 % | 18.1 | 0.7955 | 0.9997 | 0.150 % | pass | yes |

## The second arm (a miss runs idea 140's small native network; reported, never gated)

| tier | second arm / binned (worst seed) | CI upper | missed pairs (not conservative) | oracle / binned |
|---|---:|---:|---:|---:|
| quick | 9.4771 | 12.5404 | 84 | 0.2639 |

## Per mesh

- quick_pair (quick): binned 2.69 us, table 1.82 us, oracle 0.71 us per view; table hits 56.48 %, missed 0, lists +420.69 %; table 4224 of 4608 cells, 18.1 MB, filled in 0.1 s, radius growth mean 0.679 R; phases binned build 1952 ns + upload 1131 ns, table key 73 ns + lists 945 ns + upload 831 ns; second arm network share table_net_seed1337 43.52 %

## What this does not say

- The shading of the lists is not timed (idea 140 did not time it). The table lists are supersets of the exact lists: their extra pairs cost shading time that this gate does not see (the 'list growth' column, and the unearned rule above 10 %).
- A gated sample repeats one view's call (configs inner); the table cell stays in the CPU cache, a real frame calls once. The 'cold / binned' column times single calls with the cell evicted first.
- The upload is the CPU time of two glBufferSubData calls; the GPU side is not waited for.
- The brute-force unit has its tile frusta built outside the timed call (as in ideas 106 and 140); the binned build's boundary planes are built inside it.
- The table is conservative by its lattice bound and by the count on these held-out views, not by a proof over every pose of a cell.
- No depth bins: idea 106's tile test has no near or far plane, so a clustered (depth-sliced) baseline is not built.
- Quick runs use the quick pair, one seed, a small table and 20 timed rounds, and are never a verdict.
